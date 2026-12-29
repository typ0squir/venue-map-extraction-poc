"""Preserve source-reviewed CEATEC pavilion addition separately from primary v3."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'data/annotations/development/ceatec-2025.json'
PREVIOUS=ROOT/'data/annotations/revisions/2026-12-05-foodweek-units/index.json'
REV=ROOT/'data/annotations/revisions/2026-12-07-ceatec-source-review'
EVIDENCE=ROOT/'data/evaluations/ceatec-unit-review-2026-12-07.json'


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def extract():
    import pdfplumber
    assert not EVIDENCE.exists(),'Existing review is immutable; choose a new revision.'
    base=read(BASE);raw=ROOT/'data/external/raw/ceatec-2025.pdf'
    assert digest(raw)==base['source_sha256'] and digest(ROOT/base['image'])==base['image_sha256']
    diagnosis=ROOT/'data/evaluations/development-ceatec-caption-diagnosis-2026-12-07.json'
    targets=[c for c in read(diagnosis)['cases'] if c['baseline_diagnosis']=='reference_short_side_below_12']
    labels='3H009 3H010 3H110 3H111 3H008 3H007 3H109 3H108 3H107 3H005 3H006 3H104 3H105 3H106 3H101 3H102 3H103 3H001 3H002 3H003 3H510 3H515 3H511 3H514 3H509 3H513 3H506 3H505 3H502 3H503 3H608 3H607 3H606 3H605 3H604 3H603 3H602 3H601'.split()
    assert len(targets)==len(labels)==38
    with pdfplumber.open(raw) as pdf:
        page=pdf.pages[0];sx,sy=(n/d for n,d in zip(base['image_size'],[page.width,page.height]))
        source=page.rects[414]
        assert source['stroke'] and not source['fill']
        polygon=[[round(x*sx,3),round(y*sy,3)] for x,y in source['pts']]
        number=next(w for w in page.extract_words(x_tolerance=.5,y_tolerance=.5) if w['text']=='4H001')
        assert source['x0']<number['x0']<number['x1']<source['x1'] and source['top']<number['top']<source['bottom']
        narrow=[]
        for case,label in zip(targets,labels):
            def bounds(r):return [r['x0']*sx,r['top']*sy,(r['x1']-r['x0'])*sx,(r['bottom']-r['top'])*sy]
            index=min(range(len(page.rects)),key=lambda i:sum(abs(a-b) for a,b in zip(bounds(page.rects[i]),case['reference_bounds'])))
            rect=page.rects[index];delta=max(abs(a-b) for a,b in zip(bounds(rect),case['reference_bounds']))
            assert delta<.002 and rect['stroke'],case['truth_id']
            narrow.append(dict(truth_id=case['truth_id'],source_code=label,source_rect_index=index,
                source_bounds_pixels=bounds(rect),max_reference_coordinate_delta=delta,
                decision='retain_separate_numbered_booth',source_visually_reviewed=True,
                note='Separate printed number and physical rectangular side face; adjoining gray structure and external lettering are not booth area.'))
    annotation=deepcopy(base)
    annotation['booths'].append(dict(id='4H001',label='4H001',polygons=[polygon],source_parser='pdfplumber',source_rect_index=414,source_page=1))
    annotation.update(revision='2026-12-07-ceatec-source-review-v6',parent_sha256=digest(BASE),independent_review_completed=False,
        revision_notes='Adds omitted 4H001 Ocean Digital Society Pavilion as one visible source rectangle. Existing 443 units, including 38 narrow independently numbered side booths, are unchanged.')
    path=REV/'ceatec-2025.json';save(path,annotation)
    index=deepcopy(read(PREVIOUS));index.update(version=annotation['revision'],date='2026-12-07',
        previous_index=PREVIOUS.relative_to(ROOT).as_posix(),previous_index_sha256=digest(PREVIOUS))
    index['overrides']['ceatec-2025']=dict(path=path.relative_to(ROOT).as_posix(),sha256=digest(path),parent_sha256=digest(BASE));save(REV/'index.json',index)
    previews={f'outputs/ceatec-narrow-work-2026-12-07/{name}.png':digest(ROOT/f'outputs/ceatec-narrow-work-2026-12-07/{name}.png') for name in ['pavilion','narrow-context']}
    save(EVIDENCE,dict(date='2026-12-07',split='development',holdout_executed=False,independent_review_completed=False,
        reviewer='Codex implementation author; single source review',source_page=1,source_sha256=digest(raw),input_sha256=base['image_sha256'],
        base_annotation_sha256=digest(BASE),revision_index=(REV/'index.json').relative_to(ROOT).as_posix(),revision_index_sha256=digest(REV/'index.json'),
        frozen_diagnosis_sha256=digest(diagnosis),pdfplumber_version=pdfplumber.__version__,previews=previews,
        source_urls=['https://www.ceatec.com/2025/download/ja/CEATEC_2025_floormap_venue.pdf',
            'https://www.ceatec.com/2025/ja/exhibition/exhibition02_02.html','https://www.ceatec.com/2025/ja/exhibition/exhibitor.html'],
        pavilion=dict(source_code='4H001',source_text='海洋デジタル社会パビリオン',decision='confirmed_reference_omission',
            source_rect_index=414,source_path=source['path'],polygons_pixels=[polygon],number=number,source_visually_reviewed=True,
            unit='One numbered exhibition pavilion with no internal booth partition visible on this pinned input. Do not invent separate participant polygons from the participant list.',
            evidence='Official pavilion page describes technology exhibits and demonstrations by participating organizations; the pinned source displays one independent numbered rectangle, not a lounge or service facility.'),
        narrow_units=narrow,previous_3h505_question='Resolved as 3H505 (region-364) and 3H506 (region-363) in the original PDF; original units remain unchanged.',
        scoring_policy='Primary algorithm comparisons remain same v3. Supplemental v6 inherits Food Week v5 and adds one CEATEC reference; do not count its score change as an algorithm improvement.'))


def validate():
    sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
    from venue_map_extraction.evaluation import evaluate,validate_annotation,intersection
    from review_false_positives import load_revision
    load_revision(REV/'index.json');base=read(BASE);revised=read(REV/'ceatec-2025.json')
    assert len(base['booths'])==443 and revised['booths'][:-1]==base['booths']
    masks=validate_annotation(revised,ROOT);assert all(intersection(masks[-1],b)==0 for b in masks[:-1])
    report=ROOT/'data/evaluations/development-ceatec-caption-2026-12-07.json'
    prediction=ROOT/'outputs/development-ceatec-caption-2026-12-07/ceatec-2025/booths.json'
    row=next(r for r in read(report)['results'] if r['map_id']=='ceatec-2025');assert digest(prediction)==row['prediction_sha256']
    v3=evaluate(read(prediction),base);v6=evaluate(read(prediction),revised)
    match=next(m for m in v6['thresholds']['0.85']['matches'] if m['truth_id']=='4H001');assert match['prediction']==318
    evidence=read(EVIDENCE);evidence['validation']=dict(unchanged_original_units=443,added_annotation_overlap_pixels=0,
        unchanged_v3_sha256=digest(BASE),report_sha256=digest(report),prediction_sha256=digest(prediction),v3=v3,v6_supplemental=v6,pavilion_match=match)
    save(EVIDENCE,evidence)
    print({key:{k:v['thresholds']['0.85'][k] for k in ['tp','fp','fn']} for key,v in [('v3',v3),('v6',v6)]},match)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--extract',action='store_true');group.add_argument('--validate',action='store_true')
    args=parser.parse_args();extract() if args.extract else validate()
