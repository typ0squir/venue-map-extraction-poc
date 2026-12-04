"""Validate manual review coverage, archive classifications, and render a local viewer."""
import argparse
from collections import Counter
from copy import deepcopy
import html
import json
import os
from pathlib import Path

from PIL import Image, ImageDraw
from review_false_positives import ROOT, digest, load_revision

CATEGORIES = {
    'text_logo_or_symbol': '문자·로고·화살표·번호 표지',
    'map_key_or_directory': '범례·업체 목록·색 번호 칸',
    'common_service_zone': '카페·무대·라운지·등록 등 공용 공간',
    'architecture_furniture_or_background': '건축 요소·가구·장식 배경',
    'booth_interior_artifact': '부스 내부 업체명 배경 조각',
    'boundary_or_segmentation_artifact': '외곽 색 번짐·경계·분할 조각',
    'ambiguous_needs_review': '정답 누락 또는 용도 추가 확인 필요',
}
NON_BOOTH = {'text_logo_or_symbol', 'map_key_or_directory', 'common_service_zone',
             'architecture_furniture_or_background'}
NOTES = {
    'text_logo_or_symbol': 'Source crop shows lettering, logo, arrow, icon, or area marker rather than an exhibitor footprint.',
    'map_key_or_directory': 'Source crop shows a legend, directory cell, or table header rather than a floor booth.',
    'common_service_zone': 'Printed purpose identifies a shared service/demo/event area excluded by the annotation protocol.',
    'architecture_furniture_or_background': 'Source shows structural/furniture marks or decorative artwork rather than booth boundaries.',
    'booth_interior_artifact': 'Company-name background was segmented within an actual booth; handle as a segmentation error.',
    'boundary_or_segmentation_artifact': 'Expanded source context shows a strip/fragment around or across real booth boundaries.',
    'ambiguous_needs_review': 'Cannot establish a non-booth from the source crop. Do not use as a negative training example.',
}
SPECIAL = {
    ('foodweek-2025', 62): 'Unnumbered blank rectangle in the A861x cluster; establish whether this is a vacant stall, aisle, or segmentation void before changing the reference.',
    ('korea-expo-2025', 75): 'Visible E14 has an individual boundary and booth code; suspected missing reference. Check the directory and source before any suppression.',
    ('korea-expo-2025', 158): 'I01 is bounded but has no printed purpose in this crop; resolve exhibitor versus entry/service area from source context.',
    ('korea-expo-2025', 160): 'I02 is bounded but has no printed purpose in this crop; resolve exhibitor versus entry/service area from source context.',
    ('kpet-setec-2025', 142): 'Narrow rectangle between B-08 / CHONKER and B-02; resolve the booth boundary and label separation against the source.',
    ('megazoo-2025', 438): '3117 / Korea Tourism Organization appears as a separately numbered bounded area beside the cafeteria; suspected missing reference under the service-zone exception.',
    ('fhca-2025', 250): 'Thin cyan fill strip outside the drawn 601 boundary; expanded source shows color extending beyond the booth outline.',
    ('nanotexnology-2025', 18): 'Thin upper fill strip crosses neighboring bottom-row booth/logo boundaries; geometry/segmentation artifact, not a service area.',
    ('ai-summit-seoul-2025', 0): 'Exhibitor directory header (booth-number column).',
    ('ai-summit-seoul-2025', 1): 'Exhibitor directory header (company-name column).',
    ('ai-summit-seoul-2025', 14): 'C600 / Rebooking Center, a service area excluded by the unit protocol.',
}


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def apply_decisions(screening, decisions):
    result = deepcopy(screening)
    expected = {(c['map_id'], c['prediction_index']) for c in result['cases']
                if c['spatial_class'] in ('outside_reference', 'partial_booth_overlap')}
    assignments = {}
    for key, groups in decisions['reviews'].items():
        for category, indices in groups.items():
            if category not in CATEGORIES:
                raise ValueError(f'Unknown semantic category: {category}')
            for index in indices:
                pair = (key, index)
                if pair in assignments:
                    raise ValueError(f'Duplicate review: {pair}')
                assignments[pair] = category
    if set(assignments) != expected:
        raise ValueError(f'Review coverage mismatch; missing={expected-set(assignments)}, extra={set(assignments)-expected}')
    for case in result['cases']:
        pair = (case['map_id'], case['prediction_index'])
        if pair in assignments:
            category = assignments[pair]
            case['semantic_review'] = dict(
                status='needs_source_adjudication' if category=='ambiguous_needs_review' else 'visually_classified',
                category=category, note=SPECIAL.get(pair, NOTES[category]),
                confirmed_non_booth=category in NON_BOOTH,
                reviewer=decisions['reviewer'], independent_review=False)
        case['contact_sheet'] = 'outputs/false-positive-review/'+case['contact_sheet']
    manual = Counter(assignments.values())
    automatic = Counter(c['spatial_class'] for c in result['cases'] if (c['map_id'],c['prediction_index']) not in assignments)
    result.update(schema_version=1, category_definitions=CATEGORIES,
        review_scope='All outside-reference and partial-overlap candidates visually reviewed; boundary/contained candidates retain automatic spatial classification only.',
        interpretation='Unmatched at IoU 0.85 is not synonymous with non-booth. Spatial screening is not independent semantic adjudication. Unresolved cases are excluded from confirmed negatives.',
        summary=dict(total_false_positives=len(result['cases']), manually_reviewed=len(assignments),
            confirmed_non_booth=sum(manual[c] for c in NON_BOOTH), semantic_counts=dict(sorted(manual.items())),
            automatic_only_counts=dict(sorted(automatic.items())), automatically_screened_only=sum(automatic.values()),
            unresolved=sum(c['semantic_review']['status']=='needs_source_adjudication' for c in result['cases'])),
        unresolved_cases=[dict(map_id=c['map_id'], prediction_index=c['prediction_index'],
            note=c['semantic_review']['note'], bounds_pixels=c['bounds_pixels']) for c in result['cases']
            if c['semantic_review']['status']=='needs_source_adjudication'])
    for row in result['maps']:
        cases = [c for c in result['cases'] if c['map_id']==row['map_id']]
        if len(cases) != row['fp']:
            raise ValueError('Map FP total differs from cases')
        row['semantic_counts'] = dict(Counter(c['semantic_review']['category'] for c in cases if c['semantic_review']['category']))
        row['confirmed_non_booth'] = sum(c['semantic_review'].get('confirmed_non_booth',False) for c in cases)
    if sum(r['fp'] for r in result['maps']) != len(result['cases']):
        raise ValueError('Total FP mismatch')
    return result


