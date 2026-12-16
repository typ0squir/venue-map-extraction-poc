"""Trace the old color path and every old CRCA error against fixed source pixels."""
import argparse
from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from compare_crca_recovery import (AFTER, BEFORE, EV, INDEX, NEW, OLD, ROOT,
                                    TARGET, compact, digest, load_revision, read, reference, save)
from venue_map_extraction import extractor
from venue_map_extraction.evaluation import (Footprint, evaluate, footprint, iou_matrix,
                                            intersection, validate_annotation)
from venue_map_extraction.render import rings
from venue_map_extraction.open_partitions import reconcile_open_partitions


def footprints(data, shape):
    unit = data['hall']['unitSizePixels']
    origin = data['hall']['originPixels']
    return [footprint([((np.array(p)+[b['x'],b['y']])*unit+origin).tolist() for p in rings(b)],
                      shape, xor='polygons' in b) for b in data['booths']]


def run(image, trace=None):
    """Capture the uninterrupted full run immediately before its new final stage."""
    def capture(name):
        original = getattr(extractor,name)
        def wrapped(*args,**kwargs):
            result = original(*args,**kwargs)
            if name=='find_outlined_booths':
                trace[name] = [Footprint(r.x,r.y,np.ones((r.h,r.w),bool)) for r in result]
            else:
                trace[name] = [Footprint(r.x,r.y,r.mask>0) for r in result[0]]
            return result
        return wrapped

    inputs = []
    def last_stage(source, data, proposals):
        assert proposals is None  # no alternative fallback for these three images
        inputs.append(deepcopy(data))
        return reconcile_open_partitions(source,data)
    with ExitStack() as stack:
        stack.enter_context(patch.object(extractor,'reconcile_open_partitions',last_stage))
        if trace is not None:
            for name in ['find_outlined_booths','_regions','_without_text_rows','_boundary_regions','_framed_regions']:
                stack.enter_context(patch.object(extractor,name,capture(name)))
        after = extractor.extract_map(image)
    assert len(inputs)==1 and inputs[0]!=after
    assert reconcile_open_partitions(image,inputs[0])==after
    assert reconcile_open_partitions(image,after)==after
    return inputs[0],after


def best_stage(regions, truth):
    matrix = iou_matrix(regions,truth)
    return [float(v) for v in matrix.max(axis=0)] if regions else [0.]*len(truth)


def replay_last_stage(report):
    """Isolate the new stage on prior successes. Never substitute a replay for a timed result."""
    current = {r['map_id']:r for r in report['results']}
    replayed = []
    for row in read(BEFORE)['results']:
        if row['execution_status'] != 'succeeded':
            continue
        key = row['map_id']
        source = ROOT/row['input']
        saved = OLD/key/'booths.json'
        assert digest(source) == row['input_sha256'] and digest(saved) == row['prediction_sha256']
        image = cv2.imdecode(np.fromfile(source,dtype=np.uint8),cv2.IMREAD_COLOR)
        prior = read(saved)
        replay = reconcile_open_partitions(image,deepcopy(prior))
        same = replay == prior
        assert same == (key != TARGET),key
        reproduced = None
        if current[key]['execution_status'] == 'succeeded':
            path = NEW/key/'booths.json'
            assert digest(path) == current[key]['prediction_sha256']
            reproduced = replay == read(path)
            assert reproduced,key
        replayed.append(dict(map_id=key,before=reference(saved),unchanged=same,
                             before_booths=len(prior['booths']),matches_full_run=reproduced))
    return replayed


