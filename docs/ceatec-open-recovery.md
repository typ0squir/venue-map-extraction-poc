# CEATEC 문자로 단절된 부스 경계 복구

2026-12-06. 직전 구현 `4547793`의 누락 259개 중 **닫힌 윤곽과 대응하지 않았던 186개를 분석해 77개를 복구**했다. 같은 v3에서 CEATEC의 **TP/FP/FN은 184/25/259→261/25/182**, F1은 **56.44%→71.60%**다. 대상 186개 중 109개와 그 밖의 누락 73개는 남아 있다. 다른 개발용 29개 지도의 모든 채점 지표는 동일하다.

이번 변경은 `auto` 추출의 기존 축척·후보 확정 뒤, 회사명 때문에 끊어진 수직 경계를 복구한다. 정답·채점기·입력·추출 옵션은 바꾸지 않았다. 별도 평가용 30개는 실행하지 않았으며 개발 자료에서 조정한 규칙의 독립 일반화 성능은 아직 확인하지 않았다.

## 186개 원인 분석

이전 진단의 `no_closed_contour` 186개 ID를 고정하고 원본 선, 새 복구 후보, 최종 정답 대응을 추적했다. 이 분류는 **기존 사각 윤곽과 대응하지 않았다**는 뜻이다. 모두 물리적으로 열린 직사각형이라는 뜻은 아니다. 원본에서 region-386·387·388은 왼쪽 변이 기울어진 사다리꼴임을 확인했다.

정답 경계 근처에서 원본 선의 지지율을 진단했을 때 180개는 위·아래 변 모두 90% 이상이었다. 나머지 6개 중 2개는 좌·우 변 모두 90% 이상, 4개는 양 축 모두 이 기준 미달이었다. 이 측정은 원인 분석에만 정답을 사용하며 운영 추출에는 전달하지 않는다. 사다리꼴의 외접 사각형에서 측정한 낮은 지지율을 실제 변의 손상으로 해석하지 않는다.

| 새 후보 단계에서의 분류 | 대상 수 | 복구 | 남음 |
|---|---:|---:|---:|
| 대응하는 복구 사각 후보 없음 | 64 | 0 | 64 |
| 원본 근거·배치 조건 통과 | 79 | 77 | 2 |
| 짧은 선 재시도에서 양끝 선분 부족 | 9 | 0 | 9 |
| 내부 흰 바탕 비율 미달 | 10 | 0 | 10 |
| 모서리 번호 형태 조건 미달 | 20 | 0 | 20 |
| 원본 모서리 연속성 미달 | 2 | 0 | 2 |
| 기존 같은 글자 크기 이웃 부족 | 2 | 0 | 2 |
| **합계** | **186** | **77** | **109** |

분류는 정답 외접 상자와 IoU 0.8을 넘는 가장 가까운 후보의 단계이며, 의미 판정이나 거부 조건 하나만 풀면 복구된다는 보장은 아니다. 원본에서 region-035·434·435는 좁은 면에 업체명이 여러 줄 인쇄돼 흰 바탕 비율이 낮았다. 이 10개를 회색 시설물이라고 분류하지 않는다. region-042는 큰 세로형 부스지만 작은 모서리 번호가 현재 형태 조건을 통과하지 못했다.

후보를 통과한 뒤 남은 2개는 실제 추가 직전의 점유 상태를 다시 실행해 확인했다. region-135의 28×57픽셀 후보는 기존 `booth_190`과 28픽셀, region-214의 28×28픽셀 후보는 `booth_193`과 27픽셀 겹쳤다. 경계 한 줄과의 충돌이며 기존 점유 보호로 추가하지 않았다. 이 기록의 ID는 최종 시설 필터 이전 단계 기준이다.

## 구현과 오검출 방지

