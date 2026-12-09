"""Render all 39 prior extras; produces images, never a review decision."""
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
    parser.add_argument('--output-dir',type=Path,default=ROOT/'outputs/world-dental-residual-work-2026-12-09')
    args=parser.parse_args();args.output_dir.mkdir(parents=True,exist_ok=True)
    read=lambda p:json.loads((ROOT/p).read_text(encoding='utf-8'))
    review=read('data/evaluations/development-world-dental-cleanup-diagnosis-2026-12-08.json')
    data=read('outputs/development-world-dental-cleanup-2026-12-08/world-dental-2025/booths.json')
    source=Image.open(ROOT/'data/external/rendered/world-dental-2025-p01.png').convert('RGB')
    boxes=source_boxes(data);font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',15)
    cases=[c for c in review['source_cases'] if not c['removed']]
    for start in range(0,len(cases),20):
        sheet=Image.new('RGB',(1500,1200),'white');draw=ImageDraw.Draw(sheet)
        for n,c in enumerate(cases[start:start+20]):
            i=c['current_prediction_index'];x,y,w,h=map(round,boxes[i]);pad=50
            crop=source.crop((x-pad,y-pad,x+w+pad,y+h+pad));cd=ImageDraw.Draw(crop)
            cd.rectangle((pad,pad,pad+w,pad+h),outline='magenta',width=2);crop.thumbnail((294,248))
            xx=n%5*300;yy=n//5*300;sheet.paste(crop,(xx,yy+45))
            draw.text((xx+4,yy+3),f'idx {i} (old {c["source"]["prediction_index"]}) {w}x{h}',font=font,fill='black')
        sheet.save(args.output_dir/f'cases-{start//20+1}.jpg',quality=95)
    print('Rendered',len(cases),'prior extras')


if __name__=='__main__':main()
