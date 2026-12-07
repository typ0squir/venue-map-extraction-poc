# CEATEC 후보 미생성·번호 형태 조건 개선

2026-12-07. 기준 구현 `0d271d9`의 **후보 미생성 64개와 번호 형태 조건 20개를 전수 분석해 각각 4개·13개를 복구**했다. 같은 개선으로 다른 누락 23개도 복구했다. 같은 v3에서 CEATEC **TP/FP/FN은 261/25/182→301/26/142**, F1은 **71.60%→78.18%**다. 새 FP 1건은 정답에 없는 번호 있는 파빌리온이며, 이번 평가에서는 FP로 유지했다. 다른 개발용 29개 지도의 모든 채점 지표는 동일하다.

정답·채점기·입력·추출 옵션은 바꾸지 않았다. 개발용 30개를 전부 다시 추출했으며, 기존 cfDNA 실패도 빈 예측으로 채점해 FN 12개를 포함했다. 별도 평가용 30개는 실행하지 않았다. 개발 자료에서 조정한 규칙이므로 독립 검수와 일반화 검증은 남아 있다.

## 요청한 84개 분석과 결과

이전 추적 기록의 `no_matching_proposal` 64개·`corner_caption` 20개 ID를 고정했다. 84개 원본 패널을 모두 확인하고, 기존 크기·면적 제한 이전의 윤곽과 새 후보 단계를 기록했다. 기존 후보 생성의 기하 조건을 재현한 후보 집합이 이전 구현의 관측 집합과 같은지도 검사했다.

| 이전 분류 | 세부 원인·관찰 | 이전 누락 | 복구 | 남음 |
|---|---|---:|---:|---:|
| 후보 미생성 | 짧은 변이 12픽셀 미만인 좁은 참조 영역 | 38 | 0 | 38 |
| 후보 미생성 | 왼쪽 변이 기울어진 사다리꼴 | 3 | 0 | 3 |
| 후보 미생성 | 대응하는 빈 윤곽은 있으나 내부 글자 획으로 윤곽 면적 비율 미달 | 10 | 2 | 8 |
| 후보 미생성 | 기존 복구 길이·선 추출 조합에서도 대응하는 빈 윤곽 없음 | 13 | 2 | 11 |
| 번호 형태 조건 | 얇은 첫 숫자·연결된 작은 인쇄·벽/회사명과 붙은 번호 | 20 | 13 | 7 |
| **요청 대상 합계** | | **84** | **17** | **67** |
| 그 밖의 기존 누락 | 같은 원본 근거 재검사가 적용된 영역 | 98 | 23 | 75 |
| **CEATEC 전체** | | **182** | **40** | **142** |

번호 판정은 문자를 읽는 OCR이 아니라 인쇄 형태 검사다. 기존 조건은 단순한 세로 획인 첫 숫자 `1`을 제외해 번호 열의 시작을 실제보다 오른쪽으로 보기도 했다. 안티앨리어싱으로 작은 글자들이 붙으면 번호 열 전체가 형태 조건을 통과하지 못했다. 새 검사는 완전한 연결 요소의 번호 열 전체를 보며 단순 획은 위치 근거로만 쓰고, 번호로 인정할 복잡한 인쇄 형태는 별도로 요구한다.

폭 약 9.5픽셀인 작은 구획 38개는 글자가 변을 가로질러 내부 번호만 분리하기 어렵다. 일부 인접 구획에는 `3H505` 반복 표기도 있어 작은 폭 허용과 정답 단위 검수를 함께 해야 한다. region-386·387·388은 실제 사다리꼴이므로 축 정렬 사각형으로 채우지 않았다.

요청 대상의 남은 67개를 가장 가까운 새 후보로 분류하면 후보 없음 50·모서리 근거 2·짧은 끝 선분 1·번호 형태 7·흰 내부 비율 6·후보 통과 뒤 미추가 1개다. 이는 정답 외접 상자와 IoU 0.8 초과로 대응하는 **가장 가까운 후보의 단계**다. 여러 대안 중 다른 후보가 복구될 수 있으므로 최종 검출 수와 혼동하지 않는다. 예를 들어 region-263·315는 가장 가까운 후보의 흰 바탕 조건은 미달했지만 다른 후보로 복구됐다.

