"""Screen saved development FP/FN geometry; never run extraction or holdout maps.

The categories are spatial diagnostics, not independent semantic labels. Source
overlays for selected maps support a subsequent, explicit visual review.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from review_false_positives import ROOT, digest, load_revision
from rescore_annotation_revision import rescore
from evaluate_development import legacy_annotation
from venue_map_extraction.evaluation import footprint, intersection
from venue_map_extraction.render import rings


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def bounds(p):
    return [p.x, p.y, p.pixels.shape[1], p.pixels.shape[0]]


def panels(source, annotation, polygons, cases, output, key):
    font = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 16)
    for page, start in enumerate(range(0, len(cases), 8), 1):
        sheet = Image.new('RGB', (1400, 1060), 'white')
        draw = ImageDraw.Draw(sheet)
        for slot, case in enumerate(cases[start:start+8]):
            x, y, w, h = case['bounds_pixels']
            box = (max(0,x-18),max(0,y-18),min(source.width,x+w+18),min(source.height,y+h+18))
            crop = source.crop(box)
            cd = ImageDraw.Draw(crop)
            for points in annotation['booths'][case['truth_index']]['polygons']:
                cd.line([(u-box[0],v-box[1]) for u,v in points+[points[0]]],fill='#009900',width=1)
            for candidate in case['overlapping_predictions']:
                for points in polygons[candidate['prediction_index']]:
                    cd.line([(u-box[0],v-box[1]) for u,v in points+[points[0]]],fill='#dd00bb',width=1)
            factor = min(340/crop.width,220/crop.height)
            crop = crop.resize((round(crop.width*factor),round(crop.height*factor)))
            xx, yy = slot%4*350, slot//4*530
            sheet.paste(crop,(xx+(350-crop.width)//2,yy+52))
            # A second, unmarked source crop keeps labels and border pixels visible.
            plain = source.crop(box).resize(crop.size)
            sheet.paste(plain,(xx+(350-plain.width)//2,yy+290))
            draw.text((xx+4,yy+4),f"{case['truth_id']} | IoU {case['max_iou']:.3f}",font=font,fill='black')
            draw.text((xx+4,yy+25),case['spatial_class'],font=font,fill='black')
            case['contact_sheet'] = (output/f'{key}-fn-{page}.jpg').relative_to(ROOT).as_posix()
        sheet.save(output/f'{key}-fn-{page}.jpg',quality=95)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,default=ROOT/'data/evaluations/development-fragment-recovery-2026-12-02.json')
    parser.add_argument('--run-dir',type=Path,default=ROOT/'outputs/development-fragment-recovery-2026-12-02')
    parser.add_argument('--revision-index',type=Path,default=ROOT/'data/annotations/revisions/2026-12-03-pending-review/index.json')
    parser.add_argument('--output',type=Path,default=ROOT/'data/evaluations/development-remaining-errors-2026-12-03.json')
    parser.add_argument('--preview-dir',type=Path,default=ROOT/'outputs/source-review-2026-12-03/errors')
    parser.add_argument('--preview-map',action='append',dest='preview_maps')
    parser.add_argument('--date',default='2026-12-03',help='Analysis date; historical default is preserved')
    args = parser.parse_args()
    args.report=args.report.resolve(); args.run_dir=args.run_dir.resolve()
    args.preview_dir=args.preview_dir.resolve(); args.preview_dir.mkdir(parents=True,exist_ok=True)
    revision=load_revision(args.revision_index); report=read(args.report)
    rescored=rescore(args.report,args.run_dir,revision)
    overrides={r['map_id']:r['after'] for r in rescored['changed_maps']}
    manifest=read(ROOT/'data/external/manifest.json')
    legacy={e['id']:e for e in manifest['legacy_development_maps']}
    result=dict(date=args.date,split='development',holdout_executed=False,extractor_executed=False,
        report=args.report.relative_to(ROOT).as_posix(),report_sha256=digest(args.report),
        revision_index=args.revision_index.resolve().relative_to(ROOT).as_posix(),revision_index_sha256=digest(args.revision_index),
        scope='All 30 development maps, IoU 0.85. Geometry-only screening; source-crop review recorded separately.',
        summary=rescored['after'],maps=[],false_positives=[],false_negatives=[])
    for row in report['results']:
        key=row['map_id']; metrics=overrides.get(key,row['metrics']); score=metrics['thresholds']['0.85']
        annotation_path=ROOT/revision['overrides'].get(key,{}).get('path',f'data/annotations/development/{key}.json')
        annotation=legacy_annotation(legacy[key]) if key in legacy else read(annotation_path)
        shape=annotation['image_size'][::-1]
        truth=[footprint(b['polygons'],shape,xor=False) for b in annotation['booths']]
        polygons=[]; predicted=[]
        if row['execution_status']=='succeeded':
            data=read(args.run_dir/key/'booths.json')
            polygons=[[((np.asarray(p)+[b['x'],b['y']])*data['hall']['unitSizePixels']+data['hall']['originPixels']).tolist() for p in rings(b)] for b in data['booths']]
            predicted=[footprint(p,shape,xor='polygons' in b) for p,b in zip(polygons,data['booths'])]
        common=np.array([[intersection(p,t) for t in truth] for p in predicted],dtype=float).reshape(len(predicted),len(truth))
        pa=np.array([p.area for p in predicted]);ta=np.array([t.area for t in truth])
        ious=common/np.maximum(1,pa[:,None]+ta[None,:]-common)
        coverage=common/np.maximum(1,ta[None,:])
        inside=common/np.maximum(1,pa[:,None])
        matched_p={m['prediction'] for m in score['matches']};matched_t={m['truth_id'] for m in score['matches']}
        fps=[];fns=[]
        for i,p in enumerate(predicted):
            if i in matched_p:continue
            j=int(np.argmax(ious[i]));best=float(ious[i,j])
            if best>=.85:category='one_to_one_conflict'
            elif np.count_nonzero(coverage[i]>=.5)>=2 and common[i].sum()>=p.area*.5:category='merged_booths'
            elif best>=.5:category='boundary_mismatch'
            elif inside[i].max()>=.8 and coverage[i,int(np.argmax(common[i]))]<.5:category='contained_fragment'
            elif best>=.1 or inside[i].max()>=.25:category='partial_booth_overlap'
            else:category='outside_reference'
            fps.append(dict(map_id=key,prediction_index=i,prediction_sha256=row['prediction_sha256'],bounds_pixels=bounds(p),
                spatial_class=category,max_iou=best,best_truth_id=annotation['booths'][j]['id']))
        for j,t in enumerate(truth):
            if annotation['booths'][j]['id'] in matched_t:continue
            best=float(ious[:,j].max()) if predicted else 0.
            union=np.zeros_like(t.pixels);hits=[]
            for i in np.flatnonzero(common[:,j]):
                i=int(i);p=predicted[i];x=max(p.x,t.x);y=max(p.y,t.y)
                rx=min(p.x+p.pixels.shape[1],t.x+t.pixels.shape[1]);by=min(p.y+p.pixels.shape[0],t.y+t.pixels.shape[0])
                union[y-t.y:by-t.y,x-t.x:rx-t.x]|=p.pixels[y-p.y:by-p.y,x-p.x:rx-p.x]
                hits.append(dict(prediction_index=i,iou=float(ious[i,j]),truth_fraction=float(coverage[i,j]),prediction_fraction=float(inside[i,j]),
                    substantial_truth_count=int(np.count_nonzero(coverage[i]>=.5))))
            union_fraction=int(np.count_nonzero(union&t.pixels))/max(1,t.area)
            if row['execution_status']!='succeeded':category='extraction_failed'
            elif not hits:category='no_predicted_overlap'
            elif best>=.85:category='one_to_one_conflict'
            elif any(h['truth_fraction']>=.5 and h['substantial_truth_count']>=2 for h in hits):category='merged_candidate'
            elif sum(h['truth_fraction']>=.1 for h in hits)>=2 and union_fraction>=.5:category='split_candidates'
            elif best>=.5:category='boundary_mismatch'
            else:category='partial_coverage'
            fns.append(dict(map_id=key,truth_id=annotation['booths'][j]['id'],truth_index=j,bounds_pixels=bounds(t),spatial_class=category,
                max_iou=best,union_prediction_coverage=union_fraction,overlapping_predictions=hits))
        assert len(fps)==score['fp'] and len(fns)==score['fn'],key
        if key in (args.preview_maps or ['klibf-2025','kpet-setec-2025']):
            with Image.open(ROOT/row['input']) as im:panels(im.convert('RGB'),annotation,polygons,fns,args.preview_dir,key)
        result['false_positives'].extend(fps);result['false_negatives'].extend(fns)
        result['maps'].append(dict(map_id=key,execution_status=row['execution_status'],stderr=row.get('stderr'),tp=score['tp'],fp=len(fps),fn=len(fns),
            overlap_pixels=metrics['overlap_pixels'],fp_spatial_counts=dict(Counter(c['spatial_class'] for c in fps)),fn_spatial_counts=dict(Counter(c['spatial_class'] for c in fns))))
        print(key,score['tp'],len(fps),len(fns),dict(Counter(c['spatial_class'] for c in fns)),flush=True)
    result['fp_spatial_counts']=dict(Counter(c['spatial_class'] for c in result['false_positives']))
    result['fn_spatial_counts']=dict(Counter(c['spatial_class'] for c in result['false_negatives']))
    assert len(result['false_positives'])==result['summary']['all_development']['thresholds']['0.85']['fp']
    assert len(result['false_negatives'])==result['summary']['all_development']['thresholds']['0.85']['fn']
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('FP',result['fp_spatial_counts'],'FN',result['fn_spatial_counts'])


if __name__=='__main__':main()
