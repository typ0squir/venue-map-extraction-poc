"""Reproduce LeadingAge outputs and trace individual v3 errors to the original ink."""
import argparse
from collections import Counter
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from compare_leadingage_recovery import (AFTER, BEFORE, OLD, NEW, ROOT, TARGET, WORK, INDEX, artifact,
                                         read, save, compact, reference, digest, load_revision)
from analyze_crca_recovery import footprints, best_stage
from venue_map_extraction import extractor
from venue_map_extraction.evaluation import Footprint, evaluate, intersection, iou_matrix, validate_annotation
from venue_map_extraction.triangular_stands import reconcile_triangular_stands


# Manual source review. No booth IDs or source coordinates enter the detector.
HIGHLIGHTS = set('416 412 408 404 401 301 214 210 206 202 201 501 502 503 101 102 103'.split())
CROSSES = set('415 416 409 412 408 401 403 404 309 308 301 302 304 205 201 204 101'.split())
OLD_SWATCHES = ['214','102','502','202',None]


def extract(image,trace=None):
    def capture(name):
        original = getattr(extractor,name)
        def inspect(*args,**kw):
            answer = original(*args,**kw)
            if name=='find_outlined_booths':
                trace[name] = [Footprint(r.x,r.y,np.ones((r.h,r.w),bool)) for r in answer]
            else:
                trace[name] = [Footprint(r.x,r.y,r.mask>0) for r in answer[0]]
            return answer
        return inspect

    prior = []
    def stage(source,data,frames):
        assert frames is None  # Colored extraction succeeds on all three images.
        prior.append(deepcopy(data))
        return reconcile_triangular_stands(source,data)

    with ExitStack() as stack:
        stack.enter_context(patch.object(extractor,'reconcile_triangular_stands',stage))
        if trace is not None:
            for name in ('find_outlined_booths','_regions','_without_text_rows','_boundary_regions','_framed_regions'):
                stack.enter_context(patch.object(extractor,name,capture(name)))
        after = extractor.extract_map(image)
    assert len(prior)==1 and prior[0]!=after
    assert reconcile_triangular_stands(image,prior[0]) == after
    assert reconcile_triangular_stands(image,after) == after
    return prior[0],after


