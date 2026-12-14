"""Replay pinned e30a26b and current extraction sequentially, without CPU contention."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
BASELINE='e30a26b'


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=ROOT/'outputs/runtime-benchmark-2026-12-14')
    parser.add_argument('--profile-dir',type=Path,help='Reuse exploratory profiles only if all source hashes match')
    args=parser.parse_args();work=args.output_dir.resolve()
    if args.profile_dir:args.profile_dir=args.profile_dir.resolve()
    assert not (work/'benchmark.json').exists(),'Keep previous measurements'
    baseline=read(ROOT/'data/evaluations/development-pifa-cleanup-2026-12-11.json')
    source=work/'baseline-src'
    for path,expected in baseline['source_hashes'].items():
        blob=subprocess.check_output(['git','show',f'{BASELINE}:{path}'],cwd=ROOT)
        assert hashlib.sha256(blob).hexdigest()==expected,path
        target=source/Path(path).relative_to('src');target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(blob)
    current={p.name:digest(p) for p in sorted((ROOT/'src/venue_map_extraction').glob('*.py'))}
    records=[]
    def run(map_id,label,source_root,profile):
        expected={Path(p).name:h for p,h in baseline['source_hashes'].items()} if label.startswith('before') else current
        if profile and args.profile_dir:
            previous=args.profile_dir/('before' if label.startswith('before') else 'after-profile')/map_id/'measurement.json'
            if previous.is_file():
                measurement=read(previous)
                if measurement['source_hashes']==expected:
                    assert measurement['complete_json_identical'] and digest(ROOT/measurement['prediction'])==measurement['prediction_sha256']
                    records.append(dict(measurement,label=label,reused_measurement=previous.relative_to(ROOT).as_posix()))
                    return
                print('Discarding exploratory profile with mismatched source metadata:',map_id,label,flush=True)
        command=[sys.executable,'-X','utf8',str(ROOT/'scripts/experiments/profile_extraction_runtime.py'),
                 '--map',map_id,'--label',label,'--source-root',str(source_root),'--output-dir',str(work)]
        if not profile:command.append('--no-profile')
        subprocess.run(command,cwd=ROOT,check=True)
        measurement=read(work/label/map_id/'measurement.json')
        assert measurement['source_hashes']==expected
        records.append(measurement)
    # cProfile is for attribution only. The paired wall-time runs below have
    # no profiler and use a fresh process (including OCR initialization) each.
    for map_id in ['foodweek-2025','world-dental-2025']:
        run(map_id,'before-profile',source,True)
        run(map_id,'after-profile',ROOT/'src',True)
        run(map_id,'before-wall',source,False)
        run(map_id,'after-wall',ROOT/'src',False)
    result=dict(date='2026-12-14',baseline_commit=BASELINE,
        protocol='Sequential fresh processes; no simultaneous tests or full-map evaluation. Profiled times are diagnostic; wall pairs are unprofiled. This diagnostic run has no 90-second limit. Every complete JSON must match the preserved baseline.',
        timing_exclusions=[dict(map_id=r['map_id'],label=r['label'],elapsed_seconds=r['elapsed_seconds'],
                                reason='Long wall-clock gap; preserve output verification but exclude duration from performance comparison.')
                           for r in records if r['elapsed_seconds']>600],
        source_hashes=current,records=records)
    (work/'benchmark.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print('Verified',len(records),'complete JSON results',flush=True)


if __name__=='__main__':main()