1. 기존 부스 6개 이상에서 모서리 번호 형식을 확인하고 문자 높이의 중앙값을 구한다. 이 높이로 단절 복구 길이를 정한다. CEATEC에서는 기준 이웃 127개, 문자 높이 5픽셀이다.
2. 기존 수평선을 그대로 두고 수직선만 같은 직선 위에서 연결한다. 기본 11픽셀 선 추출에 더해 5·7·9픽셀 선분을 재시도하고 11·21·31·41픽셀 길이의 홀수 커널로 단절 후보를 만든다. 이 값은 이미지 크기와 문자 높이에서 계산되며 행사별 상수가 아니다.
3. 복구된 마스크는 후보 제안에만 쓴다. 원래 픽셀에서 위·아래 변 각각 90%, 좌·우 각각 35%, 네 모서리 지지율 80% 이상을 확인한다. 모서리 번호 형식, 흰 내부 60% 이상, 같은 문자 크기의 기존 이웃 3개 이상과 대각선 구획 부재도 요구한다.
4. 긴 원본 선에 근거한 후보를 먼저 처리한다. 짧은 선 재시도는 좌우 변의 위·아래 선분이 문자 높이의 1.5배 이상 남아 있어야 한다. 내부 치수 눈금을 벽으로 이어 큰 부스를 반으로 나누는 현상을 막는다.
5. 이미 닫힌 후보는 기존 경로에 맡긴다. 기존 점유와 겹치는 새 후보는 추가하지 않는다. 새 후보가 다른 새 후보의 배치 근거나 축척이 되지 않으며, 기존 ID·업체명·홀 메타데이터를 보존한다. 기존 도면 잡음·시설 OCR 필터를 끝까지 적용한다.

`openCadFrameAdditions`에 후보의 원본 선 지지율·문자 높이·커널·양끝 선분 길이를 기록하고 후속 필터에서 최종 인덱스를 갱신한다. 행사명·정답 ID·업체 번호 문자열·고정 좌표는 추출 조건에 쓰지 않는다.

수평선도 함께 잇는 중간안은 CEATEC에서 73개를 복구했지만 회사명의 수평 획을 내부 구분선으로 잇는 합성 검사에서 실패했다(기대 1개, 실제 0개). 수직선만 복구하는 최종안은 이 검사를 통과하고 실제 복구도 77개로 늘었다. 중간안의 30개 전체 보고서·소스 스냅샷·검사 실패 해시도 보존했다.

## 같은 v3 개발용 30개 전후

주 기준은 IoU 0.85이며 정답은 5,178개다. 원본 샘플을 제외한 외부 지도는 29개다. 원채점 v1 보고서를 v3 수정 인덱스로 재채점한 수치끼리 비교했다. 별도 v5 정정은 섞지 않았다.

| 범위·지표 | 이전 | 이후 |
|---|---:|---:|
| CEATEC TP / FP / FN | 184 / 25 / 259 | 261 / 25 / 182 |
| CEATEC precision / recall | 88.04% / 41.53% | 91.26% / 58.92% |
| CEATEC F1 | 56.44% | 71.60% |
| 전체 TP / FP / FN | 4,176 / 615 / 1,002 | 4,253 / 615 / 925 |
| 전체 지도별 평균 / 부스 합산 F1 | 64.95% / 83.78% | 65.46% / 84.67% |
| 외부 TP / FP / FN | 4,146 / 615 / 1,002 | 4,223 / 615 / 925 |
| 외부 지도별 평균 / 부스 합산 F1 | 63.74% / 83.68% | 64.27% / 84.58% |
| 전체 IoU 0.5 TP / FP / FN | 4,250 / 541 / 928 | 4,327 / 541 / 851 |
| 전체 IoU 0.5 평균 / 합산 F1 | 67.08% / 85.26% | 67.58% / 86.14% |
| 기존 대응 손실 · 새 FP · 새 겹침 | — | 0 · 0 · 0 |
| 전체 겹침 / 이미지 밖 예측 | 16,994픽셀 / 0 | 16,994픽셀 / 0 |
| 엄격 통과 | 3/30 | 3/30 |
| 실행 성공 / 실패 / 시간 초과 | 29 / 1 / 0 | 29 / 1 / 0 |

