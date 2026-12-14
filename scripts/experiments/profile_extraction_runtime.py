"""Measure a complete extraction; profiling results are not deadline benchmarks."""
import argparse
from contextlib import ExitStack
import cProfile
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import pstats
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--map',required=True,choices=['foodweek-2025','world-dental-2025'])
    parser.add_argument('--label',required=True)
    parser.add_argument('--source-root',type=Path,default=ROOT/'src')
    parser.add_argument('--output-dir',type=Path,default=ROOT/'outputs/runtime-work-2026-12-14')
    parser.add_argument('--no-profile',action='store_true')
    args=parser.parse_args();source_root=args.source_root.resolve()
    source_hashes={p.name:digest(p) for p in sorted((source_root/'venue_map_extraction').glob('*.py'))}
    sys.path.insert(0,str(source_root))
    os.environ['VENUE_OCR_MODEL']=str(ROOT/'data/models/japan_PP-OCRv4_rec_mobile.onnx')
    import cv2
    from venue_map_extraction import extractor
    report=json.loads((ROOT/'data/evaluations/development-pifa-cleanup-2026-12-11.json').read_text(encoding='utf-8'))
    row=next(r for r in report['results'] if r['map_id']==args.map);image_path=ROOT/row['input'];assert digest(image_path)==row['input_sha256']
    target=args.output_dir.resolve()/args.label/args.map;target.mkdir(parents=True,exist_ok=True)
    assert not (target/'measurement.json').exists(),'Keep prior measurements'
    stages=[]
    def timed(name,fn):
        @wraps(fn)
        def run(*a,**kw):
            start=time.perf_counter()
            try:return fn(*a,**kw)
            finally:stages.append(dict(stage=name,seconds=time.perf_counter()-start))
        return run
    names=[n for n in vars(extractor) if n.startswith(('append_','reconcile_','filter_'))]+['find_outlined_booths','_extract_colored_map']
    profiler=cProfile.Profile();started=time.perf_counter()
    with ExitStack() as stack:
        if not args.no_profile:
            for name in names:stack.enter_context(patch.object(extractor,name,timed(name,getattr(extractor,name))))
            profiler.enable()
        result=extractor.extract_map(image_path)
        if not args.no_profile:profiler.disable()
    elapsed=time.perf_counter()-started
    assert source_hashes=={p.name:digest(p) for p in sorted((source_root/'venue_map_extraction').glob('*.py'))},'Source changed during measurement'
    prediction=target/'booths.json';prediction.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    prior=json.loads((ROOT/'outputs/development-pifa-cleanup-extended-2026-12-11'/args.map/'booths.json').read_text(encoding='utf-8'))
    assert result==prior,'Runtime optimization must preserve the complete JSON'
    functions=[]
    if not args.no_profile:
        profiler.dump_stats(str(target/'cpu.prof'));stats=pstats.Stats(profiler)
        for (path,line,name),(primitive,calls,own,total,callers) in sorted(stats.stats.items(),key=lambda q:q[1][3],reverse=True)[:60]:
            try:path=Path(path).resolve().relative_to(ROOT).as_posix()
            except ValueError:path=Path(path).name
            functions.append(dict(file=path,line=line,function=name,calls=calls,own_seconds=own,cumulative_seconds=total))
    measurement=dict(date='2026-12-14',map_id=args.map,label=args.label,profile_enabled=not args.no_profile,
        protocol='One complete original image, automatic scale/partition, pinned OCR model. Single process; profiled runs include instrumentation overhead. No ground truth used by extraction.',
        input=row['input'],input_sha256=digest(image_path),prediction=prediction.relative_to(ROOT).as_posix(),prediction_sha256=digest(prediction),
        source_hashes=source_hashes,
        opencv_threads=cv2.getNumThreads(),elapsed_seconds=elapsed,complete_json_identical=True,stages=stages,functions=functions)
    (target/'measurement.json').write_text(json.dumps(measurement,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(args.label,args.map,round(elapsed,3),'seconds; complete JSON identical',flush=True)
    for stage in sorted(stages,key=lambda s:s['seconds'],reverse=True)[:8]:print(stage,flush=True)


if __name__=='__main__':main()
