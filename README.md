# 전시회장 지도 추출 PoC

색으로 구분된 격자형 전시 지도를 부스 데이터로 추출하고 웹에서 편집한다. 격자 간격을 이미지에서 추정하고, 칸 목록 또는 다각형으로 L자형과 빈 공간을 보존한다.

## 실행

Python 3.13과 Node.js 20.19.6에서 검증했다. 프로젝트 루트에서 실행한다.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python scripts/export_data.py --output-dir web/data
.venv\Scripts\python scripts/rebuild.py --data web/data/booths.json
.venv\Scripts\python -m http.server 8000 --bind 127.0.0.1 --directory web
```

웹 화면: [http://127.0.0.1:8000](http://127.0.0.1:8000). HTML 파일을 직접 열지 말고 HTTP 서버를 사용한다.

- 기본 입력: `data/samples/map.png`. 다른 입력은 `--input <이미지>`로 지정한다.
- 기본 출력: `outputs/booths.json`. `--output-dir web/data`를 지정하면 웹이 읽는 JSON을 갱신한다. 화면을 새로고침하면 반영된다.
- 복원 이미지: `outputs/rebuilt_map.png`. JSON과 웹이 같은 모양 데이터를 사용한다.
- 격자를 자동 추정할 수 없는 입력은 `--unit-pixels 45`처럼 실제 확인한 간격을 지정한다.
- `--partition-mode auto`가 기본이다. 반복 정사각형 셀이 주된 지도는 내부 칸을 합치고, 크기가 섞인 지도는 각 색 영역의 경계를 보존한다. 흰 선의 의미를 알고 있다면 `boundaries`로 개별 부스를 유지하거나 `grid`로 내부 칸을 합칠 수 있다. 두 추출 CLI에서 같은 옵션을 사용한다.
- `auto`는 흰색·옅은 부스도 강한 닫힌 외곽선·내부 문자·반복 배치가 있으면 추가한다. 색 후보에서 축척을 추정하지 못할 때는 반복 외곽선으로 추정을 재시도한다. 명시적 `grid`·`boundaries`에는 이 추가 경로를 적용하지 않는다.
- 실제 길이는 이미지에서 자동 판독하지 않는다. `--unit-meters 2`로 한 칸의 변 길이를 지정한다. 생략하면 3m를 가정하므로 실제 현장 치수를 확인해야 한다.
- 기본 파일 경로는 실행 디렉터리와 무관하다. 명시한 상대 경로는 현재 디렉터리를 기준으로 해석한다.

## 지원 범위와 검증

현재 지원 범위는 색으로 채워진 부스, 중립색 배경, 반복되는 사각 격자가 있는 정면 지도다. 6종 합성 배치와 원본 지도 1장의 수동 주석으로 검증했다. 일반 도면 전체에 대한 정확도를 보장하는 지표는 아니다.

외부 행사 지도 59개를 수집해 선정 지도는 **개발용 30개·별도 평가용 30개, 총 60개**다. 최초 주석은 외부 29개·5,147개 부스이며 기존 원본 30개를 포함한 5,177개 전체를 평가했다. [출처 재검수 v3](docs/pending-source-review.md)에서 누락 부스 1개를 추가해 현재 참조는 **개발 30개·5,178개 부스**다. 개발용 미주석 지도는 0개이며 Food Week의 무번호 빈칸 1건은 판정 보류, 별도 평가용 30개는 미실행이다. [개발용 기준 평가](docs/development-baseline.md)에서 외부 지도 성능 저하를 확인할 수 있다. [수집 근거](docs/dataset-collection.md), [전체 지도·출처 목록](docs/dataset-catalog.md), [주석 기준](docs/annotation-protocol.md)을 참고한다. 예비 후보 3개는 선정 수량에 포함하지 않는다.

글자로 인한 분리, 회색 벽 오검출, 대각선 병합, 비직사각형의 직사각형 변환 문제를 개선했다. 원본과 축소·확대·밝기·JPEG 변형에서 30개 부스와 겹침 0을 검증했다. 닫힌 사각형·문자·반복 배치가 있는 흑백 부스는 일부 지원하지만 일반 CAD 도면, 열린/옅은 경계, 원근 왜곡, 임의 기울기 보정, OCR은 아직 지원하지 않는다. 동일한 색으로 붙어 있고 구분선도 없는 두 업체는 색상만으로 구분할 수 없다.

같은 색 부스의 얇은 구분선을 보존하는 [1차 개선](docs/boundary-improvement.md), [글자·로고 보정](docs/candidate-filtering.md), [누락 복구](docs/recall-recovery.md), [색 테두리·내부 칸 구분](docs/local-frame-boundaries.md)에 이어 [AI Summit 정답 재검수](docs/annotation-and-false-positive-review.md)를 진행했다. 원래 주석·보고서를 보존하면서 출처 오류를 수정한 v2로 비교한다.

[목록·제목 오검출 억제](docs/document-clutter-filtering.md), [어두운 외곽선 보정](docs/boundary-refinement.md), [번호·JPEG 결손 복원](docs/pale-fill-recovery.md)에 이어 [분할 부스 복원](docs/fragment-recovery.md)으로 같은 v2에서 IoU 0.85 대응이 **11개 증가**했다. KLIBF는 **16→18개**, K-PET은 **165→167개** 대응이며 FP는 **696→669개**, FN은 **2,575→2,564개**다. IoU 0.5·0.85 기존 대응 손실과 새 겹침 픽셀은 0이다. 외부 지도별 평균 F1은 **42.07%**, 부스 합산 F1은 **61.51%**다(IoU 0.85). Python 69개·Node 6개 검사를 통과했다. 형상이 바뀐 잔여 FP 6개를 재검수했으며 기존 판정 당시 보류 6건은 미해결이다. 개발 자료에서 조정한 휴리스틱이므로 독립 검수와 별도 평가용 검증은 남아 있다.

2026-12-03 [보류 6건 출처 재검수](docs/pending-source-review.md)에서 5건을 판정했다. Korea Expo 서비스 공간 3건은 제외를 유지하고, K-PET B-08 경계를 수정하고, MEGAZOO 3117을 정답에 추가했다. 같은 예측의 v3 결과는 **FP 668·FN 2,564, 외부 평균 F1 42.08%·합산 61.52%**다. 수치 차이는 정답 수정 효과이며 추출 개선이 아니다. 저장된 9단계를 같은 v3로 재채점했다. [남은 오류 분석](docs/remaining-error-analysis.md)에서 KLIBF·K-PET 잔여 32개를 확인했다. 보류 1건과 독립 검수는 남아 있다.

앞선 [실제 부스 후보 보호](docs/text-candidate-protection.md)는 원본 채움색·주변 여백을 확인해 문자로 제거되던 후보를 살린다. **v3 개발 30개 재평가에서 K-PET 대응 167→176개, FN 24→15개, F1 90.27%→92.39%**다. B-13·D-08의 불완전한 영역이 남아 FP는 12→14개이며 나머지 29개 지표는 동일하다. 전체 TP/FP/FN은 **2,623/670/2,555**, 외부 평균 F1 **42.15%**·합산 **61.66%**다. 기존 대응 손실·새 겹침 0, Python 79개·Node 6개 통과를 확인했다. 다음 작업은 잔여 내부 조각·경계와 대규모 누락·추출 실패 진단이다. 평가용 30개는 미실행이다.

앞선 [B-13·D-08 결손 복원](docs/deferred-fill-restoration.md)은 후보 정리 뒤 복원을 재시도한다. **두 부스의 IoU는 각각 0.9535·0.9297**, K-PET 대응은 **178/191개**, FP **12개**, FN **13개**다. 동일 v3 개발 30개 전체 재평가에서 전체 TP/FP/FN은 **2,625/668/2,553**, 외부 평균·합산 F1은 **42.19%·61.70%**다. 나머지 29개 지도 지표, 기존 대응, 겹침은 유지됐고 Python 87개·Node 6개 검사를 통과했다. 정답과 기존 보호 임계값은 변경하지 않았으며 독립 검수·평가용 검증은 남아 있다.

앞선 [흰색·옅은 부스 외곽선 복구](docs/outlined-booth-recovery.md)는 TCEQ·Food Week·CEATEC의 초기 후보 누락을 추적하고 닫힌 외곽선과 반복 배치를 활용한다. 같은 v3 개발 30개 전체 재평가에서 대응은 **TCEQ 0→512, Food Week 191→356, CEATEC 0→63개**다. 전체 TP/FP/FN **3,662/693/1,516**, 전체 평균·합산 F1 **58.78%·76.83%**, 외부 평균·합산 **57.36%·76.68%**다. 9개 개선·21개 동일, 추출 성공 29·오류 1(cfDNA), 기존 대응 손실·새 겹침 0을 확인했다. 늘어난 FP 25건은 Food Week 경계 7건과 K-EDU WAVE 비부스 18건이다. Python 98개·Node 6개 통과, K-PET의 이전 개선 유지, 정답·채점기 불변이며 별도 평가용 검증은 남아 있다. 문서에 30개 지도별 전후 표와 검수·재현 기록을 보관했다.

앞선 [K-EDU WAVE 비부스 억제](docs/drawing-clutter-filtering.md)는 제목·치수 문자·페이지 장식·시설 안내 상자를 최종 후보에서 구분한다. **K-EDU WAVE FP 18→0, TP 92/153 유지, F1 69.96%→75.10%**다. 같은 v3 개발 30개 재평가에서 전체 TP/FP/FN **3,662/621/1,516**, 전체 평균·합산 F1 **59.28%·77.41%**, 외부 평균·합산 **57.87%·77.27%**를 확인했다. 총 비부스 72건을 검수·제거했고 7개 지도 FP 감소·23개 지표 동일, 기존 IoU 0.5·0.85 대응 손실과 새 겹침은 0이다. 겹침은 23,143→16,994픽셀, 실행 성공 29·오류 1(cfDNA)이다. Python 107개·Node 6개 통과, 누락 1,516개·Food Week 보류 1건·독립 검수·별도 평가용 검증은 남아 있다.

앞선 [K-EDU WAVE 누락 복구](docs/outline-label-recovery.md)는 흐릿한 내부 번호 60개와 이웃 부족으로 탈락한 D07을 복구해 **153/153개 대응·FP 0·FN 0, F1 100%**를 달성했다. 같은 v3 개발 30개 재평가에서 전체 TP/FP/FN **3,746/623/1,432**, 전체 평균·합산 F1 **60.21%·78.47%**, 외부 평균·합산 **58.84%·78.34%**다. Food Week·CEATEC에서도 대응이 21·2개 늘었고, Food Week 경계 오류 FP 2개가 추가됐다. 새 후보 86개 전수 검수, 기존 4,283개 점유 픽셀·양쪽 IoU 대응 보존, 새 겹침 0을 확인했다. 3개 지도 개선·27개 지표 동일, 성공 29·오류 1(cfDNA), Python 115·Node 6개 통과다. K-EDU 자동 축척·원점·순번은 변하므로 ID·홀 정보 보존과는 구분한다. Food Week FN 275·CEATEC FN 378, 보류 1건·독립 검수·별도 평가용 검증은 남아 있다.

앞선 [Food Week 누락·경계 개선](docs/foodweek-recovery.md)은 인쇄 색에 맞춘 대비 재검사, 크기가 섞인 반복 배치 근거, 한 픽셀 테두리의 내부 영역을 적용했다. **Food Week TP/FP/FN 377/49/275→493/40/159**, A6505·C5206 IoU **0.8432→0.9149**다. 같은 v3 개발 30개 전체에서 TP/FP/FN **3,882/614/1,296**, 전체 평균·합산 F1 **60.90%·80.26%**, 외부 평균·합산 **59.56%·80.13%**다. CEATEC·MWE 대응도 13·7개 증가했고 기존 양쪽 IoU 대응 손실·새 FP·새 겹침은 0이다. 추가 대응 136개를 원본 대조했으며 Python 124·Node 6개를 통과했다. 기존 598개 도형은 얇은 테두리 내부로 바뀌었고 일부 기존 대응의 IoU 하락도 기록했다. 남은 Food Week FN 159·CEATEC FN 365, 보류 1건·독립 검수·별도 평가용 검증은 후속 과제다.

최신 [Food Week 밝은 바탕·혼합 크기 복구](docs/foodweek-background-recovery.md)는 남은 159개 중 **91개를 추가 대응**했다. Food Week **TP/FP/FN 493/40/159→584/40/68**, F1 **83.21%→91.54%**다. 같은 v3 개발 30개 전체는 **4,029/617/1,149**, 전체 평균·합산 F1 **63.68%·82.02%**, 외부 평균·합산 **62.43%·81.91%**다. 기존 예측 4,496개의 점유 영역·양쪽 IoU 대응과 겹침을 보존했으며, 새 FP 3개는 CEATEC 실제 부스의 경계 기준 미달이다. 새 후보 150개와 Food Week 잔여 68개를 원본 대조했고 Python **137개**·Node **6개** 검사를 통과했다. 거부 실험과 최종 전체 재평가를 구분해 기록했다. 별도 평가용 30개·독립 검수·Food Week 보류 1건은 미완료다.

웹은 JSON 읽기, 모양 보존, 드래그·크기 변경, 정보 편집, 원본 복원, 로컬 저장, JSON 다운로드를 지원한다. 업로드와 Python 자동 실행을 연결하는 서버는 아직 없다. 편집 중 부스끼리의 충돌 방지도 후속 작업이다. 새 추출 결과는 별도의 로컬 저장 키를 사용하므로 이전 지도의 편집 내용을 덮어쓰지 않는다.

```powershell
python -m unittest discover -s tests -v
node --test tests/test_editor.cjs
```

평가 범위와 기준은 [평가 문서](docs/evaluation.md), 진행 상황은 [개선 체크리스트](docs/improvement-checklist.md), Git 작업 방법은 [커밋·브랜치 전략](docs/git-workflow.md)을 참고한다.

2026-12-04 누적 작업을 [작업별 커밋](docs/commit-consolidation-2026-12-04.md)으로 정리했다. 앞으로는 [프로젝트 작업 규칙](AGENTS.md)에 따라 검증한 작업 단위마다 커밋한다.

## 구조

- `src/venue_map_extraction/`: 공통 추출·모양 렌더링 로직
- `scripts/`: 추출·복원 CLI, `scripts/experiments/`: 초기 분석 스크립트
- `web/`: 편집 화면, `web/data/booths.json`: 웹에서 사용하는 추출 결과
- `data/samples/`: 원본 지도, `data/baselines/initial/`: 초기 결과 보존
- `data/external/`: 외부 지도 출처·구분·해시와 로컬 원본. 원본 파일은 Git 추적 제외, `scripts/collect_maps.py`로 재수집·검사
- `tests/fixtures/`: 합성 지도 정의와 원본의 수동 주석
- `data/annotations/development/`: 외부 개발용 29개의 1차 검수 정답 주석, `data/evaluations/`: 주석 검증 및 해시·옵션을 포함한 기준 평가 기록
- `data/annotations/revisions/`: 원래 주석을 보존하는 명시적 수정본과 해시 인덱스
- `scripts/evaluate_development.py`: 개발용만 실행·채점, `scripts/render_development_review.py`: 로컬 비교 화면 생성
- `scripts/rescore_annotation_revision.py`: 저장된 결과의 동일 수정 주석 재채점, `scripts/review_false_positives.py`·`scripts/finalize_false_positive_review.py`: 오검출 선별·수동 분류 검증·로컬 검토 화면
- `outputs/`: Git에서 제외하는 새 실행 결과

초기 `analyze_grid.py`를 실행하려면 `requirements-experiments.txt`의 추가 의존성도 설치한다. 기존 비교 결과는 정답 데이터가 아니다.

## 최초 PoC의 기술·개념 기록

아래는 초기 구현 당시의 기록이다. 현재 추출 방식과 실행 방법은 위 설명을 따른다.


이 문서는 단순 픽셀 이미지(`map.png`)에서 부스 데이터를 추출하고, 이를 웹에서 편집 가능한 인터랙티브 지도로 변환하는 과정에서 사용된 주요 프로그래밍 및 수학적/시각적 개념들을 정리한 것입니다.

## 1. 이미지 처리 및 컴퓨터 비전 (Python, OpenCV)

사진에서 기계가 의미 있는 데이터(부스 위치, 크기)를 스스로 찾아내기 위해 사용된 기술들입니다.

- **색상 공간 변환 (Color Space Conversion)**:
  - 인간이 보는 RGB(또는 BGR) 포맷 대신, 빛의 밝기나 그림자에 덜 민감한 **HSV(Hue, Saturation, Value; 색상, 채도, 명도)** 공간으로 이미지를 변환했습니다.
  - 이를 통해 특정 색상(채도가 높은 부스 구역)이나 회색 외곽선(채도가 낮고 명도가 중간인 영역), 흰색 배경 등을 정확하게 필터링할 수 있었습니다.
  
- **임계값 처리 및 마스킹 (Thresholding & Masking)**:
  - 특정 조건(예: 채도가 15 이상인 픽셀만 1(흰색), 나머지는 0(검은색)으로 설정)을 부여하여 우리가 원하는 부스 영역만 흑백 지도로 뽑아내는 기법입니다.

- **모폴로지 연산 (Morphological Operations - Closing)**:
  - 이미지 상의 부스들은 얇은 흰색 선(그리드)으로 쪼개져 있었습니다. 이를 하나의 거대한 부스 덩어리로 인식하게 하기 위해, 픽셀을 확장(Dilation)했다가 다시 깎아내는(Erosion) '닫기(Close)' 연산을 수행했습니다.

- **윤곽선 검출 (Contour Detection)**:
  - `cv2.findContours` 알고리즘을 사용하여 마스킹된 덩어리들의 외곽선을 따라가며 X, Y 좌표와 가로(Width), 세로(Height) 픽셀 크기를 수학적인 상자(Bounding Box) 데이터로 추출했습니다.

- **그리드 투영 및 분석 (Grid Projection)**:
  - 추출한 부스 크기들이 불규칙하므로 핵심 '최소 1칸(단위)'의 픽셀 크기를 찾아야 했습니다.
  - 이미지의 픽셀값들을 가로축과 세로축으로 더해 평균을 내는 투영(Projection) 프로파일 방식을 사용하여, 얇은 흰색 선들이 일정한 픽셀(45px) 간격으로 나타난다는 패턴을 수학적으로 찾아내어 1 unit = 45px 임을 알아냈습니다.
  
- **색상 거리 계산 및 클러스터링 (Color Distance & Clustering)**:
  - 추출된 1 unit 단위의 칸들을 순회하며 서로 인접해 있고, **색상 차이(유클리디안 거리)** 가 기준치 이하로 비슷한 칸들은 똑같은 회사의 부스로 간주하여 하나의 큰 블록(Block)으로 병합(Merge)하는 알고리즘을 작성했습니다.

## 2. 인터랙티브 웹 프론트엔드 (HTML/CSS/JavaScript)

추출된 정적 데이터(`JSON`)를 마우스로 조작 가능하고 정보 저장이 가능한 생동감 있는 지도 인터페이스로 구현한 기술들입니다.

- **절대 위치 및 그리드 매핑 (Absolute Positioning)**:
  - 파이썬이 뽑아준 X=3, Y=4 와 같은 단위 좌표에 `CSS 단위 픽셀(45px)`을 곱해 `left: 135px`, `top: 180px` 처럼 CSS 절대 좌표로 환산하여 화면에 부스를 렌더링했습니다.

- **마우스 이벤트와 드래그 앤 드롭 (Mouse Events & Drag-and-Drop)**:
  - 자바스크립트의 `mousedown`, `mousemove`, `mouseup` 이벤트를 조합하여 마우스를 누른 채 움직일 때 부스의 `left`, `top` 값이 실시간으로 변경되게 하였습니다. (드래그 알고리즘)

- **그리드 스냅 (Grid Snapping)**:
  - 부스를 마음대로 움직여도 마우스를 뗄 때는 항상 45px 격자 안에 딱 맞춰서 들어가도록(Snapping) `Math.round(위치 / 45) * 45` 라는 수학 연산을 적용하여 깔끔한 레이아웃이 유지되게 했습니다. 동일한 원리로 우측 하단 조절바(Resize Handle)를 통한 크기 조절도 구현했습니다.
  
- **로컬 스토리지 (Local Storage API)**:
  - 보통 데이터를 저장하려면 복잡한 백엔드 서버와 데이터베이스가 필요하지만, 이번 프로젝트는 브라우저 내부에 데이터를 영구 저장할 수 있는 `Window.localStorage` API를 활용했습니다.
  - 덕분에 새로고침을 하거나 브라우저를 껐다 켜도 수정한 레이아웃이나 타이핑해둔 회사 정보가 그대로 남아있게 됩니다.

- **자바스크립트 기반 JSON 파일 다운로드 (Data URI & Blob)**:
  - 사용자가 "Download JSON"을 클릭했을 때 브라우저 메모리에 있는 데이터를 마치 실제 파일인 것처럼 변환(`data:text/json;charset=utf-8,...`)하여 다운로드를 강제 실행(가상 앵커 태그 원리)시킴으로써, 서버 통신 없이도 백업 파일을 만들 수 있도록 구현했습니다.