이전 번호 조건 20개 중 남은 ID는 region-196·202·230·240·265·332·408이다. region-202는 이제 번호 조건을 통과하지만 28×57픽셀 후보가 새 이웃 `booth_305`와 56픽셀 겹쳐 추가되지 않는다. 이 ID는 최종 시설 필터 이전 단계 기준이다. 실제 단계 전후를 관측한 전체 재실행이 최종 JSON과 같음을 확인했다. 나머지 제한과 점유 보호를 일괄 완화하지 않았다.

## 구현

1. 기존 CAD 복구 뒤에 `cad_caption_frames.py`의 재시도를 추가했다. 원래 확인된 모서리 번호 이웃이 6개 이상일 때만 동작한다. CEATEC 기준 이웃은 127개, 문자 높이 중앙값은 5픽셀이다. 새 후보는 이웃 근거나 축척으로 쓰지 않는다.
2. 원본 번호 열과 선을 분리한 번호 열을 검사한다. 대비 재검사는 **원래 완전한 연결 요소 내부에만** 적용해 잘린 글자나 벽에 붙은 획을 새 번호로 만들지 않는다. 단순한 첫 숫자는 열 위치를 찾는 데 포함하고, 단순 막대만 있는 열은 계속 거부한다.
3. 수직 단절의 제안 길이를 문자 높이의 12배까지 확장하고, 내부 글자로 빈 윤곽 면적이 줄어드는 후보도 제안한다. 또한 원본의 수평선·짧은 수직선 교차점을 짝지어 빈 윤곽이 없는 사각 후보를 만든다. 온전한 내부 구획선은 보존한다.
4. 제안 마스크와 별개로 원본에서 위·아래 변 지지율 90%, 좌·우 35%, 모서리 80%, 흰 내부 60%, 같은 문자 크기의 기존 이웃 3개 이상과 대각선 구획 부재를 확인한다. 최소 변 12픽셀·최대 종횡비 16 조건은 유지한다.
5. 짧은 선 제안은 긴 양끝 선분을 요구한다. 작은 면에서는 반대편 벽이 연속적이고 다른 쪽도 60% 이상 지지되며 양끝 3픽셀 이상이 있을 때만 재시도한다. 마주 보는 내부 치수 눈금만으로 부스를 나누지 않는다.
6. 작은 부스의 경계는 원본 선 중심에 맞춘 후보를 먼저 시도하고, 점유 상태에 따라 원본 사각 후보를 재시도한다. 기존 점유·ID·홀 메타데이터는 유지한다. 기존 도면 잡음·시설 OCR 필터도 끝까지 적용한다.

추가 후보의 선 지지율·번호 형태 근거·문자 높이·끝 선분 길이·출력 경계를 `captionFrameAdditions.sourceEvidence`에 남긴다. 후속 필터는 최종 인덱스를 별도로 기록한다. 행사명·정답 ID·부스 번호 문자열·고정 좌표는 운영 조건에 넣지 않았다.

## 새 FP와 시각 검수

신규 예측 41개를 원본/이전/이후 패널로 전수 확인했다. 40개는 번호가 있는 기존 v3 부스와 IoU 0.85 이상으로 대응한다. 가장 낮은 region-456의 IoU는 **0.854881**로 기준에 가까워 해상도 변화 검증이 필요하다. 작은 부스 region-233의 최종 IoU는 **1.0**이다.

새 FP는 최종 예측 인덱스 **318**, 원본 코드 **4H001**, 표기 **海洋デジタル社会パビリオン**(해양 디지털 사회 파빌리온)이다. 번호가 있는 독립 직사각 영역이지만 v3 정답과의 최대 IoU는 0이다. 번호 파빌리온도 포함한다는 기존 주석 기준에 비춰 정답 누락 또는 집합 단위 재검수가 필요하다. **정답을 수정하거나 FP를 제외하지 않았다.** 후속 출처·단위 검수와 명시적 revision에서 다룬다. 기존 라운지 2곳의 시설 OCR 제외는 유지된다.

이번 검수는 구현한 에이전트의 원본 대조이며 독립 검수가 아니다. 좁은 구획의 번호별 단위, 파빌리온 의미, 실제 CEATEC 전체의 해상도·밝기·JPEG 변화는 후속 검증 대상이다.

## 같은 v3 전체 평가