기존 부스 JSON **4,791개 전부**가 동일하며 삭제·경계 변경은 없다. CEATEC를 제외한 성공 지도 28개는 전체 JSON도 같다. 기존 cfDNA 실패는 빈 예측으로 FN 12개를 포함했다. K-EDU WAVE 153/153·FP 0, Food Week 649/652·FP 41, K-PET 178/191·FP 12와 CEATEC 라운지 제외 2건을 유지했다.

## 검증과 시각 검수

CEATEC 전체를 기능 꺼짐·켜짐으로 재실행했다. 초기 색 영역만 캐시하고 이후 단계와 OCR은 모두 실행했다. 꺼짐은 기준 저장 JSON과, 켜짐은 최종 저장 JSON과 완전히 일치했다. 처음에는 Python 진단 튜플과 JSON 배열의 자료형 차이로 직접 비교가 실패했다. CLI와 같은 JSON 표현으로 직렬화한 뒤 모든 필드를 비교하도록 검증 스크립트를 수정했다. 예측이나 진단 필드를 비교에서 제외하지 않았다.

Python **203개**, Node **6개** 검사가 통과했다. 새 합성 검사 10개는 1배·1.5배 단절 복구, 닫힌 부스 유지, 변·모서리·번호·이웃·밝은 바탕 부족 시 거부, 내부 치수 눈금 보호, 회사명 수평 획 보호, 짧은 선 재시도, 기존 점유·ID·홀·진단 보존과 반복 적용을 확인한다.

추가된 77개 전부를 원본/이전/이후 패널 10장에서 대조했다. 숫자 코드와 끊어진 외곽선이 있는 부스이며, 번호가 있는 파빌리온은 기존 v3 외곽 단위를 유지했다. 내부 치수 눈금을 실제 구분선으로 세지 않았다. 신규 IoU 최솟값은 region-417의 **0.868892**다. 남은 누락은 **15개 선택 사례**를 원본 대조했으며, 109개 전부의 의미를 독립 검수한 것은 아니다. 자동 렌더링과 실제 검수 판정을 별도 파일로 구분했다.

모든 성공 지도는 고정된 일본어 OCR 모델과 ONNX Runtime 1.32.0의 CPUExecutionProvider를 사용했다. 최종 지도별 최대 실행 시간은 **34.071초**, 제한은 이전과 같은 90초다. 병렬 실행 부하가 달라질 수 있으므로 단일 실행 시간 차이를 속도 개선으로 단정하지 않는다.

## 남은 항목

전체 CEATEC FN 182개는 공간상 예측과 겹치지 않음 168개·부분 겹침 14개다. 이번 대상의 잔여 109개와 별개로 이전 단계의 배치·크기 25개, 번호 형태·대비 22개, 최소 크기·종횡비·면적 16개, 내부 인쇄 밀도 9개, 바탕 1개가 그대로 남았다. 기존 FP 25개도 유지된다.

다음에는 잔여 109개의 **후보 미생성 64개와 번호 형태 20개**를 우선 세분화한다. 비직사각형·실제 짧은 벽·글자 단절을 구분하고 부스 내부를 보존해야 한다. 경계 점유 충돌 2개는 원본 선 중심과 기존 이웃 점유를 함께 확인하는 별도 보정 대상이다. 현재 보호 조건을 일괄 낮추면 내부 눈금·시설·업체 글자가 부스가 될 수 있다.

