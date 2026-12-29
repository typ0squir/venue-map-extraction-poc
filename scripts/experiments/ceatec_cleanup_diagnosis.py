"""Tie the last real CEATEC miss and all prior FPs to source-only stage evidence.

Human semantic categories below come from the source panels, not production
rules. Run after the four-variant replay has captured the actual stage inputs.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest
from venue_map_extraction.cad_diagram_filter import diagram_rejections
from venue_map_extraction.drawing_clutter import source_boxes


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['comparison','errors','run-dir','output']:parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();comparison=read(args.comparison);errors=read(args.errors)
    current=next(m for m in comparison['maps'] if m['map_id']=='ceatec-2025')
    report=read(ROOT/comparison['current_report']);row=next(r for r in report['results'] if r['map_id']=='ceatec-2025')
    old=read(ROOT/'outputs/development-ceatec-final-2026-12-08/ceatec-2025/booths.json')
    final=read(args.run_dir/'ceatec-2025/booths.json');stage_path=ROOT/current['drawing_stage_input']
    stage=read(stage_path);assert digest(stage_path)==current['drawing_stage_input_sha256']
    image=cv2.imdecode(np.fromfile(ROOT/row['input'],np.uint8),1);notes=[]
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV);boxes=source_boxes(stage)
    rejects=diagram_rejections(hsv,boxes,stage['booths'],observations=notes)
    assert rejects==diagram_rejections(hsv,boxes,stage['booths'])
    observations={n['candidateIndex']:n for n in notes};by_id={b['id']:i for i,b in enumerate(stage['booths'])}
    categories={**dict.fromkeys([1,7,8,9,12,15],'title_strip'),
        **dict.fromkeys([0,3,5,6,10,11,13,14,16,17,18,20,22,23],'furniture_or_stage'),
        **dict.fromkeys([2,4,19,21],'crossed_facility'),24:'legend_icon',318:'real_pavilion_missing_in_v3'}
    source_notes={0:'Repeated desk/chair symbols at the wall',1:'General Exhibits title',
        2:'Upper/lower triangular fragment of a crossed green facility box',3:'Special invitation lounge furniture',
        4:'Upper/lower triangular fragment of a crossed green facility box',5:'Working lounge furniture',6:'Working lounge furniture',
        7:'Partners & Global Park title fragment',8:'Partners & Global Park title fragment',9:'General Exhibits title',
        10:'Rest-area furniture',11:'Repeated desk/chair symbols at the wall',12:'AX Park title',13:'Working lounge furniture',
        14:'Working lounge furniture',15:'Next Generation Park title',16:'Working lounge furniture',
        17:'Repeated furniture symbols in the Next Generation area; exact facility purpose not asserted',
        18:'AX Park Stage furniture within reviewed nonexhibition region-231',
        19:'Upper/lower triangular fragment of a crossed green facility box',20:'Special invitation lounge furniture',
        21:'Upper/lower triangular fragment of a crossed green facility box',22:'Special invitation lounge furniture',
        23:'Special invitation lounge furniture',24:'Emergency exit icon in a ruled bilingual legend',
        318:'Numbered 4H001 pavilion; added in v6 and preserved in v7'}
    prior_errors_path=ROOT/'data/evaluations/development-ceatec-final-errors-2026-12-08.json'
    prior_errors=read(prior_errors_path);fps=[c for c in prior_errors['false_positives'] if c['map_id']=='ceatec-2025']
    assert {c['prediction_index'] for c in fps}==set(categories)
    pairs={p['prior']:p['current'] for p in current['prediction_correspondence']};cases=[]
    for fp in fps:
        i=fp['prediction_index'];stage_index=by_id[old['booths'][i]['id']]
        assert old['booths'][i]==stage['booths'][stage_index]
        cases.append(dict(prior_prediction_index=i,booth_id=old['booths'][i]['id'],stage_index=stage_index,
            bounds_pixels=fp['bounds_pixels'],source_category=categories[i],source_observation=source_notes[i],
            rejection=rejects.get(stage_index),stage_observation=observations.get(stage_index),
            removed=i in current['lost_prediction_indices'],current_prediction_index=pairs.get(i)))
    assert {c['prior_prediction_index'] for c in cases if c['removed']}==set(range(25))
    assert {by_id[old['booths'][i]['id']] for i in range(25)}==set(rejects)
    assert all(bool(c['rejection'])==c['removed'] for c in cases)
    prior_trace_path=ROOT/'data/evaluations/development-ceatec-final-trace-2026-12-08.json'
    prior_miss=next(c for c in read(prior_trace_path)['cases'] if c['truth_id']=='region-317')
    matches={c['truth_id']:c for c in current['after']['thresholds']['0.85']['matches']}
    old_matches={c['truth_id']:c for c in current['before']['thresholds']['0.85']['matches']}
    reference_path=ROOT/'data/evaluations/ceatec-nonbooth-review-2026-12-08.json'
    excluded={c['truth_id'] for c in read(reference_path)['reference_units']}
    missing=[c for c in errors['false_negatives'] if c['map_id']=='ceatec-2025']
    assert {c['truth_id'] for c in missing}==excluded
    additions=final['diagnostics']['occludedCadFrameAdditions'];assert len(additions)==1
    addition=additions[0]
    assert addition['finalPredictionIndex']==matches['region-317']['prediction']
    assert addition['adjustedBoothFinalIndex']==matches['region-318']['prediction']
    paths=dict(prior_errors=prior_errors_path,prior_trace=prior_trace_path,reference_review=reference_path,
        comparison=args.comparison,errors=args.errors,drawing_stage_input=stage_path,
        occluded_stage_input=ROOT/current['occluded_stage_input'],source_pdf=ROOT/'data/external/raw/ceatec-2025.pdf')
    result=dict(date=report['date'],split='development',holdout_executed=False,independent_review_completed=False,
        baseline_commit='90a2936',input=row['input'],input_sha256=row['input_sha256'],
        annotation_sha256=row['annotation_sha256'],source_hashes=report['source_hashes'],
        source_pdf_url='https://www.ceatec.com/2025/download/ja/CEATEC_2025_floormap_venue.pdf',
        observations_do_not_change_rejections=True,
        protocol='Prior FP semantic categories are author source review. Algorithm evidence replayed on captured pre-drawing input; no GT, event name or PDF text is passed to production. Row anchors and adjustedBoothIndex are pre-filter indices; final indices are explicit.',
        summary=dict(prior_v3_fp=26,removed_nonbooths=25,retained_real_pavilion=1,new_fp=0,
            source_categories=dict(Counter(c['source_category'] for c in cases)),
            rejection_reasons=dict(Counter(c['rejection']['reason'] for c in cases if c['rejection'])),
            actual_missing_before=1,actual_missing_after=0,remaining_v3_reference_misses=len(missing)),
        actual_missing=dict(truth_id='region-317',printed_number='5H324',prior_trace=prior_miss,
            root_cause='Company print occludes lower-left corner and shared boundary; prior 5H321 top intrudes by two pixels.',
            stage_addition=addition,final_match=matches['region-317'],
            adjusted_neighbor=dict(truth_id='region-318',printed_number='5H321',before=old_matches['region-318'],after=matches['region-318'])),
        false_positive_cases=cases,remaining_v3_reference_misses=missing)
    for key,p in paths.items():result[key]=p.resolve().relative_to(ROOT).as_posix();result[key+'_sha256']=digest(p)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['summary'],indent=2))


if __name__=='__main__':main()
