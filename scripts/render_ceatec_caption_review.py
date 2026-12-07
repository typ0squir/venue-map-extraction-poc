"""Render source / before / after panels for new and newly matched outlines.

Writes review material, not semantic decisions. Read the comparison audit first
so every panel is tied to fixed input, prediction and reference hashes.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts/experiments')]
from review_false_positives import digest,load_revision
from fragment_recovery_ablation import footprints
from venue_map_extraction.evaluation import iou_matrix
from venue_map_extraction.render import rings


def read(path):return json.loads(path.read_text(encoding='utf-8'))


def source_polygons(data):
    return [[((np.asarray(p)+[b['x'],b['y']])*data['hall']['unitSizePixels']+data['hall']['originPixels']).tolist()
             for p in rings(b)] for b in data['booths']]


def render_targets(output_dir):
    """Render the frozen 64+20 baseline omissions, without assigning verdicts."""
    from analyze_remaining_errors import panels
    prior=read(ROOT/'data/evaluations/development-ceatec-open-vertical-trace-2026-12-06.json')
    report=read(ROOT/'data/evaluations/development-ceatec-open-vertical-2026-12-06.json')
    row=next(r for r in report['results'] if r['map_id']=='ceatec-2025')
    prediction=ROOT/'outputs/development-ceatec-open-vertical-2026-12-06/ceatec-2025/booths.json'
    annotation=ROOT/'data/annotations/development/ceatec-2025.json'
    assert digest(prediction)==row['prediction_sha256']
    assert digest(ROOT/row['input'])==row['input_sha256'] and digest(annotation)==row['annotation_sha256']
    cases=[dict(c['remaining_error'],prior_candidate_stage=c['candidate_stage']) for c in prior['cases']
           if not c['recovered'] and c['candidate_stage'] in ['no_matching_proposal','corner_caption']]
    assert len(cases)==84
    output_dir=output_dir.resolve();output_dir.mkdir(parents=True,exist_ok=True)
    with Image.open(ROOT/row['input']) as im:
        panels(im.convert('RGB'),read(annotation),source_polygons(read(prediction)),cases,output_dir,'target84')
    for c in cases:c['contact_sheet_sha256']=digest(ROOT/c['contact_sheet'])
    (output_dir/'targets.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--comparison',type=Path,default=ROOT/'data/evaluations/development-ceatec-caption-comparison-2026-12-07.json')
    parser.add_argument('--run-dir',type=Path,default=ROOT/'outputs/development-ceatec-caption-2026-12-07')
    parser.add_argument('--output-dir',type=Path,default=ROOT/'outputs/ceatec-caption-review-2026-12-07')
    parser.add_argument('--target-output-dir',type=Path,default=ROOT/'outputs/ceatec-caption-targets-2026-12-07')
    args=parser.parse_args();args.output_dir=args.output_dir.resolve();args.output_dir.mkdir(parents=True,exist_ok=True)
    comparison=read(args.comparison);report=read(ROOT/comparison['current_report']);rows={r['map_id']:r for r in report['results']}
    prior=read(ROOT/comparison['prior_report']);prior_rows={r['map_id']:r for r in prior['results']}
    revision=load_revision(ROOT/comparison['annotation_revision_index']);cases=[]
    font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',16)
    for m in comparison['maps']:
        review_indices=sorted(set(m['added_prediction_indices']) | set(m['changed_prediction_indices']) | {x['prediction'] for x in m['after']['thresholds']['0.85']['matches'] if x['truth_id'] in m['gained_truth_ids']['0.85']})
        if not review_indices:continue
        key=m['map_id'];row=rows[key]
        path=args.run_dir/key/'booths.json';data=read(path)
        before_path=ROOT/'outputs/development-ceatec-open-vertical-2026-12-06'/key/'booths.json';before=read(before_path)
        assert digest(path)==row['prediction_sha256'] and digest(before_path)==prior_rows[key]['prediction_sha256']
        assert digest(ROOT/row['input'])==row['input_sha256']
        ap=ROOT/revision['overrides'].get(key,{}).get('path',f'data/annotations/development/{key}.json');annotation=read(ap)
        with Image.open(ROOT/row['input']) as im:source=im.convert('RGB')
        shape=(source.height,source.width);predicted=footprints(data,shape)
        from venue_map_extraction.evaluation import footprint
        truth=[footprint(b['polygons'],shape,xor=False) for b in annotation['booths']]
        ious=iou_matrix(predicted,truth);polys=source_polygons(data);old_polys=source_polygons(before)
        entries=[]
        for i in review_indices:
            p=predicted[i];j=int(np.argmax(ious[i]));b=annotation['booths'][j]
            entries.append(dict(map_id=key,prediction_index=i,truth_id=b['id'] if ious[i,j]>0 else None,
                truth_index=j if ious[i,j]>0 else None,max_iou=float(ious[i,j]),
                review_type='new_prediction' if i in m['added_prediction_indices'] else 'corrected_existing_boundary',
                bounds_pixels=[p.x,p.y,p.pixels.shape[1],p.pixels.shape[0]],input=row['input'],input_sha256=row['input_sha256'],
                prior_prediction_sha256=prior_rows[key]['prediction_sha256'],prediction_sha256=row['prediction_sha256'],
                annotation_sha256=digest(ap)))
        for page,start in enumerate(range(0,len(entries),8),1):
            selected=entries[start:start+8];sheet=Image.new('RGB',(1400,1400),'white');draw=ImageDraw.Draw(sheet)
            for slot,c in enumerate(selected):
                x,y,w,h=c['bounds_pixels'];pad=max(12,min(45,round(max(w,h)*.2)))
                box=(max(0,x-pad),max(0,y-pad),min(source.width,x+w+pad),min(source.height,y+h+pad))
                plain=source.crop(box);old=plain.copy();new=plain.copy()
                def lines(im,polygons,color):
                    d=ImageDraw.Draw(im)
                    for points in polygons:
                        d.line([(u-box[0],v-box[1]) for u,v in points+[points[0]]],fill=color,width=1)
                if c['truth_index'] is not None:
                    for target in [old,new]:lines(target,annotation['booths'][c['truth_index']]['polygons'],'#009900')
                for booth in old_polys:lines(old,booth,'#dd00bb')
                lines(new,polys[c['prediction_index']],'#dd00bb')
                factor=min(340/plain.width,200/plain.height);size=(max(1,round(plain.width*factor)),max(1,round(plain.height*factor)))
                xx=slot%4*350;yy=slot//4*700
                draw.text((xx+3,yy+4),f"{c['truth_id']} | new {c['prediction_index']} | {c['max_iou']:.4f}",font=font,fill='black')
                draw.text((xx+3,yy+24),c['review_type'],font=font,fill='black')
                for n,img in enumerate([plain,old,new]):
                    draw.text((xx+3,yy+47+n*216),['source','before','after'][n],font=font,fill='black')
                    sheet.paste(img.resize(size),(xx+(350-size[0])//2,yy+68+n*216))
            target=args.output_dir/f'{key}-{page}.jpg';sheet.save(target,quality=95)
            for c in selected:c.update(contact_sheet=target.relative_to(ROOT).as_posix(),contact_sheet_sha256=digest(target))
        cases.extend(entries)
    (args.output_dir/'cases.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Rendered new predictions / corrected existing boundaries:',len(cases))
    render_targets(args.target_output_dir)


if __name__=='__main__':main()
