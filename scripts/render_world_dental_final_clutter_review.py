"""Render all 13 prior extras without making semantic review decisions."""
import argparse
import json
from pathlib import Path
import sys
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src')]
from venue_map_extraction.drawing_clutter import source_boxes


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=ROOT/'outputs/world-dental-final-clutter-work-2026-12-09')
    args=parser.parse_args();args.output_dir.mkdir(parents=True,exist_ok=True)
    read=lambda p:json.loads((ROOT/p).read_text(encoding='utf-8'))
    review=read('data/evaluations/development-world-dental-symbol-diagnosis-2026-12-09.json')
    data=read('outputs/development-world-dental-symbol-2026-12-09/world-dental-2025/booths.json')
    source=Image.open(ROOT/'data/external/rendered/world-dental-2025-p01.png').convert('RGB')
    boxes=source_boxes(data);font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',16)
    cases=[c for c in review['cases'] if not c['removed']]
    sheet=Image.new('RGB',(1500,1200),'white');draw=ImageDraw.Draw(sheet)
    for n,c in enumerate(cases):
        i=c['current_prediction_index'];x,y,w,h=map(round,boxes[i]);pad=70
        crop=source.crop((x-pad,y-pad,x+w+pad,y+h+pad));ImageDraw.Draw(crop).rectangle((pad,pad,pad+w,pad+h),outline='magenta',width=2)
        crop.thumbnail((369,248));xx=n%4*375;yy=n//4*300;sheet.paste(crop,(xx,yy+45))
        draw.text((xx+4,yy+3),f'idx {i} / prev {c["source"]["prediction_index"]} / {w}x{h}',font=font,fill='black')
    sheet.save(args.output_dir/'cases.jpg',quality=95)
    for name,bounds in [('registration',(1580,2160,1990,2235)),('capacity',(3410,1300,3590,1390)),('symbol',(3310,1680,3450,1830)),('door',(610,2260,700,2370))]:
        crop=source.crop(bounds);crop.resize((crop.width*3,crop.height*3),Image.Resampling.NEAREST).save(args.output_dir/f'{name}.png')
    print('Rendered',len(cases),'prior extras and four enlarged source crops')


if __name__=='__main__':main()
