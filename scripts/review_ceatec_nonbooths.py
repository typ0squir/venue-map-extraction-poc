"""Review ten source units separately from the unchanged primary v3 score."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
PREVIOUS=ROOT/'data/annotations/revisions/2026-12-07-ceatec-source-review/index.json'
REV=ROOT/'data/annotations/revisions/2026-12-08-ceatec-nonbooths'
EVIDENCE=ROOT/'data/evaluations/ceatec-nonbooth-review-2026-12-08.json'
TARGETS={8:('rect',9),11:('rect',13),12:('rect',15),44:('rect',48),231:('curve',4593),
         376:('rect',380),377:('rect',382),378:('rect',384),379:('rect',386),416:('rect',422)}

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def create():
    import pdfplumber
    assert not EVIDENCE.exists() and not REV.exists(),'Choose a new revision; never overwrite a preserved review.'
    index=read(PREVIOUS);base_path=ROOT/index['overrides']['ceatec-2025']['path'];base=read(base_path)
    raw=ROOT/'data/external/raw/ceatec-2025.pdf';assert digest(raw)==base['source_sha256']
    assert digest(ROOT/base['image'])==base['image_sha256']
    rows=[];by_id={b['id']:b for b in base['booths']}
    with pdfplumber.open(raw) as pdf:
        page=pdf.pages[0];sx,sy=base['image_size'][0]/page.width,base['image_size'][1]/page.height
        words=page.extract_words(x_tolerance=.5,y_tolerance=.5)
        for number,(kind,path_index) in TARGETS.items():
            tid=f'region-{number:03}';b=by_id[tid];pts=b['polygons'][0]
            bounds=[min(p[0] for p in pts),min(p[1] for p in pts),max(p[0] for p in pts),max(p[1] for p in pts)]
            z=(page.rects if kind=='rect' else page.curves)[path_index]
            source_bounds=[z['x0']*sx,z['top']*sy,z['x1']*sx,z['bottom']*sy]
            delta=max(abs(a-b) for a,b in zip(bounds,source_bounds));assert delta<.002 and z['fill']
            if number!=231:assert all(abs(v-2/3)<.001 for v in z['non_stroking_color'])
            note=('AX Park Stage, printed 5H001, seating and platform visible; service use overrides a printed number.' if number==231 else
                  'Unnumbered solid gray central/backing or lounge-side fixture region, distinct from the adjoining numbered exhibition faces. Exact physical function is not asserted.')
            rows.append(dict(truth_id=tid,source_page=1,source_kind=kind,source_path_index=path_index,
                source_bounds_pixels=source_bounds,source_path=z['path'],source_fill=z['non_stroking_color'],max_coordinate_delta=delta,
                source_visually_reviewed=True,decision='exclude_stage' if number==231 else 'exclude_non_exhibition_gray_core',
                note=note,nearby_text=[w['text'] for w in words if bounds[0]-35<w['x0']*sx<bounds[2]+35 and bounds[1]-15<w['top']*sy<bounds[3]+15]))
    ids={r['truth_id'] for r in rows};revised=deepcopy(base)
    revised['booths']=[b for b in base['booths'] if b['id'] not in ids]
    for r in rows:revised['excluded_regions'].append(dict(deepcopy(by_id[r['truth_id']]),exclusion_reason=r['note'],review_decision=r['decision']))
    revised.update(revision='2026-12-08-ceatec-nonbooths-v7',parent_sha256=digest(base_path),reviewed_on='2026-12-08',
        independent_review_completed=False,revision_notes='Moves nine non-exhibition gray cores and AX Park Stage from booths to excluded_regions. Other 434 v6 units and geometry unchanged. Primary v3 stays frozen.')
    path=REV/'ceatec-2025.json';save(path,revised)
    new_index=deepcopy(index);new_index.update(version=revised['revision'],date='2026-12-08',previous_index=PREVIOUS.relative_to(ROOT).as_posix(),previous_index_sha256=digest(PREVIOUS))
    new_index['overrides']['ceatec-2025']=dict(path=path.relative_to(ROOT).as_posix(),sha256=digest(path),parent_sha256=digest(base_path));save(REV/'index.json',new_index)
    previews=[ROOT/f'outputs/ceatec-final-work-2026-12-08/{name}.jpg' for name in ['full-page','reference-1','reference-2','reference-3']]
    save(EVIDENCE,dict(date='2026-12-08',split='development',holdout_executed=False,independent_review_completed=False,
        reviewer='implementation author; source review, not an independent second review',baseline_commit='0d84ac7',
        source=raw.relative_to(ROOT).as_posix(),source_sha256=digest(raw),input=base['image'],input_sha256=base['image_sha256'],pdfplumber_version=pdfplumber.__version__,
        previous_index=PREVIOUS.relative_to(ROOT).as_posix(),previous_index_sha256=digest(PREVIOUS),
        revision_index=(REV/'index.json').relative_to(ROOT).as_posix(),revision_index_sha256=digest(REV/'index.json'),
        source_urls=['https://www.ceatec.com/2025/download/ja/CEATEC_2025_floormap_venue.pdf','https://www.ceatec.com/2025/en/exhibition/exhibition01.html'],
        reference_units=rows,previews={p.relative_to(ROOT).as_posix():digest(p) for p in previews},
        policy='Source semantics and annotation protocol decide units. Do not delete v3 references or count this change as extraction improvement. Gray alone or lack of a number alone is insufficient; adjoining separately numbered faces and backing layout were reviewed.'))

def validate():
    sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
    from venue_map_extraction.evaluation import evaluate,validate_annotation
    from review_false_positives import load_revision
    load_revision(REV/'index.json');old=read(ROOT/read(PREVIOUS)['overrides']['ceatec-2025']['path']);new=read(REV/'ceatec-2025.json')
    ids={f'region-{i:03}' for i in TARGETS};assert new['booths']==[b for b in old['booths'] if b['id'] not in ids]
    assert len(new['booths'])==434 and new['excluded_regions'][:len(old['excluded_regions'])]==old['excluded_regions']
    validate_annotation(new,ROOT)
    report=ROOT/'data/evaluations/development-ceatec-residual-2026-12-08.json';prediction=ROOT/'outputs/development-ceatec-residual-2026-12-08/ceatec-2025/booths.json'
    row=next(r for r in read(report)['results'] if r['map_id']=='ceatec-2025');assert digest(prediction)==row['prediction_sha256']
    primary=ROOT/'data/annotations/development/ceatec-2025.json';assert digest(primary)==row['annotation_sha256']
    data=read(prediction);scores={name:evaluate(data,a) for name,a in [('v3',read(primary)),('v6',old),('v7',new)]}
    assert [[s['thresholds']['0.85'][k] for k in ['tp','fp','fn']] for s in scores.values()]==[[415,26,28],[416,25,28],[416,25,18]]
    evidence=read(EVIDENCE);evidence['validation']=dict(unchanged_units=434,removed_units=10,excluded_geometry_copied=True,
        primary_annotation_sha256=digest(primary),report_sha256=digest(report),prediction_sha256=digest(prediction),scores=scores)
    save(EVIDENCE,evidence);print('v3 415/26/28; v6 416/25/28; v7 416/25/18; 434 surviving units unchanged')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);g=parser.add_mutually_exclusive_group(required=True)
    g.add_argument('--create',action='store_true');g.add_argument('--validate',action='store_true');args=parser.parse_args()
    create() if args.create else validate()