| 범위·IoU | 이전 TP/FP/FN | 이후 TP/FP/FN | 지도 평균 F1 전→후 | 부스 합산 F1 전→후 |
|---|---:|---:|---:|---:|
| 개발 전체 30개·0.85 | 4,253 / 615 / 925 | 4,293 / 616 / 885 | 65.46%→65.68% | 84.67%→85.12% |
| 외부 개발 29개·0.85 | 4,223 / 615 / 925 | 4,263 / 616 / 885 | 64.27%→64.49% | 84.58%→85.03% |
| 개발 전체 30개·0.5 | 4,327 / 541 / 851 | 4,367 / 542 / 811 | 67.58%→67.80% | 86.14%→86.59% |
| 외부 개발 29개·0.5 | 4,297 / 541 / 851 | 4,337 / 542 / 811 | 66.46%→66.69% | 86.06%→86.51% |

- 1개 지도 개선·29개 모든 채점 지표 동일. 성공 29·기존 실패 1·시간 초과 0. 최장 실행은 World Dental **84.176초**, CEATEC **57.160초**다. 병렬 실행과 다른 검사가 겹쳤으므로 속도 개선 지표로 해석하지 않는다.
- 기존 예측 **4,868개**의 부스 JSON·점유 픽셀과 홀 메타데이터 보존. 나머지 성공 지도 **28개 전체 JSON**도 동일하다. 기존 대응 IoU 변화·기존 대응 손실은 0이다.
- 새 예측 41개 = 새 대응 40개 + 새 FP 1개. IoU 0.5·0.85 모두 같은 결과다. 새 겹침 0, 전체 겹침 **16,994픽셀**, 이미지 밖 예측 0, 엄격 통과 **3/30개**다.
- 기능 비활성 재실행은 기준 전체 JSON, 활성 재실행은 최종 전체 JSON과 일치했다. 초기 색 영역만 캐시하고 나머지 추출·필터 단계를 실행했다.
- **Python 213개·Node 6개 통과**. 새 10개 검사는 첫 숫자, 연결 인쇄, 잘린 요소, 긴 단절의 1배·1.5배, 내부 구획·치수 눈금, 번호/이웃/밝기/모서리 근거, 기존 점유·메타데이터·재적용, 관측 부작용을 확인한다. 합성 배율 검사는 실제 CEATEC 전체 변형 검증을 대신하지 않는다.

## 완료와 남은 작업

| 항목 | 완료 |
|---|:---:|
| 고정된 64+20개 원인 분해·원본 전수 대조 | ☑ |
| 번호 열·후보 제안·작은 경계 개선 | ☑ |
| 신규 41개 검수·새 FP 1건 유지·누락 182개 전후 추적 | ☑ |
| 같은 v3 개발 30개 전체 평가·꺼짐/켜짐 재현·회귀 검사 | ☑ |
| 요청 대상 잔여 67개(후보 60·번호 조건 출발 7개) 개선 | ☐ |
| 기타 누락 75개·CEATEC FP 26개 개선 | ☐ |
| 4H001 파빌리온 및 좁은 구획의 출처·정답 단위 재검수 | ☐ |
| 실제 CEATEC 전체 변형·독립 검수·별도 평가용 30개 검증 | ☐ |

우선 남은 폭 12픽셀 미만 38개의 경계·번호 단위를 확인하고, 번호/벽 결합과 region-202 점유 충돌을 보완한다. 파빌리온은 추출 개선과 정답 수정 효과를 분리해 검수한다.

## 입력·소스·기록