def analyze(before,after,trace,truth,annotation):
    shape = annotation['image_size'][::-1]
    prior = footprints(before,shape)
    scores = evaluate(after,annotation)
    assert scores['exact_map_pass_at_85']
    corrected = {m['truth_id']:m for m in scores['thresholds']['0.85']['matches']}
    evidence = {r['finalPredictionIndex']:r for r in after['diagnostics']['openPartitionAdditions']}
    stage_scores = {key:best_stage(regions,truth) for key,regions in trace.items()}
    overlaps = np.array([[intersection(p,t) for t in truth] for p in prior])
    ious = iou_matrix(prior,truth)
    missed = []
    for j, booth in enumerate(annotation['booths']):
        idx = booth['id']
        match = corrected[idx]
        proposal = evidence[match['prediction']]
        best = float(ious[:,j].max())
        related = np.flatnonzero(overlaps[:,j]).tolist()
        spatial = 'boundary_mismatch' if best>=.5 else 'partial_coverage' if related else 'no_predicted_overlap'
        missed.append(dict(truth_id=idx,source_polygon=booth['polygons'],spatial_class=spatial,
            best_prior_iou=best,prior_predictions=related,stage_best_mask_iou={k:v[j] for k,v in stage_scores.items()},
            cause='open_face_without_matching_fill' if not related else 'highlight_not_full_partition',
            new_geometry=proposal,after_iou=match['iou']))
    # Visual source review of the frozen old indices. Keep these human-readable
    # annotations separate from the production geometry and rejection reasons.
    observed = {
        'corner_illustration':[0,1,2], 'repeated_glyph':[3,6,11,19,22,23,24],
        'caption_highlight':[4,5,7,8,9,10,12,13,14,15,16,17,18,20,21],
        'highlight_legend':[25],
    }
    removed = {row['candidateIndex']:row for row in after['diagnostics']['openPartitionRejections']}
    extras = []
    for reason, indices in observed.items():
        for i in indices:
            p = prior[i]
            assert removed[i]['reason']==reason and removed[i]['boothId']==before['booths'][i]['id']
            best = float(ious[i].max())
            j = int(np.argmax(overlaps[i]))
            if best>=.5:
                category = 'boundary_mismatch'
            elif overlaps[i,j]>=.8*p.area and overlaps[i,j]<.5*truth[j].area:
                category = 'contained_fragment'
            elif best>=.1 or overlaps[i,j]>=.25*p.area:
                category = 'partial_booth_overlap'
            else:
                category = 'outside_reference'
            extras.append(dict(prediction_index=i,source_review=reason,spatial_class=category,
                bounds_pixels=[p.x,p.y,p.pixels.shape[1],p.pixels.shape[0]],best_prior_iou=best,
                overlapping_truth=[annotation['booths'][t]['id'] for t in np.flatnonzero(overlaps[i])],
                original_color=before['booths'][i]['color'],rejection=removed[i]))
    assert sorted(e['prediction_index'] for e in extras)==list(range(len(prior)))==list(range(26))
    assert len(missed)==124
    return dict(before_region_counts={key:len(v) for key,v in trace.items()},
                before_best_mask_iou_by_stage={key:max(values) for key,values in stage_scores.items()},
                fn_spatial=Counter(r['spatial_class'] for r in missed),
                fn_causes=Counter(r['cause'] for r in missed),
                fp_spatial=Counter(r['spatial_class'] for r in extras),
                fp_source_review=Counter(r['source_review'] for r in extras),
                recovery=Counter(r['new_geometry']['kind'] for r in missed),
                min_iou=min(r['after_iou'] for r in missed),
                false_negatives=missed,false_positives=sorted(extras,key=lambda e:e['prediction_index']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, default=ROOT/'outputs/crca-work-2026-12-16/replay')
    parser.add_argument('--output', type=Path, default=EV/'development-crca-recovery-diagnosis-2026-12-16.json')
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True,exist_ok=True)
    revision = load_revision(INDEX)
    annotation_path = ROOT/revision['overrides'].get(TARGET,{}).get('path',f'data/annotations/development/{TARGET}.json')
    annotation = read(annotation_path)
    truth = validate_annotation(annotation, ROOT)
    source = ROOT/annotation['image']
    pdf = ROOT/'data/external/raw/crca-2024.pdf'
    assert digest(pdf)==annotation['source_sha256']
    report = read(AFTER)
    for path,sha in report['source_hashes'].items():
        assert digest(ROOT/path)==sha,path
    image = cv2.imread(str(source))
    trace = {}
    old, new = run(image,trace)
    for raw,directory,prediction in [(BEFORE,OLD,old),(AFTER,NEW,new)]:
        row = next(r for r in read(raw)['results'] if r['map_id']==TARGET)
        path = directory/TARGET/'booths.json'
        assert row['input_sha256']==digest(source) and row['prediction_sha256']==digest(path)
        assert prediction==read(path) and evaluate(prediction,annotation)==row['metrics']
    diagnosis = analyze(old,new,trace,truth,annotation)
    print({k:v for k,v in diagnosis.items() if not isinstance(v,list)},flush=True)
    result = dict(date='2026-12-16',split='development',holdout_executed=False,independent_review_completed=False,
                  source_hashes=report['source_hashes'],prior_report=reference(BEFORE),report=reference(AFTER),
                  source=reference(source),pdf=reference(pdf),annotation=reference(annotation_path),
                  revision_index=reference(INDEX),before=reference(OLD/TARGET/'booths.json'),
                  after=reference(NEW/TARGET/'booths.json'),diagnosis=diagnosis,
                  method='Full source images with automatic scale and partition, unit_meters=3. Capture the pre-stage JSON and verify the final stage independently and on reapplication. Original pre-stage and final JSON equal the two full evaluations. Stage overlaps use pre-export masks, not final scored polygons. Source review by implementer. Variants are excluded from the development aggregate.',
                  variants=[])
    for name,scale in [('area_0.8',.8),('jpeg90',1)]:
        path = work/(name+('.png' if scale!=1 else '.jpg'))
        if scale!=1:
            resized = cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
            encoded = cv2.imencode('.png',resized)[1]
        else:
            encoded = cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,90])[1]
        if path.exists():
            assert path.read_bytes()==encoded.tobytes()
        else:
            path.write_bytes(encoded.tobytes())
        pixels = cv2.imdecode(encoded,cv2.IMREAD_COLOR)
        projected = deepcopy(annotation)
        projected['image_size'] = list(pixels.shape[:2][::-1])
        for b in projected['booths']:
            b['polygons'] = [(np.asarray(p)*scale).tolist() for p in b['polygons']]
        before, after = run(pixels)
        record = dict(name=name,source=reference(path),image_size=projected['image_size'],coordinate_scale=scale)
        for mode,data in [('before',before),('after',after)]:
            output = work/f'{name}-{mode}.json'
            save(output,data)
            record[mode] = dict(prediction=reference(output),metrics=compact(evaluate(data,projected)))
        result['variants'].append(record)
        print(name,record['before']['metrics']['thresholds']['0.85'],record['after']['metrics'],flush=True)
    result['last_stage_on_prior_successes'] = replay_last_stage(report)
    save(args.output,result)


if __name__=='__main__':
    main()
