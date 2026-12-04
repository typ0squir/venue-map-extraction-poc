"""Rescore saved development predictions with an explicit annotation revision.

No extraction is run. Historical reports and canonical annotations are read-only.
Unchanged maps reuse their frozen metrics after input/reference/prediction hashes
and the evaluator version have been checked. Each changed map is rescored.
"""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

from review_false_positives import ROOT, digest, load_revision
from venue_map_extraction.evaluation import evaluate, intersection, validate_annotation

STAGES = [
    ('development-baseline-2026-11-30-full', 'development-baseline-full'),
    ('development-boundary-improvement-2026-11-30', 'development-boundary-improvement-full'),
    ('development-candidate-filter-2026-12-01', 'development-candidate-filter-2026-12-01'),
    ('development-recall-recovery-2026-12-01', 'development-recall-recovery-2026-12-01'),
    ('development-local-frames-2026-12-01', 'development-local-frames-2026-12-01'),
]


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def summarize(rows):
    summary = {}
    for label, subset in [('all_development', rows),
                          ('external_development', [r for r in rows if r['map_id'] != 'original-sample'])]:
        group = dict(maps=len(subset), execution_status=dict(Counter(r['execution_status'] for r in subset)),
                     predicted=sum(r['metrics']['predicted'] for r in subset),
                     expected=sum(r['metrics']['expected'] for r in subset),
                     overlap_pixels=sum(r['metrics']['overlap_pixels'] for r in subset),
                     out_of_bounds_predictions=sum(r['metrics']['out_of_bounds_predictions'] for r in subset),
                     exact_map_pass_at_85=sum(r['metrics']['exact_map_pass_at_85'] for r in subset), thresholds={})
        for threshold in ['0.5', '0.85']:
            scores = [r['metrics']['thresholds'][threshold] for r in subset]
            tp, fp, fn = (sum(m[k] for m in scores) for k in ['tp', 'fp', 'fn'])
            group['thresholds'][threshold] = dict(tp=tp, fp=fp, fn=fn,
                macro_f1=sum(m['f1'] for m in scores)/len(scores),
                micro_f1=2*tp/(2*tp+fp+fn), precision=tp/(tp+fp) if tp+fp else 0,
                recall=tp/(tp+fn) if tp+fn else 0)
        summary[label] = group
    return summary


def rescore(report_path, run_dir, revision):
    original = read(report_path)
    manifest = read(ROOT/'data/external/manifest.json')
    entries = {e['id']: e for e in manifest['maps']+manifest['legacy_development_maps'] if e['split']=='development'}
    rows = deepcopy(original['results'])
    if original['split'] != 'development' or {r['map_id'] for r in rows} != set(entries) or len(rows) != len(entries):
        raise ValueError('Require all and only the 30 frozen development maps')
    if original['manifest_sha256'] != revision['base_manifest_sha256']:
        raise ValueError('Historical report uses a different manifest')
    scorer = 'src/venue_map_extraction/evaluation.py'
    if original['source_hashes'][scorer] != digest(ROOT/scorer):
        raise ValueError('Cannot reuse metrics from a different evaluator version')
    changed = []
    for row in rows:
        key = row['map_id']; entry = entries[key]
        parent = ROOT/(entry['annotation_path'] if key=='original-sample' else f'data/annotations/development/{key}.json')
        if digest(parent) != row['annotation_sha256'] or digest(ROOT/row['input']) != row['input_sha256']:
            raise ValueError(f'Frozen reference or input changed: {key}')
        data = None
        if row['execution_status'] == 'succeeded':
            path = run_dir/key/'booths.json'
            if digest(path) != row['prediction_sha256']:
                raise ValueError(f'Prediction changed: {key}')
            if key in revision['overrides']:
                data = read(path)
        if key not in revision['overrides']:
            continue
        override = revision['overrides'][key]
        if override['parent_sha256'] != row['annotation_sha256']:
            raise ValueError('Wrong revision parent')
        annotation = read(ROOT/override['path'])
        if annotation['map_id'] != key or annotation['image_sha256'] != row['input_sha256'] or annotation['image'] != row['input']:
            raise ValueError('Revision targets a different map or input')
        footprints = validate_annotation(annotation, ROOT)
        overlap = sum(intersection(a,b) for i,a in enumerate(footprints) for b in footprints[i+1:])
        if overlap:
            raise ValueError('Revised truth contains overlapping booths')
        before = row['metrics']
        row['metrics'] = evaluate(data, annotation)
        changed.append(dict(map_id=key, prediction_sha256=row.get('prediction_sha256'),
                            parent_annotation_sha256=row['annotation_sha256'], annotation_sha256=override['sha256'],
                            annotation_validation=dict(booths=len(footprints), overlap_pixels=overlap,
                                                       bounds_ids_and_image_hash_valid=True),
                            before=before, after=row['metrics']))
    if {r['map_id'] for r in changed} != set(revision['overrides']):
        raise ValueError('Unused annotation override')
    return dict(report=report_path.relative_to(ROOT).as_posix(), report_sha256=digest(report_path),
                run_dir=run_dir.relative_to(ROOT).as_posix(), source_hashes=original['source_hashes'],
                before=summarize(original['results']), after=summarize(rows),
                reused_unchanged_maps=[r['map_id'] for r in rows if r['map_id'] not in revision['overrides']],
                changed_maps=changed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision-index', type=Path, default=ROOT/'data/annotations/revisions/2026-12-01-source-review/index.json')
    parser.add_argument('--stage', nargs=2, action='append', metavar=('REPORT', 'RUN_DIR'), help='Repeat for compared saved runs; defaults to all five historical stages')
    parser.add_argument('--output', type=Path, default=ROOT/'data/evaluations/development-source-review-rescore-2026-12-01.json')
    args = parser.parse_args()
    revision = load_revision(args.revision_index)
    stages = args.stage or [(str(ROOT/f'data/evaluations/{name}.json'), str(ROOT/'outputs'/directory)) for name,directory in STAGES]
    result = dict(schema_version=1, date=revision['date'], split='development',
                  method='rescore_saved_predictions', extractor_executed=False, holdout_executed=False,
                  revision_index=args.revision_index.resolve().relative_to(ROOT).as_posix(),
                  revision_index_sha256=digest(args.revision_index), independent_review_completed=False,
                  note='Annotation correction changes scoring, not predictions. Do not mix v1 and v2 stage metrics.', stages=[])
    for report, directory in stages:
        stage = rescore(Path(report).resolve(), Path(directory).resolve(), revision)
        result['stages'].append(stage)
        score = stage['changed_maps'][0]['after']['thresholds']['0.85']
        print(Path(report).stem, {k:score[k] for k in ['tp','fp','fn','f1']}, flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    main()