- 기준 구현: `0d271d9`, [이전 비교](ceatec-open-recovery.md). `extractor_commit`은 작업 시작 커밋이며 실제 실행한 변경 소스는 보고서의 파일별 `source_hashes`로 고정했다.
- 최종 `cad_caption_frames.py` SHA-256: `91b57078c83fe4df500c8d2845fe55a00e6e889438da55362f9edb1e49dbb3b0`.
- 고정 입력: `data/external/rendered/ceatec-2025-p01.png`, 4000×2828, SHA-256 `e9127ffcd16e37b3023f960f70f5b62f1e11f7b9f97e1a457bc231d7c3cd3431`.
- 원본: [CEATEC 2025 공식 도면](https://www.ceatec.com/2025/download/ja/CEATEC_2025_floormap_venue.pdf)의 고정된 1페이지. 로컬 PDF SHA-256 `f7bde55bdffde1086d04123c6abacc11ab7b14c484c0b173dbdfc458e1fc0902`.
- CEATEC 정답: `data/annotations/development/ceatec-2025.json`, SHA-256 `8e513bd590783e33ed6bedb107565e871439ff6f14741395d98678321d6b3991`. 이 지도의 v1·v3는 동일하다. 전체 v3 인덱스: `data/annotations/revisions/2026-12-03-pending-review/index.json`, SHA-256 `cb745a9fbc8d813ac2dfae57cda102b2bbc3c00fd516421e839623788a6318c1`.
- 옵션: 고정 전체 이미지, 잘라내기·리사이즈 없음, `partition_mode=auto`, 자동 축척, `unit_meters=3`, 지도별 90초, 병렬 작업 2개. IoU 0.5·0.85 최대 대응 수 일대일 매칭, 실패는 빈 예측 채점.
- 환경: Python 3.13.5, NumPy 2.2.6, OpenCV 런타임 4.13.0. 시설 OCR은 ONNX Runtime 1.32.0 CPU, 모델 SHA-256 `e1075a67dba758ecfc7ebc78a10ae61c95ac8fb66a9c86fab5541e33f085cb7a`.
- [원채점 v1 보고서](../data/evaluations/development-ceatec-caption-2026-12-07.json), [동일 v3 전후·재현](../data/evaluations/development-ceatec-caption-comparison-2026-12-07.json), [84개 진단](../data/evaluations/development-ceatec-caption-diagnosis-2026-12-07.json).
- [전체 오류 공간 분석](../data/evaluations/development-ceatec-caption-errors-2026-12-07.json), [182개 전후 추적](../data/evaluations/development-ceatec-caption-trace-2026-12-07.json), [후보 통과 뒤 점유 충돌](../data/evaluations/development-ceatec-caption-occupancy-2026-12-07.json).
- [41개 신규·84개 대상 시각 검수](../data/evaluations/development-ceatec-caption-visual-review-2026-12-07.json), [최종 검증·해시](../data/evaluations/development-ceatec-caption-validation-2026-12-07.json). 외부 원본·렌더·미리보기·모델·임시 출력은 커밋하지 않는다.

## 재현

아래는 실제 실행 경로다. 재실행에는 같은 해시의 입력·모델과 이전 `outputs/development-ceatec-open-vertical-2026-12-06` 출력이 필요하다. 저장된 기록을 보존하도록 새 실행은 출력 경로를 변경한다. 실행 도중 날짜가 바뀌어 초기 분석·검사 로그는 `outputs/ceatec-candidate-work-2026-12-06`, 최종 전체 평가 기록은 `2026-12-07`에 보관했다.

```powershell
outputs/final-runtime/Scripts/python.exe -X utf8 scripts/experiments/ceatec_caption_diagnosis.py
outputs/final-runtime/Scripts/python.exe -X utf8 scripts/evaluate_development.py --output-dir outputs/development-ceatec-caption-2026-12-07 --workers 2 --timeout 90 --date 2026-12-07
Copy-Item outputs/development-ceatec-caption-2026-12-07/report.json data/evaluations/development-ceatec-caption-2026-12-07.json
outputs/final-runtime/Scripts/python.exe -X utf8 scripts/experiments/ceatec_caption_ablation.py --report data/evaluations/development-ceatec-caption-2026-12-07.json --run-dir outputs/development-ceatec-caption-2026-12-07 --output data/evaluations/development-ceatec-caption-comparison-2026-12-07.json
outputs/final-runtime/Scripts/python.exe -X utf8 scripts/analyze_remaining_errors.py --report data/evaluations/development-ceatec-caption-2026-12-07.json --run-dir outputs/development-ceatec-caption-2026-12-07 --output data/evaluations/development-ceatec-caption-errors-2026-12-07.json --preview-dir outputs/ceatec-caption-errors-2026-12-07 --preview-map ceatec-2025 --date 2026-12-07
outputs/final-runtime/Scripts/python.exe -X utf8 scripts/experiments/ceatec_caption_trace.py --comparison data/evaluations/development-ceatec-caption-comparison-2026-12-07.json --errors data/evaluations/development-ceatec-caption-errors-2026-12-07.json --output data/evaluations/development-ceatec-caption-trace-2026-12-07.json
outputs/final-runtime/Scripts/python.exe -X utf8 scripts/experiments/ceatec_caption_occupancy.py
outputs/final-runtime/Scripts/python.exe -X utf8 scripts/render_ceatec_caption_review.py
outputs/final-runtime/Scripts/python.exe -X utf8 -m unittest discover -s tests -v
node --test tests/test_editor.cjs
```

시각 검수 JSON은 패널을 실제 확인한 뒤 기록한다. 렌더러는 의미 판정을 생성하지 않는다. 최종 감사는 `scripts/experiments/validate_ceatec_caption.py`에 `--report`, `--run-dir`, `--comparison`, `--trace`, `--visual-review`, `--python-log`, `--node-log`, `--output`을 지정한다.

## 개발용 지도별 전후 상세

아래는 같은 v3, IoU 0.85이며 실패 지도도 포함한다.

| 지도 | 이전 TP/FP/FN | 이후 TP/FP/FN | 이전 F1 | 이후 F1 | 상태 |
|---|---:|---:|---:|---:|---|
| afsa-2025 | 14 / 0 / 30 | 14 / 0 / 30 | 48.28% | 48.28% | 동일 |
| ai-summit-seoul-2025 | 72 / 2 / 0 | 72 / 2 / 0 | 98.63% | 98.63% | 동일 |
| asset-performance-2025 | 14 / 22 / 14 | 14 / 22 / 14 | 43.75% | 43.75% | 동일 |
| bath-book-2025 | 70 / 0 / 20 | 70 / 0 / 20 | 87.50% | 87.50% | 동일 |
| buildex-2024 | 284 / 14 / 3 | 284 / 14 / 3 | 97.09% | 97.09% | 동일 |
| ceatec-2025 | 261 / 25 / 182 | 301 / 26 / 142 | 71.60% | 78.18% | 개선 |
| ces-unveiled-2025 | 56 / 15 / 0 | 56 / 15 / 0 | 88.19% | 88.19% | 동일 |
| cfdna-2025 | 0 / 0 / 12 | 0 / 0 / 12 | 0.00% | 0.00% | 기존 실패, 빈 예측 채점 |
| crca-2024 | 0 / 26 / 124 | 0 / 26 / 124 | 0.00% | 0.00% | 동일 |
| ebme-2025 | 151 / 27 / 5 | 151 / 27 / 5 | 90.42% | 90.42% | 동일 |
| education-korea-2025 | 229 / 20 / 9 | 229 / 20 / 9 | 94.05% | 94.05% | 동일 |
| efttex-2025 | 99 / 14 / 22 | 99 / 14 / 22 | 84.62% | 84.62% | 동일 |
| fhca-2025 | 276 / 1 / 8 | 276 / 1 / 8 | 98.40% | 98.40% | 동일 |
| foodweek-2025 | 649 / 41 / 3 | 649 / 41 / 3 | 96.72% | 96.72% | 동일 |
| interbattery-europe-2025 | 104 / 12 / 43 | 104 / 12 / 43 | 79.09% | 79.09% | 동일 |
| k-edu-wave-2025 | 153 / 0 / 0 | 153 / 0 / 0 | 100.00% | 100.00% | 동일 |
| klibf-2025 | 18 / 24 / 8 | 18 / 24 / 8 | 52.94% | 52.94% | 동일 |
| korea-expo-2025 | 145 / 19 / 0 | 145 / 19 / 0 | 93.85% | 93.85% | 동일 |
| kpet-setec-2025 | 178 / 12 / 13 | 178 / 12 / 13 | 93.44% | 93.44% | 동일 |
| leadingage-2025 | 0 / 5 / 54 | 0 / 5 / 54 | 0.00% | 0.00% | 동일 |
| megazoo-2025 | 579 / 43 / 18 | 579 / 43 / 18 | 95.00% | 95.00% | 동일 |
| mwe-2025 | 112 / 0 / 46 | 112 / 0 / 46 | 82.96% | 82.96% | 동일 |
| nanotexnology-2025 | 7 / 21 / 15 | 7 / 21 / 15 | 28.00% | 28.00% | 동일 |
| original-sample | 30 / 0 / 0 | 30 / 0 / 0 | 100.00% | 100.00% | 동일 |
| ors-2025 | 20 / 1 / 12 | 20 / 1 / 12 | 75.47% | 75.47% | 동일 |
| pifa-2025 | 0 / 17 / 176 | 0 / 17 / 176 | 0.00% | 0.00% | 동일 |
| soracom-2025 | 1 / 16 / 34 | 1 / 16 / 34 | 3.85% | 3.85% | 동일 |
| spe-well-2025 | 0 / 2 / 17 | 0 / 2 / 17 | 0.00% | 0.00% | 동일 |
| tceq-etfc-2025 | 512 / 0 / 0 | 512 / 0 / 0 | 100.00% | 100.00% | 동일 |
| world-dental-2025 | 219 / 236 / 57 | 219 / 236 / 57 | 59.92% | 59.92% | 동일 |
