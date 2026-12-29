"""Retain and same-v3 score the first full timeout run; label the aborted run."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from review_false_positives import digest,load_revision
from rescore_annotation_revision import rescore


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    report=ROOT/'data/evaluations/development-ceatec-cleanup-attempt1-2026-12-08.json'
    revision=ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json'
    result=rescore(report,ROOT/'outputs/development-ceatec-cleanup-2026-12-08',load_revision(revision))
    partial=ROOT/'data/evaluations/development-ceatec-cleanup-interrupted-2026-12-08.json'
    aborted=json.loads(partial.read_text(encoding='utf-8'))
    result.update(date='2026-12-08',split='development',holdout_executed=False,independent_review_completed=False,
        revision_index=revision.relative_to(ROOT).as_posix(),revision_index_sha256=digest(revision),
        disposition='First complete attempt rejected for World Dental 90-second timeout; failed map scored empty, never substituted by a single-map retry.',
        interrupted=dict(report=partial.relative_to(ROOT).as_posix(),report_sha256=digest(partial),
            completed_rows=len(aborted['results']),scored_as_full_evaluation=False,
            reason='Stopped after 5 completed maps when a synthetic image-margin probe found an empty expanded title crop. Added bounds guard and regression; final full30 started from scratch.'))
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result['after']['all_development'],indent=2))


if __name__=='__main__':main()
