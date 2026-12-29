"""Reproduce two source-derived Food Week additions; v3 remains immutable.

Run --extract with pdfplumber, then --validate with the project Python runtime.
The PDF curve indices and directory rows were selected by visual source review,
never by fitting prediction coordinates. Outputs are an explicit v4 supplement.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
REV=ROOT/'data/annotations/revisions/2026-12-05-foodweek-source-review'
EVIDENCE=ROOT/'data/evaluations/foodweek-numbered-source-review-2026-12-05.json'
BASE=ROOT/'data/annotations/development/foodweek-2025.json'
PREVIOUS=ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json'


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def extract():
    import pdfplumber
    raw=ROOT/'data/external/raw/foodweek-2025.pdf';base=read(BASE)
    assert digest(raw)==base['source_sha256']
    annotation=deepcopy(base);cases=[]
    with pdfplumber.open(raw) as pdf:
        page=pdf.pages[1];sx,sy=(n/d for n,d in zip(base['image_size'],[page.width,page.height]))
        words=page.extract_words()
        for code,name,index,prediction in [('S0901','델쥬아 / Deljoie',776,624),('S0902','달칩 / DAL CHIP',777,656)]:
            curve=page.curves[index]
            assert curve['stroke'] and not curve['fill'] and curve['path'][-1][0]=='h'
            polygon=[[round(x*sx,3),round(y*sy,3)] for x,y in curve['pts']]
            number=next(w for w in words if w['text']==code and w['x0']<100)
            directory=[w for w in words if abs(w['top']-number['top'])<3 and w['x0']<280]
            assert any(w['text'] in ['Deljoie','DAL'] for w in directory)
            annotation['booths'].append(dict(id=code,label=code,polygons=[polygon],
                source_parser='pdfplumber',source_curve_index=index,source_page=2))
            cases.append(dict(code=code,exhibitor=name,previous_prediction_index=prediction,
                classification='confirmed_reference_omission',source_page=2,source_curve_index=index,
                source_curve={k:curve[k] for k in ['pts','path','linewidth','stroke','fill']},
                polygons_pixels=[polygon],directory_words=directory,
                unit='Only the independently numbered closed rectangle; adjacent gray area excluded.'))
    annotation.update(revision='2026-12-05-foodweek-source-review-v4',parent_sha256=digest(BASE),
        revision_notes='Adds S0901 and S0902 from official source paths and exhibitor directory. The other 652 units are unchanged; known residual unit questions remain for separate review.',
        independent_review_completed=False)
    path=REV/'foodweek-2025.json';save(path,annotation)
    revision=deepcopy(read(PREVIOUS));revision.update(version=annotation['revision'],date='2026-12-05',
        previous_index=PREVIOUS.relative_to(ROOT).as_posix(),previous_index_sha256=digest(PREVIOUS))
    revision['overrides']['foodweek-2025']=dict(path=path.relative_to(ROOT).as_posix(),sha256=digest(path),parent_sha256=digest(BASE))
    save(REV/'index.json',revision)
    manifest=read(ROOT/'data/external/manifest.json');entry=next(e for e in manifest['maps'] if e['id']=='foodweek-2025')
    save(EVIDENCE,dict(date='2026-12-05',split='development',holdout_executed=False,
        independent_review_completed=False,source_page=entry['source_page'],asset_url=entry['asset_url'],
        source_sha256=digest(raw),image_sha256=base['image_sha256'],base_annotation_sha256=digest(BASE),
        previous_index_sha256=digest(PREVIOUS),revision_index=(REV/'index.json').relative_to(ROOT).as_posix(),
        revision_index_sha256=digest(REV/'index.json'),pdfplumber_version=pdfplumber.__version__,cases=cases,
        visual_review=['16000px page-2 source crop: both numbers and independent orange borders verified',
                       '8000px page-2 directory crop: S0901 Deljoie and S0902 DAL CHIP verified'],
        scoring_policy='Required algorithm comparison remains same v3; v4 is supplemental and must not be compared directly to v3 as an extraction gain.'))


def validate():
    sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
    from venue_map_extraction.evaluation import evaluate,validate_annotation,intersection
    from review_false_positives import load_revision
    load_revision(REV/'index.json');base=read(BASE);revised=read(REV/'foodweek-2025.json')
    assert revised['booths'][:-2]==base['booths']
    masks=validate_annotation(revised,ROOT)
    assert all(intersection(a,b)==0 for i,a in enumerate(masks[-2:],len(masks)-2) for b in masks[:i])
    report=ROOT/'data/evaluations/development-foodweek-layout-2026-12-05.json'
    row=next(r for r in read(report)['results'] if r['map_id']=='foodweek-2025')
    prediction=ROOT/'outputs/development-foodweek-layout-accepted-2026-12-05/foodweek-2025/booths.json'
    assert digest(prediction)==row['prediction_sha256']
    data=read(prediction);v3=evaluate(data,base);v4=evaluate(data,revised)
    matches={m['truth_id']:m for m in v4['thresholds']['0.85']['matches']}
    evidence=read(EVIDENCE)
    for case in evidence['cases']:
        case['v4_match']=matches[case['code']]
        assert matches[case['code']]['prediction']==case['previous_prediction_index']
    evidence['validation']=dict(previous_652_booths_unchanged=True,added_annotation_overlap_pixels=0,
        report=report.relative_to(ROOT).as_posix(),report_sha256=digest(report),prediction_sha256=digest(prediction),
        v3=v3,v4_supplemental=v4)
    save(EVIDENCE,evidence)
    print(json.dumps({label:value['thresholds']['0.85']|{'matches':None} for label,value in [('v3',v3),('v4_supplemental',v4)]},indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True);group.add_argument('--extract',action='store_true');group.add_argument('--validate',action='store_true')
    args=parser.parse_args()
    extract() if args.extract else validate()