def render_viewer(result, report, output):
    output.mkdir(parents=True, exist_ok=True)
    crops = output/'cases'; crops.mkdir(exist_ok=True)
    inputs = {r['map_id']: r['input'] for r in report['results']}
    images = {}
    cards = []
    for case in result['cases']:
        key=case['map_id']; index=case['prediction_index']
        if key not in images:
            images[key]=Image.open(ROOT/inputs[key]).convert('RGB')
        source=images[key]; x,y,w,h=case['bounds_pixels']; pad=max(12,round(min(w,h)*.2))
        if case['semantic_review']['status']=='needs_source_adjudication': pad=max(pad,180)
        left=max(0,x-pad); top=max(0,y-pad)
        crop=source.crop((left,top,min(source.width,x+w+pad),min(source.height,y+h+pad)))
        ImageDraw.Draw(crop).rectangle((x-left,y-top,x+w-left-1,y+h-top-1),outline='#d000b0',width=max(1,round(min(w,h)*.015)))
        crop.thumbnail((360,230)); filename=f'{key}-{index}.jpg';crop.save(crops/filename,quality=90)
        review=case['semantic_review']; category=review['category'] or case['spatial_class']
        status='시각 확인 · 추가 판정 필요' if review['status']=='needs_source_adjudication' else ('시각 확인' if review['category'] else '기하 선별만 수행')
        label=CATEGORIES.get(category, {'boundary_mismatch':'경계 불일치 (기하)', 'contained_fragment':'부스 내부 조각 (기하)'}.get(category,category))
        source_link=Path(os.path.relpath(ROOT/inputs[key],output)).as_posix()
        cards.append(f'<article data-category="{category}" data-map="{key}"><h2>{key} / {index}</h2>'
            f'<p>{html.escape(label)} · {status}</p><img loading="lazy" src="cases/{filename}" alt="후보 경계 상자">'
            f'<p>IoU {case["max_iou"]:.3f} · 정답 내부 비율 {case["fraction_in_truth"]:.3f}</p>'
            f'<p>{html.escape(review["note"] or "자동 기하 분류이며 의미는 독립 검수하지 않음")}</p>'
            f'<a href="{html.escape(source_link)}">전체 원본</a></article>')
    options=''.join(f'<option value="{c}">{html.escape(CATEGORIES.get(c,c))}</option>' for c in sorted({c['semantic_review']['category'] or c['spatial_class'] for c in result['cases']}))
    summary=result['summary']
    overview=f"총 {summary['total_false_positives']}건: 시각 검토 {summary['manually_reviewed']}건(비부스 {summary['confirmed_non_booth']}, 기하 조각 {summary['manually_reviewed']-summary['confirmed_non_booth']-summary['unresolved']}, 판정 보류 {summary['unresolved']}), 자동 기하 선별만 {summary['automatically_screened_only']}건. 독립 검수는 미완료입니다."
    page='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>개발 지도 오검출 검수</title>
