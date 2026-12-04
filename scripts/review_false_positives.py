"""Screen saved development false positives; no extraction or holdout execution."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from venue_map_extraction.evaluation import evaluate,footprint,intersection,validate_annotation
from venue_map_extraction.render import rings
from evaluate_development import legacy_annotation


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_revision(path):
    revision=json.loads(path.read_text(encoding='utf-8'))
    if revision['split']!='development':
        raise ValueError('Only development annotation revisions are supported')
    if revision['base_manifest_sha256']!=digest(ROOT/'data/external/manifest.json'):
        raise ValueError('Manifest differs from the revision base')
    for item in revision['overrides'].values():
        if digest(ROOT/item['path'])!=item['sha256']:
            raise ValueError('Annotation revision hash mismatch')
    return revision


def contact_sheets(image_path,cases,output,key):
    source=Image.open(image_path).convert('RGB')
    font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',15)
    paths=[]
    for page,start in enumerate(range(0,len(cases),24),1):
        selected=cases[start:start+24]
        sheet=Image.new('RGB',(1200,230*4+40),'white')
        draw=ImageDraw.Draw(sheet)
        draw.text((8,8),f'{key} | page {page} | magenta = prediction bounds',fill='black',font=font)
        for slot,case in enumerate(selected):
            x,y,w,h=case['bounds_pixels'];pad=max(12,round(min(w,h)*.2))
            left=max(0,x-pad);top=max(0,y-pad);right=min(source.width,x+w+pad);bottom=min(source.height,y+h+pad)
            crop=source.crop((left,top,right,bottom))
            ImageDraw.Draw(crop).rectangle((x-left,y-top,x+w-left-1,y+h-top-1),outline='#d000b0',width=max(1,round(min(w,h)*.015)))
            crop.thumbnail((190,170))
            col=slot%6;row=slot//6;xx=col*200;yy=40+row*230
            sheet.paste(crop,(xx+(200-crop.width)//2,yy+43))
            draw.text((xx+5,yy+2),f"{case['prediction_index']}  {case['spatial_class'][:22]}",fill='black',font=font)
            draw.text((xx+5,yy+21),f"IoU {case['max_iou']:.2f} / in {case['fraction_in_truth']:.2f}",fill='black',font=font)
            case['contact_sheet']=f'contact/{key}-{page:02}.jpg'
        path=output/'contact'/f'{key}-{page:02}.jpg';path.parent.mkdir(parents=True,exist_ok=True)
        sheet.save(path,quality=92);paths.append(path.name)
    return paths


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,default=ROOT/'data/evaluations/development-local-frames-2026-12-01.json')
    parser.add_argument('--run-dir',type=Path,default=ROOT/'outputs/development-local-frames-2026-12-01')
    parser.add_argument('--revision-index',type=Path,default=ROOT/'data/annotations/revisions/2026-12-01-source-review/index.json')
    parser.add_argument('--output-dir',type=Path,default=ROOT/'outputs/false-positive-review')
    args=parser.parse_args();output=args.output_dir.resolve();output.mkdir(parents=True,exist_ok=True)
    report=json.loads(args.report.read_text(encoding='utf-8'));revision=load_revision(args.revision_index)
    manifest=json.loads((ROOT/'data/external/manifest.json').read_text(encoding='utf-8'))
    entries={r['id']:r for r in manifest['maps']+manifest['legacy_development_maps'] if r['split']=='development'}
    if report['split']!='development' or any(r['map_id'] not in entries for r in report['results']):
        raise ValueError('Only frozen development maps are accepted')
    result=dict(date='2026-12-01',split='development',holdout_executed=False,
                report_path=args.report.resolve().relative_to(ROOT).as_posix(),report_sha256=digest(args.report),
                revision_index=args.revision_index.resolve().relative_to(ROOT).as_posix(),revision_sha256=digest(args.revision_index),
                threshold=.85,classification_note='Spatial classes are deterministic screening, not independent semantic review. Contact sheets show bounds; use source polygons for exact geometry.',
                maps=[],cases=[],resolved_reference_cases=[])
    for row in report['results']:
        key=row['map_id'];entry=entries[key]
        annotation_path=(ROOT/entry['annotation_path'] if key=='original-sample' else ROOT/f'data/annotations/development/{key}.json')
        if digest(annotation_path)!=row['annotation_sha256']:
            raise ValueError(f'Frozen annotation changed: {key}')
        override=revision['overrides'].get(key)
        if override:
            if override['parent_sha256']!=row['annotation_sha256']:
                raise ValueError('Revision parent mismatch')
            annotation_path=ROOT/override['path']
        annotation=legacy_annotation(entry) if key=='original-sample' else json.loads(annotation_path.read_text(encoding='utf-8'))
        if digest(ROOT/row['input'])!=row['input_sha256']:
            raise ValueError(f'Input changed: {key}')
        if row['execution_status']!='succeeded':
            result['maps'].append(dict(map_id=key,fp=0,fn=row['metrics']['thresholds']['0.85']['fn'],execution_status=row['execution_status']))
            continue
        path=args.run_dir/key/'booths.json'
        if digest(path)!=row['prediction_sha256']:
            raise ValueError(f'Prediction changed: {key}')
        data=json.loads(path.read_text(encoding='utf-8'))
        metrics=evaluate(data,annotation) if override else row['metrics']
        shape=annotation['image_size'][::-1]
        truth=[footprint(b['polygons'],shape,xor=False) for b in annotation['booths']]
        excluded=[footprint(b['polygons'],shape,xor=False) for b in annotation.get('excluded_regions',[])]
        matches={m['prediction'] for m in metrics['thresholds']['0.85']['matches']}
        old_matches={m['prediction'] for m in row['metrics']['thresholds']['0.85']['matches']}
        for index in sorted(matches-old_matches):
            result['resolved_reference_cases'].append(dict(map_id=key,prediction_index=index,prediction_id=data['booths'][index]['id'],reason='Matched after source-grounded annotation revision; prediction unchanged.'))
        cases=[]
        for index,b in enumerate(data['booths']):
            if index in matches:continue
            polygons=[((np.asarray(r)+[b['x'],b['y']])*data['hall']['unitSizePixels']+data['hall']['originPixels']).tolist() for r in rings(b)]
            prediction=footprint(polygons,shape,xor='polygons' in b)
            common=np.array([intersection(prediction,t) for t in truth]);areas=np.array([t.area for t in truth])
            ious=common/np.maximum(1,prediction.area+areas-common);cover=common/np.maximum(1,areas)
            best=int(np.argmax(ious));inside=float(common.max()/max(1,prediction.area))
            if ious[best]>=.85:category='duplicate'
            elif ious[best]>=.5:category='boundary_mismatch'
            elif np.count_nonzero(cover>=.5)>=2 and common.sum()>=prediction.area*.5:category='merged_booths'
            elif inside>=.8 and cover[int(np.argmax(common))]<.5:category='contained_fragment'
            elif ious[best]>=.1 or inside>=.25:category='partial_booth_overlap'
            else:category='outside_reference'
            excluded_hits=[dict(id=annotation['excluded_regions'][j]['id'],label=annotation['excluded_regions'][j].get('label',''),fraction=intersection(prediction,t)/max(1,prediction.area)) for j,t in enumerate(excluded)]
            excluded_hits=[h for h in excluded_hits if h['fraction']>=.8]
            case=dict(map_id=key,prediction_index=index,prediction_id=b['id'],prediction_sha256=row['prediction_sha256'],
                      input_sha256=row['input_sha256'],annotation_sha256=digest(annotation_path),
                      bounds_pixels=[prediction.x,prediction.y,prediction.pixels.shape[1],prediction.pixels.shape[0]],
                      area_pixels=prediction.area,spatial_class=category,max_iou=float(ious[best]),best_truth_id=annotation['booths'][best]['id'],
                      fraction_in_truth=inside,truth_coverage=float(cover[best]),
                      substantial_truth_hits=[dict(id=annotation['booths'][j]['id'],iou=float(ious[j]),coverage=float(cover[j]),prediction_fraction=float(common[j]/max(1,prediction.area))) for j in np.flatnonzero(common>=max(1,prediction.area*.05))],
                      excluded_region_hits=excluded_hits,semantic_review=dict(status='not_visually_reviewed',category=None,note=None))
            cases.append(case)
        contact_sheets(ROOT/row['input'],cases,output,key)
        result['maps'].append(dict(map_id=key,fp=len(cases),fn=metrics['thresholds']['0.85']['fn'],execution_status=row['execution_status'],spatial_counts=dict(Counter(c['spatial_class'] for c in cases))))
        result['cases'].extend(cases)
        (output/'spatial-screening.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(key,len(cases),dict(Counter(c['spatial_class'] for c in cases)),flush=True)
    result['spatial_counts']=dict(Counter(c['spatial_class'] for c in result['cases']))
    (output/'spatial-screening.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('TOTAL',len(result['cases']),result['spatial_counts'],flush=True)


if __name__=='__main__':
    main()