| 작업 | 완료 |
|---|:---:|
| 고정된 186개 원본 선·후보 단계·최종 대응 추적 | ☑ |
| 수직 경계 복구와 눈금·문자 구분선 회귀 방지 | ☑ |
| 추가 77개 원본 대조·잔여 2개 실제 점유 충돌 확인 | ☑ |
| 같은 v3 개발 30개 전체 재평가·꺼짐/켜짐 JSON 재현 | ☑ |
| 회귀 검사·전후 문서·개선 체크리스트 갱신 | ☑ |
| 대상 잔여 109개·그 밖의 누락 73개·기존 FP 25개 개선 | ☐ |
| 실제 CEATEC 전체 해상도·밝기·압축 변형 검증 | ☐ |
| 독립 정답 검수·고정 프로토콜의 별도 평가용 30개 검증 | ☐ |

## 입력·소스·평가 기록

- 기준 구현: `4547793`, [이전 비교](ceatec-recovery.md). 보고서의 `extractor_commit`은 작업 시작 커밋이다. 실제 실행한 미커밋 소스는 각 보고서의 파일별 `source_hashes`로 고정했다.
- 최종 `open_cad_frames.py` SHA-256: `ab9a4999c7a97eb05de0b290a2cf9b0602121bbbf3ef0241cb882c8bc45eb687`.
- 고정 입력: `data/external/rendered/ceatec-2025-p01.png`, 4000×2828, SHA-256 `e9127ffcd16e37b3023f960f70f5b62f1e11f7b9f97e1a457bc231d7c3cd3431`.
- 원본: [CEATEC 2025 공식 도면](https://www.ceatec.com/2025/download/ja/CEATEC_2025_floormap_venue.pdf)의 고정된 1페이지. 로컬 PDF SHA-256 `f7bde55bdffde1086d04123c6abacc11ab7b14c484c0b173dbdfc458e1fc0902`.
- CEATEC 정답: `data/annotations/development/ceatec-2025.json`, SHA-256 `8e513bd590783e33ed6bedb107565e871439ff6f14741395d98678321d6b3991`. 이 지도의 v1·v3 정답은 동일하다. 전체 v3 인덱스는 `data/annotations/revisions/2026-12-03-pending-review/index.json`, SHA-256 `cb745a9fbc8d813ac2dfae57cda102b2bbc3c00fd516421e839623788a6318c1`이다.
- 옵션: 고정 전체 이미지, 잘라내기·리사이즈 없음, `partition_mode=auto`, 자동 축척, `unit_meters=3`, 지도별 90초, 병렬 작업 2개. IoU 0.5·0.85에서 최대 대응 수를 구하는 일대일 매칭, 실패는 빈 예측 채점이다.
- 환경: Python 3.13.5, NumPy 2.2.6, OpenCV 4.13.0.92, Pillow 12.3.0. 시설 OCR 모델 SHA-256 `e1075a67dba758ecfc7ebc78a10ae61c95ac8fb66a9c86fab5541e33f085cb7a`.
- [원채점 v1 보고서](../data/evaluations/development-ceatec-open-vertical-2026-12-06.json), [동일 v3 전후·재현](../data/evaluations/development-ceatec-open-vertical-comparison-2026-12-06.json), [186개 진단](../data/evaluations/development-ceatec-open-vertical-diagnosis-2026-12-06.json).
- [전체 FP/FN 공간 분석](../data/evaluations/development-ceatec-open-vertical-errors-2026-12-06.json), [259개 전후 추적](../data/evaluations/development-ceatec-open-vertical-trace-2026-12-06.json), [실제 점유 충돌 2개](../data/evaluations/development-ceatec-open-vertical-occupancy-2026-12-06.json), [원본 시각 검수](../data/evaluations/development-ceatec-open-vertical-visual-review-2026-12-06.json), [검증·해시](../data/evaluations/development-ceatec-open-vertical-validation-2026-12-06.json).
- [양 축 복구 중간안 전체 실행](../data/evaluations/development-ceatec-open-biaxial-2026-12-06.json), [중간 소스·실패 검사](../data/evaluations/development-ceatec-open-biaxial-source-2026-12-06.json), [중간안 진단](../data/evaluations/development-ceatec-open-diagnosis-2026-12-06.json). 최종 결과와 섞지 않는다. 원본·렌더·미리보기·모델·임시 출력은 커밋하지 않는다.

## 재현 명령

아래는 실제 실행 명령이다. 다시 실행할 때는 기존 기록을 보존하도록 새 출력 경로를 지정한다. 기준 출력 `outputs/development-ceatec-recovery-2026-12-06`과 같은 해시의 입력·모델이 필요하다. `ceatec_open_diagnosis.py`는 최종 소스 상태에서 새 단계만 끄고 기준 JSON을 검증한다.

```powershell
outputs/final-runtime/Scripts/python.exe scripts/experiments/ceatec_open_diagnosis.py
outputs/final-runtime/Scripts/python.exe scripts/evaluate_development.py --output-dir outputs/development-ceatec-open-vertical-2026-12-06 --workers 2 --timeout 90 --date 2026-12-06
Copy-Item outputs/development-ceatec-open-vertical-2026-12-06/report.json data/evaluations/development-ceatec-open-vertical-2026-12-06.json
outputs/final-runtime/Scripts/python.exe scripts/experiments/ceatec_open_ablation.py --report data/evaluations/development-ceatec-open-vertical-2026-12-06.json --run-dir outputs/development-ceatec-open-vertical-2026-12-06 --output data/evaluations/development-ceatec-open-vertical-comparison-2026-12-06.json
outputs/final-runtime/Scripts/python.exe scripts/analyze_remaining_errors.py --report data/evaluations/development-ceatec-open-vertical-2026-12-06.json --run-dir outputs/development-ceatec-open-vertical-2026-12-06 --output data/evaluations/development-ceatec-open-vertical-errors-2026-12-06.json --preview-dir outputs/ceatec-open-vertical-errors-2026-12-06 --preview-map ceatec-2025 --date 2026-12-06
outputs/final-runtime/Scripts/python.exe scripts/experiments/ceatec_open_trace.py --comparison data/evaluations/development-ceatec-open-vertical-comparison-2026-12-06.json --errors data/evaluations/development-ceatec-open-vertical-errors-2026-12-06.json --output data/evaluations/development-ceatec-open-vertical-trace-2026-12-06.json
outputs/final-runtime/Scripts/python.exe scripts/experiments/ceatec_open_occupancy.py
outputs/final-runtime/Scripts/python.exe scripts/render_ceatec_open_review.py
outputs/final-runtime/Scripts/python.exe -X utf8 -m unittest discover -s tests -v
node --test tests/test_editor.cjs
```

검수 패널을 실제 확인한 뒤 시각 검수 JSON을 기록한다. 최종 감사는 `scripts/experiments/validate_ceatec_open.py`에 `--report`, `--run-dir`, `--comparison`, `--trace`, `--visual-review`, `--python-log`, `--node-log`, `--output`을 지정한다. 원본 검수 판정을 렌더 스크립트가 자동 생성하지 않는다.

## 개발용 지도별 전후 상세

아래는 모두 같은 v3, IoU 0.85다. 실패 지도도 포함한다.

| 지도 | 이전 TP/FP/FN | 이후 TP/FP/FN | 이전 F1 | 이후 F1 | 상태 |
|---|---:|---:|---:|---:|---|
| afsa-2025 | 14 / 0 / 30 | 14 / 0 / 30 | 48.28% | 48.28% | 동일 |
| ai-summit-seoul-2025 | 72 / 2 / 0 | 72 / 2 / 0 | 98.63% | 98.63% | 동일 |
| asset-performance-2025 | 14 / 22 / 14 | 14 / 22 / 14 | 43.75% | 43.75% | 동일 |
| bath-book-2025 | 70 / 0 / 20 | 70 / 0 / 20 | 87.50% | 87.50% | 동일 |
| buildex-2024 | 284 / 14 / 3 | 284 / 14 / 3 | 97.09% | 97.09% | 동일 |
| ceatec-2025 | 184 / 25 / 259 | 261 / 25 / 182 | 56.44% | 71.60% | 개선 |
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
