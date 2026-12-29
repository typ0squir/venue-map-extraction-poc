"""Render original-source and rejected-polygon pairs; no semantic decisions."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from venue_map_extraction.render import rings


def render(report, prior_dir, output):
    output.mkdir(parents=True,exist_ok=True)
    font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',16)
    for row in report['results']:
        cases=row.get('diagnostics',{}).get('drawingClutterRejections',[])
        if not cases:continue
        key=row['map_id']
        prior=json.loads((prior_dir/key/'booths.json').read_text(encoding='utf-8'))
        with Image.open(ROOT/row['input']) as image:source=image.convert('RGB')
        for page,start in enumerate(range(0,len(cases),6),1):
            sheet=Image.new('RGB',(1260,980),'white');draw=ImageDraw.Draw(sheet)
            for slot,case in enumerate(cases[start:start+6]):
                i=case['candidateIndex'];x,y,w,h=case['boundsPixels'];pad=max(20,min(100,max(w,h)*.3))
                box=(max(0,int(x-pad)),max(0,int(y-pad)),min(source.width,int(x+w+pad)),min(source.height,int(y+h+pad)))
                plain=source.crop(box);marked=plain.copy();overlay=ImageDraw.Draw(marked)
                booth=prior['booths'][i]
                for ring in rings(booth):
                    points=(np.asarray(ring)+[booth['x'],booth['y']])*prior['hall']['unitSizePixels']+prior['hall']['originPixels']-box[:2]
                    points=[tuple(p) for p in points.tolist()]
                    overlay.line(points+[points[0]],fill='#dd00bb',width=2)
                factor=min(405/plain.width,205/plain.height)
                size=(max(1,round(plain.width*factor)),max(1,round(plain.height*factor)))
                xx=slot%3*420;yy=slot//3*490
                draw.text((xx+6,yy+4),f'{key} / prior {i}',font=font,fill='black')
                draw.text((xx+6,yy+25),case['reason'],font=font,fill='black')
                sheet.paste(plain.resize(size),(xx+(420-size[0])//2,yy+52))
                sheet.paste(marked.resize(size),(xx+(420-size[0])//2,yy+275))
            sheet.save(output/f'{key}-{page}.jpg',quality=95)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,default=ROOT/'data/evaluations/development-drawing-clutter-2026-12-04.json')
    parser.add_argument('--prior-dir',type=Path,default=ROOT/'outputs/development-outline-recovery-2026-12-03')
    parser.add_argument('--output-dir',type=Path,default=ROOT/'outputs/drawing-clutter-final-review-2026-12-04')
    args=parser.parse_args()
    render(json.loads(args.report.read_text(encoding='utf-8')),args.prior_dir,args.output_dir)


if __name__=='__main__':main()