def explain(before,after,trace,annotation):
    truth = validate_annotation(annotation,ROOT)
    prior = footprints(before,annotation['image_size'][::-1])
    matrix = iou_matrix(prior,truth)
    scores = evaluate(after,annotation)
    assert scores['exact_map_pass_at_85']
    matched = {m['truth_id']:m for m in scores['thresholds']['0.85']['matches']}
    stages = {k:best_stage(regions,truth) for k,regions in trace.items()}
    frames = after['diagnostics']['triangleFrames']
    proposals = {f['finalPredictionIndex']:(frame,f) for frame in frames for f in frame['faces']}
    missed = []
    for j,booth in enumerate(annotation['booths']):
        key = booth['id']
        match = matched[key]
        frame,face = proposals[match['prediction']]
        flags = (key in HIGHLIGHTS,key in CROSSES)
        review = {(False,False):'plain',(True,False):'highlight',(False,True):'cross',
                  (True,True):'cross_over_highlight'}[flags]
        assert (face['highlight_hue'] is not None) == flags[0],key
        indices = np.flatnonzero(matrix[:,j]).tolist()
        missed.append(dict(truth_id=key,source_review=review,reference_polygon=booth['polygons'],
            cause='inset_only' if indices else 'no_predicted_overlap',prior_predictions=indices,
            best_prior_iou=float(matrix[:,j].max()),stage_best_mask_iou={k:v[j] for k,v in stages.items()},
            numbered_faces=len(frame['faces']),frame_bounds=frame['bounds'],detected_face=face,
            after_iou=match['iou']))
    removed = {r['candidateIndex']:r for r in after['diagnostics']['triangleRejections']}
    extras = []
    for i,p in enumerate(prior):
        ids = [annotation['booths'][j]['id'] for j in np.flatnonzero(matrix[i])]
        source = OLD_SWATCHES[i]
        assert ids == ([source] if source else [])
        if source:
            assert intersection(p,truth[int(matrix[i].argmax())]) == p.area
        assert removed[i]['reason'] == ('inset_highlight' if source else 'highlight_key')
        extras.append(dict(prediction_index=i,source_review='number_background' if source else 'upgrade_legend',
            related_truth=source,prior_iou=float(matrix[i].max()),rejection=removed[i],
            bounds_pixels=[p.x,p.y,p.pixels.shape[1],p.pixels.shape[0]]))
    assert len(extras)==5 and len(missed)==54
    return dict(before_region_counts={k:len(v) for k,v in trace.items()},
        before_max_mask_iou_by_stage={k:max(v) for k,v in stages.items()},
        fn_causes=Counter(r['cause'] for r in missed),fn_markings=Counter(r['source_review'] for r in missed),
        fp_sources=Counter(r['source_review'] for r in extras),
        frames_by_numbered_faces=Counter(str(len(f['faces'])) for f in frames),
        min_iou=min(r['after_iou'] for r in missed),
        false_negatives=missed,false_positives=extras)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work',type=Path,default=WORK/'replay')
    parser.add_argument('--output',type=Path,default=artifact('diagnosis'))
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True,exist_ok=True)
    revision = load_revision(INDEX)
    assert TARGET not in revision['overrides']
    labels = ROOT/'data/annotations/development'/f'{TARGET}.json'
    annotation = read(labels)
    source = ROOT/annotation['image']
    pdf = ROOT/f'data/external/raw/{TARGET}.pdf'
    assert digest(pdf)==annotation['source_sha256']
    report = read(AFTER)
    for path,sha in report['source_hashes'].items():
        assert digest(ROOT/path)==sha,path
    image = cv2.imread(str(source))
    trace = {}
    old,new = extract(image,trace)
    for raw,directory,prediction in [(BEFORE,OLD,old),(AFTER,NEW,new)]:
        row = next(r for r in read(raw)['results'] if r['map_id']==TARGET)
        saved = directory/TARGET/'booths.json'
        assert row['input_sha256']==digest(source) and row['prediction_sha256']==digest(saved)
        assert prediction==read(saved) and evaluate(prediction,annotation)==row['metrics']
    result = dict(date='2026-12-16',split='development',holdout_executed=False,independent_review_completed=False,
        source_hashes=report['source_hashes'],before_report=reference(BEFORE),after_report=reference(AFTER),
        revision=reference(INDEX),annotation=reference(labels),pdf=reference(pdf),source=reference(source),
        before=reference(OLD/TARGET/'booths.json'),after=reference(NEW/TARGET/'booths.json'),
        diagnosis=explain(old,new,trace,annotation),
        method='Full images with automatic partition and scale, 3m. Capture before the new final stage, verify reapplication and agreement with both full runs on the original. Compare intermediate masks before export. Source reviewed by implementer. Variants excluded from the aggregate.',
        variants=[])
    print({k:v for k,v in result['diagnosis'].items() if not isinstance(v,list)},flush=True)
    for name,scale in [('area_0.8',.8),('jpeg90',1.)]:
        if scale<1:
            resized = cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
            encoded = cv2.imencode('.png',resized)[1]
        else:
            encoded = cv2.imencode('.jpg',image,[cv2.IMWRITE_JPEG_QUALITY,90])[1]
        path = work/(name+('.png' if scale<1 else '.jpg'))
        if path.exists():
            assert path.read_bytes()==encoded.tobytes()
        else:
            path.write_bytes(encoded.tobytes())
        pixels = cv2.imdecode(encoded,cv2.IMREAD_COLOR)
        projected = deepcopy(annotation)
        projected['image_size'] = list(pixels.shape[:2][::-1])
        for booth in projected['booths']:
            booth['polygons'] = (np.asarray(booth['polygons'])*scale).tolist()
        before,after = extract(pixels)
        record = dict(name=name,source=reference(path),image_size=projected['image_size'],coordinate_scale=scale)
        for mode,data in [('before',before),('after',after)]:
            output = work/f'{name}-{mode}.json'
            save(output,data)
            record[mode] = dict(prediction=reference(output),metrics=compact(evaluate(data,projected)))
        result['variants'].append(record)
        print(name,record['before']['metrics']['thresholds']['0.85'],record['after']['metrics'],flush=True)
    save(args.output,result)


if __name__=='__main__':
    main()