<style>body{font:16px system-ui;margin:24px;background:#f4f6f8;color:#182535}header{position:sticky;top:0;background:#f4f6f8;padding:12px;z-index:1}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:16px}article{background:white;border:1px solid #ccd4df;border-radius:8px;padding:16px}article[hidden]{display:none}h2{font-size:17px}img{width:100%;height:230px;object-fit:contain}select,input{padding:8px;font:inherit;margin:4px}</style>
<header><h1>개발 지도 오검출 검수 · 2026-12-01</h1><p>AI Summit 수정 주석 v2 · IoU 0.85 · 보라색은 예측 경계 상자입니다. 실제 다각형과 다를 수 있습니다.</p>
<p>'''+overview+'''</p>
<label>분류 <select id="category"><option value="">전체</option>'''+options+'''</select></label><label>지도 <input id="map" placeholder="지도 ID 검색"></label><strong id="count"></strong></header><main>'''+''.join(cards)+'''</main>
<script>const cards=[...document.querySelectorAll('article')];const category=document.querySelector('#category'), map=document.querySelector('#map');function filter(){let n=0;cards.forEach(c=>{c.hidden=!!((category.value&&c.dataset.category!==category.value)||!c.dataset.map.includes(map.value.toLowerCase()));if(!c.hidden)n++;});document.querySelector('#count').textContent=n+'건';}category.addEventListener('change',filter);map.addEventListener('input',filter);filter();</script></html>'''
    (output/'index.html').write_text(page,encoding='utf-8')
    for image in images.values(): image.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screening',type=Path,default=ROOT/'outputs/false-positive-review/spatial-screening.json')
    parser.add_argument('--decisions',type=Path,default=ROOT/'data/evaluations/false-positive-review-decisions-2026-12-01.json')
    parser.add_argument('--output',type=Path,default=ROOT/'data/evaluations/development-false-positive-review-2026-12-01.json')
    parser.add_argument('--viewer-dir',type=Path,default=ROOT/'outputs/false-positive-review')
    args=parser.parse_args(); screening=read(args.screening)
    if screening['split']!='development' or screening['holdout_executed']:
        raise ValueError('Development only')
    revision=load_revision(ROOT/screening['revision_index'])
    if digest(ROOT/screening['revision_index'])!=screening['revision_sha256'] or digest(ROOT/screening['report_path'])!=screening['report_sha256']:
        raise ValueError('Screening provenance changed')
    report=read(ROOT/screening['report_path'])
    source_rows={r['map_id']:r for r in report['results']}
    if len({(c['map_id'],c['prediction_index']) for c in screening['cases']})!=len(screening['cases']):
        raise ValueError('Duplicate screened case')
    for case in screening['cases']:
        row=source_rows[case['map_id']]
        annotation_hash=revision['overrides'].get(case['map_id'],{}).get('sha256',row['annotation_sha256'])
        if case['prediction_sha256']!=row['prediction_sha256'] or case['input_sha256']!=row['input_sha256'] or case['annotation_sha256']!=annotation_hash:
            raise ValueError('Case hash differs from report/revision')
    for row in report['results']:
        if digest(ROOT/row['input'])!=row['input_sha256']:
            raise ValueError('Source input changed')
    decisions=read(args.decisions)
    provenance=decisions['provenance']
    if any(provenance[k]!=screening[k] for k in ('report_path','report_sha256','revision_sha256')):
        raise ValueError('Manual decisions belong to a different saved run or annotation revision')
    for key in decisions['reviews']:
        if provenance['prediction_hashes'][key]!=source_rows[key]['prediction_sha256']:
            raise ValueError('Manual prediction indices refer to different predictions')
    result=apply_decisions(screening,decisions)
    result['decisions_path']=args.decisions.resolve().relative_to(ROOT).as_posix()
    result['decisions_sha256']=digest(args.decisions)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    render_viewer(result,report,args.viewer_dir)
    print(json.dumps(result['summary'],ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
