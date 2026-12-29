"""Re-extract the preserved PIFA 80% and World Dental JPEG90 full images."""
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from venue_map_extraction import extract_map


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    pifa=read(ROOT/'data/evaluations/pifa-cleanup-experiment-2026-12-11.json')
    full=pifa['full_pipeline']['area_0.8']
    cases=[('pifa-area08',full['input'],full['after_prediction']),
           ('world-dental-jpeg90',pifa['world_dental_jpeg90']['input'],pifa['world_dental_jpeg90']['prediction'])]
    hashes={p.relative_to(ROOT).as_posix():digest(p) for p in sorted((ROOT/'src/venue_map_extraction').glob('*.py'))}
    rows=[];work=ROOT/'outputs/runtime-transformations-2026-12-14';work.mkdir(parents=True,exist_ok=True)
    for name,input_meta,prior_meta in cases:
        path=ROOT/input_meta['path'];prior=ROOT/prior_meta['path']
        assert digest(path)==input_meta['sha256'];assert digest(prior)==prior_meta['sha256']
        target=work/f'{name}.json';assert not target.exists(),'Keep prior predictions'
        started=time.perf_counter();result=extract_map(path);elapsed=time.perf_counter()-started
        target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
        # The JPEG90 artifact predates the no-op shadow/banner stages, which
        # were already separately verified on it in the PIFA cleanup report.
        assert result==read(prior),name
        rows.append(dict(name=name,input=input_meta,prior_prediction=prior_meta,
            prediction=target.relative_to(ROOT).as_posix(),prediction_sha256=digest(target),
            elapsed_seconds=elapsed,complete_json_identical=True,booths=len(result['booths'])))
        print(name,'complete JSON identical;',len(result['booths']),'booths;',round(elapsed,3),'seconds',flush=True)
    for path,expected in hashes.items():assert digest(ROOT/path)==expected
    report=dict(date='2026-12-14',split='development_transformation',holdout_executed=False,
        protocol='Fresh full extraction from preserved transformed pixels, no cached intermediate proposals. Automatic scale/partition, same OCR. Exact JSON comparison to prior verified artifact; not included in the original 30-map aggregate. Two runs sequential in one process.',
        source_hashes=hashes,results=rows)
    target=ROOT/'data/evaluations/runtime-transformations-2026-12-14.json';assert not target.exists()
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')


if __name__=='__main__':main()
