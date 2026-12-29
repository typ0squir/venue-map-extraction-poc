"""Compare the timed-out map serially with the pinned and current extractors."""
import json
import argparse
from pathlib import Path
import sys
import time
import cv2
import numpy as np
sys.path.insert(0,str(Path(__file__).parent))
from pifa_cleanup_experiment import ROOT,EV,WORK,read,save,reference,hashes,baseline_module,full_before,extractor


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--threads',type=int,choices=[1]);args=parser.parse_args()
    if args.threads:cv2.setNumThreads(args.threads)
    frozen=hashes();old=baseline_module();prior=read(EV/'development-pifa-recovery-2026-12-10.json')
    row=next(r for r in prior['results'] if r['map_id']=='foodweek-2025')
    source=ROOT/row['input'];image=cv2.imdecode(np.fromfile(source,np.uint8),1)
    before,_,old_seconds=full_before(image,old)
    reference_path=ROOT/'outputs/development-pifa-recovery-2026-12-10/foodweek-2025/booths.json'
    assert before==read(reference_path)
    started=time.perf_counter();after=json.loads(json.dumps(extractor.extract_map(image)));new_seconds=round(time.perf_counter()-started,3)
    assert before==after and frozen==hashes()
    target=EV/('pifa-cleanup-runtime-thread1-2026-12-11.json' if args.threads else 'pifa-cleanup-runtime-2026-12-11.json')
    assert not target.exists(),'Preserve prior timing records'
    save(target,dict(date='2026-12-11',baseline_commit='b8b4ae9',map_id='foodweek-2025',opencv_threads=cv2.getNumThreads(),
        source=reference(source),reference_prediction=reference(reference_path),source_hashes=frozen,
        protocol='Separate serial full extractions, pinned prior implementation followed by current implementation, with no other task evaluation running. Runtime observation only; not a general benchmark.',
        prior_elapsed_seconds=old_seconds,current_elapsed_seconds=new_seconds,complete_json_identical=True,
        within_90_seconds=dict(prior=old_seconds<90,current=new_seconds<90)))
    print('Food Week serial full extraction:',old_seconds,'->',new_seconds,'seconds; identical JSON; OpenCV threads',cv2.getNumThreads())


if __name__=='__main__':main()
