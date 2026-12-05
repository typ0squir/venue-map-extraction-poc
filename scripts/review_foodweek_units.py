"""Review three Food Week units against pinned PDF geometry; preserve v3/v4."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
REV=ROOT/'data/annotations/revisions/2026-12-05-foodweek-units'
EVIDENCE=ROOT/'data/evaluations/foodweek-unit-review-2026-12-05.json'
PREVIOUS=ROOT/'data/annotations/revisions/2026-12-05-foodweek-source-review/index.json'
BASE=ROOT/'data/annotations/development/foodweek-2025.json'

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def extract():
    import pdfplumber
    raw=ROOT/'data/external/raw/foodweek-2025.pdf';base=read(BASE);previous=read(PREVIOUS)
    parent=ROOT/previous['overrides']['foodweek-2025']['path'];annotation=read(parent)
    assert digest(raw)==base['source_sha256']
    cases=[]
    with pdfplumber.open(raw) as pdf:
        page=pdf.pages[1];sx,sy=(n/d for n,d in zip(base['image_size'],[page.width,page.height]))
        outer=page.curves[943];divider=page.lines[11];words=page.extract_words()
        assert outer['stroke'] and divider['stroke'] and abs(divider['y0']-divider['y1'])<1e-6
        assert abs(outer['x0']-divider['x0'])<.001 and abs(outer['x1']-divider['x1'])<.001
        replacements=[];directory={}
        for code,top,bottom in [('A9118',outer['top'],divider['top']),('A9117',divider['top'],outer['bottom'])]:
            polygon=[[round(x*sx,3),round(y*sy,3)] for x,y in [(outer['x0'],top),(outer['x1'],top),(outer['x1'],bottom),(outer['x0'],bottom)]]
            replacements.append(dict(id=code,label=code,polygons=[polygon],source_parser='pdfplumber',source_curve_index=943,source_line_index=11,source_page=2))
            number=next(w for w in words if w['text']==code)
            directory[code]=[w for w in words if abs(w['top']-number['top'])<3 and 790<w['x0']<1080]
        assert any(w['text']=='Indonesia' for w in directory['A9117'])
        assert any(w['text']=='UNIDO' for w in directory['A9118'])
        old={b['id']:b for b in annotation['booths']}
        annotation['booths']=[b for b in annotation['booths'] if b['id'] not in ['region-287','region-382']]+replacements
        cases.append(dict(truth_id='region-287',decision='split_two_numbered_booths',replacement_ids=['A9118','A9117'],
            source_curve_index=943,source_line_index=11,outer_path=outer['path'],divider_points=divider['pts'],
            replacement_polygons=[b['polygons'] for b in replacements],directory=directory,
            note='The PDF outer path spans two separately numbered stands; its internal source line is a physical divider.'))
        cases.append(dict(truth_id='region-382',decision='exclude_service_facility',source_curve_index=1039,
            source_path=page.curves[1039]['path'],source_label='Ticket box',
            note='High-resolution rendering corrects the previous tentative reading Ticket bar. The box is an unnumbered ticket facility below numbered G10, not an exhibitor stand.'))
        cases.append(dict(truth_id='region-481',decision='unresolved_keep_reference',source_curve_index=2868,
            source_path=page.curves[2868]['path'],directory_search='No exact C5111 entry in extracted page-2 directory',
            note='Blank independently enclosed face between C5110 and C5112. No visible number, available marking or facility label. Absence from directory alone cannot prove non-booth. Retain its existing geometry and count; request independent/source clarification.'))
        uncertainty=dict(truth_id='region-481',reason=cases[-1]['note'],status='unresolved',scoring='retained in supplemental v5 and primary v3')
        # This is a known question about an existing, retained reference. Do
        # not convert the whole frozen map to draft/unscorable annotations.
        annotation.setdefault('known_reference_questions',[]).append(uncertainty)
        assert next(b for b in annotation['booths'] if b['id']=='region-481')==old['region-481']
    annotation.update(revision='2026-12-05-foodweek-units-v5',parent_sha256=digest(BASE),previous_revision_sha256=digest(parent),
        revision_notes='Inherits v4 S0901/S0902; splits region-287 at original PDF divider into A9118/A9117; removes Ticket box facility region-382; keeps uncertain blank region-481 unchanged.',independent_review_completed=False)
    target=REV/'foodweek-2025.json';save(target,annotation)
    revision=deepcopy(previous);revision.update(version=annotation['revision'],date='2026-12-05',previous_index=PREVIOUS.relative_to(ROOT).as_posix(),previous_index_sha256=digest(PREVIOUS))
    revision['overrides']['foodweek-2025']=dict(path=target.relative_to(ROOT).as_posix(),sha256=digest(target),parent_sha256=digest(BASE))
    save(REV/'index.json',revision)
    files=['source-split','source-ticket','source-blank','directory-9117','directory-9118']
    previews={f'outputs/foodweek-final-work-2026-12-05/{name}.png':digest(ROOT/f'outputs/foodweek-final-work-2026-12-05/{name}.png') for name in files}
    entry=next(e for e in read(ROOT/'data/external/manifest.json')['maps'] if e['id']=='foodweek-2025')
    save(EVIDENCE,dict(date='2026-12-05',split='development',holdout_executed=False,independent_review_completed=False,
        reviewer='Codex implementation author; not independent review',source_page=entry['source_page'],asset_url=entry['asset_url'],
        source_sha256=digest(raw),input_sha256=base['image_sha256'],base_annotation_sha256=digest(BASE),
        previous_index=PREVIOUS.relative_to(ROOT).as_posix(),previous_index_sha256=digest(PREVIOUS),
        revision_index=(REV/'index.json').relative_to(ROOT).as_posix(),revision_index_sha256=digest(REV/'index.json'),
        pdfplumber_version=pdfplumber.__version__,source_render='Poppler page 2, long edge 16000; crops rendered directly from original PDF',
        previews=previews,cases=cases,policy='Primary algorithm comparison remains same v3; v5 is supplemental. Uncertain blank face remains scored.'))


def validate():
    sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
    from venue_map_extraction.evaluation import evaluate,validate_annotation,intersection
    from review_false_positives import load_revision
    load_revision(REV/'index.json');revision=read(REV/'foodweek-2025.json');previous=read(ROOT/read(PREVIOUS)['overrides']['foodweek-2025']['path'])
    old={b['id']:b for b in previous['booths']};new={b['id']:b for b in revision['booths']}
    assert len(old)==len(new)==654 and set(old)-set(new)=={'region-287','region-382'} and set(new)-set(old)=={'A9117','A9118'}
    assert all(new[k]==old[k] for k in old.keys()&new.keys())
    masks=validate_annotation(revision,ROOT)
    assert all(intersection(a,b)==0 for i,a in enumerate(masks[-2:],len(masks)-2) for b in masks[:i])
    run=ROOT/'outputs/development-foodweek-precision-full-2026-12-05/foodweek-2025/booths.json'
    report=ROOT/'data/evaluations/development-foodweek-precision-2026-12-05.json'
    row=next(r for r in read(report)['results'] if r['map_id']=='foodweek-2025');assert digest(run)==row['prediction_sha256']
    data=read(run);scores={label:evaluate(data,a) for label,a in [('v3',read(BASE)),('v4_supplemental',previous),('v5_supplemental',revision)]}
    evidence=read(EVIDENCE);evidence['validation']=dict(unchanged_existing_units=652,unchanged_v3_sha256=digest(BASE),
        preserved_v4_index_sha256=digest(PREVIOUS),new_annotation_overlap_pixels=0,report=report.relative_to(ROOT).as_posix(),report_sha256=digest(report),
        prediction_sha256=digest(run),scores=scores)
    save(EVIDENCE,evidence)
    print({k:{f:v['thresholds']['0.85'][f] for f in ['tp','fp','fn']} for k,v in scores.items()})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);g=parser.add_mutually_exclusive_group(required=True)
    g.add_argument('--extract',action='store_true');g.add_argument('--validate',action='store_true');args=parser.parse_args()
    extract() if args.extract else validate()
