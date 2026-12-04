"""Build a local, toggleable reference/prediction viewer from a saved dev run."""
import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from venue_map_extraction.render import rings
from evaluate_development import legacy_annotation


def polygon_svg(polygons,css,label):
    nodes=[]
    for p in polygons:
        points=' '.join(f'{x:.3f},{y:.3f}' for x,y in p)
        nodes.append(f'<polygon class="{css}" points="{points}"><title>{html.escape(str(label))}</title></polygon>')
    return ''.join(nodes)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir',type=Path,default=ROOT/'outputs/development-baseline')
    args=parser.parse_args();directory=args.run_dir.resolve()
    report=json.loads((directory/'report.json').read_text(encoding='utf-8'))
    if report['split']!='development':raise ValueError('Only development reports are accepted')
    manifest=json.loads((ROOT/'data/external/manifest.json').read_text(encoding='utf-8'))
    legacy=manifest['legacy_development_maps'][0]
    rows=[];sections=[]
    for result in report['results']:
        ident=result['map_id'];metrics=result['metrics']
        if metrics:
            annotation_path=ROOT/legacy['annotation_path'] if ident=='original-sample' else ROOT/f'data/annotations/development/{ident}.json'
            if hashlib.sha256(annotation_path.read_bytes()).hexdigest()!=result['annotation_sha256']:
                raise ValueError(f'Annotation changed since evaluation: {ident}')
            a=legacy_annotation(legacy) if ident=='original-sample' else json.loads(annotation_path.read_text(encoding='utf-8'))
            if hashlib.sha256((ROOT/a['image']).read_bytes()).hexdigest()!=result['input_sha256']:
                raise ValueError(f'Input changed since evaluation: {ident}')
            w,h=a['image_size'];url=Path(os.path.relpath(ROOT/a['image'],directory)).as_posix()
            svg=f'<svg viewBox="0 0 {w} {h}"><image href="{html.escape(url,quote=True)}" width="{w}" height="{h}"/>'
            for b in a['booths']:svg+=polygon_svg(b['polygons'],'truth',b['id'])
            if result['execution_status']=='succeeded':
                prediction_path=directory/ident/'booths.json'
                if hashlib.sha256(prediction_path.read_bytes()).hexdigest()!=result['prediction_sha256']:
                    raise ValueError(f'Prediction changed since evaluation: {ident}')
                prediction=json.loads(prediction_path.read_text(encoding='utf-8'))
                for b in prediction['booths']:
                    polygons=[((np.asarray(r)+[b['x'],b['y']])*prediction['hall']['unitSizePixels']+prediction['hall']['originPixels']).tolist() for r in rings(b)]
                    svg+=polygon_svg(polygons,'prediction',b['id'])
            svg+='</svg>'
            sections.append(f'<details id="{ident}"><summary>{ident} · 정답 {metrics["expected"]} / 추출 {metrics["predicted"]}</summary>{svg}</details>')
            t=metrics['thresholds']['0.85'];extra=f'<td>{metrics["expected"]}</td><td>{t["tp"]}</td><td>{t["precision"]:.1%}</td><td>{t["recall"]:.1%}</td>'
            label=f'<a href="#{ident}">{ident}</a>'
        else:
            extra='<td colspan="4">정답 검수 전 — 정확도 미산정</td>';label=ident
        rows.append(f'<tr><td>{label}</td><td>{result["execution_status"]}</td><td>{result["predicted_count"]}</td>{extra}</tr>')
    scored=[r for r in report['results'] if r['metrics'] is not None]
    external=[r for r in scored if r['map_id']!='original-sample']
    intro=f'개발용 {len(report["results"])}개 중 {len(scored)}개를 정량 평가했습니다. 외부 지도 {len(external)}개에 정답 부스 {sum(r["metrics"]["expected"] for r in external):,}개가 있습니다. 최종 평가용 지도는 실행하지 않았습니다.'
    page='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>개발용 기준 평가</title>
<style>body{font:16px system-ui;max-width:1400px;margin:24px auto;padding:0 16px;color:#17212d}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ccd2dc;text-align:left;padding:8px}details{margin:18px 0;border:1px solid #ccd2dc;padding:12px}summary{cursor:pointer;font-weight:600}svg{width:100%;max-height:none}.truth{stroke:#009950;fill:none;stroke-width:2;vector-effect:non-scaling-stroke}.prediction{stroke:#f04;fill:none;stroke-width:2;vector-effect:non-scaling-stroke}.no-truth .truth,.no-prediction .prediction{display:none}.controls{position:sticky;top:0;padding:14px;background:#f2f5fa;border-bottom:1px solid #ccd2dc;z-index:1}label{margin-right:20px}small{display:block;color:#485464}a{color:#1455a0}</style>
<h1>개발용 기준 평가</h1><p>'''+intro+'''</p>
<div class="controls"><label><input type="checkbox" checked onchange="document.body.classList.toggle('no-truth',!this.checked)">초록: 1차 검수 정답</label><label><input type="checkbox" checked onchange="document.body.classList.toggle('no-prediction',!this.checked)">빨강: 예측 도형/칸</label><small>표의 정확도는 IoU 0.85 기준입니다. 지도 제목을 펼쳐 비교하세요. 같은 예측 부스의 내부 칸도 빨간선으로 보일 수 있습니다.</small></div>
<table><thead><tr><th>지도</th><th>실행 상태</th><th>추출 수</th><th>정답 수</th><th>일치 수</th><th>정밀도</th><th>재현율</th></tr></thead><tbody>'''+''.join(rows)+'</tbody></table>'+''.join(sections)+'</html>'
    (directory/'index.html').write_text(page,encoding='utf-8')
    print(directory/'index.html')


if __name__=='__main__':main()
