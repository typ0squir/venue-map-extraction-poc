"""Audit runtime, full-result preservation, test logs and evaluated source bytes."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[2]
EV=ROOT/'data/evaluations'


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--git-ref',help='Check evaluated production bytes in : (index) or HEAD')
    args=parser.parse_args()
    report=read(EV/'development-runtime-2026-12-14.json')
    comparison=read(EV/'development-runtime-comparison-2026-12-14.json')
    runtime=read(EV/'extraction-runtime-benchmark-2026-12-14.json')
    variants=read(EV/'runtime-transformations-2026-12-14.json')
    sources=report['source_hashes']
    assert sources==comparison['source_hashes']==variants['source_hashes']
    assert {Path(p).name:h for p,h in sources.items()}==runtime['source_hashes']
    for path,expected in sources.items():
        assert digest(ROOT/path)==expected,path
        if args.git_ref:
            spec=f':{path}' if args.git_ref==':' else f'{args.git_ref}:{path}'
            assert hashlib.sha256(subprocess.check_output(['git','show',spec],cwd=ROOT)).hexdigest()==expected,(spec,'evaluated source mismatch')
    summary=comparison['summary']
    assert summary['verified_maps']==summary['unchanged_all_metrics_maps']==30
    assert summary['unchanged_complete_json_maps']==29 and summary['preserved_booth_json']==4996
    assert summary['timeouts']==0 and summary['max_elapsed_seconds']<90
    assert report['protocol']['time_limit_seconds']==90 and not report['protocol']['holdout_executed']
    for key,meta in comparison['reports'].items():
        assert digest(ROOT/meta['path'])==meta['sha256']
        if key!='after':
            assert hashlib.sha256(subprocess.check_output(['git','show',f"e30a26b:{meta['path']}"],cwd=ROOT)).hexdigest()==meta['sha256']
    assert digest(ROOT/comparison['annotation_revision_index'])==comparison['annotation_revision_sha256']
    model=ROOT/'data/models/japan_PP-OCRv4_rec_mobile.onnx'
    assert digest(model)=='e1075a67dba758ecfc7ebc78a10ae61c95ac8fb66a9c86fab5541e33f085cb7a'
    assert len(runtime['records'])==8 and all(r['complete_json_identical'] for r in runtime['records'])
    assert all(r['opencv_threads']==22 for r in runtime['records'])
    prior=read(EV/'development-pifa-cleanup-2026-12-11.json')
    prior_hashes={Path(p).name:h for p,h in prior['source_hashes'].items()}
    current_hashes={Path(p).name:h for p,h in sources.items()}
    for row in runtime['records']:
        assert row['source_hashes']==(prior_hashes if row['label'].startswith('before') else current_hashes)
        assert row['profile_enabled']==row['label'].endswith('profile')
        if not row['profile_enabled']:assert row['elapsed_seconds']<600
    excluded={(r['map_id'],r['label']) for r in runtime['timing_exclusions']}
    assert excluded=={(r['map_id'],r['label']) for r in runtime['records'] if r['elapsed_seconds']>600}
    for row in runtime['records']+variants['results']:
        assert row['complete_json_identical']
        assert digest(ROOT/row['prediction'])==row['prediction_sha256']
    for row in report['results']:
        assert digest(ROOT/row['input'])==row['input_sha256']
        if row['execution_status']=='succeeded':
            assert row['diagnostics']['facilityOcr']['status']=='enabled'
            assert digest(ROOT/'outputs/development-runtime-2026-12-14'/row['map_id']/'booths.json')==row['prediction_sha256']
    logs=ROOT/'outputs/runtime-work-2026-12-14'
    python_log=(logs/'python-tests.log').read_text(encoding='utf-8')
    node_log=(logs/'node-tests.log').read_text(encoding='utf-8')
    assert re.search(r'Ran 375 tests',python_log) and re.search(r'\nOK\s*$',python_log)
    assert '# tests 6' in node_log and '# fail 0' in node_log
    files=[EV/name for name in ['development-runtime-2026-12-14.json','development-runtime-comparison-2026-12-14.json',
                               'extraction-runtime-benchmark-2026-12-14.json','runtime-transformations-2026-12-14.json']]
    files += [logs/'python-tests.log',logs/'node-tests.log']
    result=dict(date='2026-12-14',source_hashes=sources,checks=dict(
        development_maps=30,all_v3_metrics_identical=True,complete_success_json_identical=29,preserved_booths=4996,
        timeout_seconds=90,timeouts=0,transformed_full_json_identical=2,python_tests=375,node_tests=6,
        original_reports_preserved=True,ocr_model_verified=True,holdout_executed=False),
        artifacts={p.relative_to(ROOT).as_posix():digest(p) for p in files})
    target=EV/'development-runtime-validation-2026-12-14.json'
    content=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if target.exists():assert target.read_text(encoding='utf-8')==content,'Keep prior audit'
    else:target.write_text(content,encoding='utf-8',newline='\n')
    print(json.dumps(result['checks'],indent=2),flush=True)
    if args.git_ref:print('Evaluated sources equal',args.git_ref,flush=True)


if __name__=='__main__':main()
