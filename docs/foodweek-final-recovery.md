# Food Week 잔여 알고리즘 오류 2개 개선 — 2026-12-05

Food Week의 A9119 경계와 B4101 둥근 부스를 복구했다. 같은 v3에서 **TP/FP/FN 647/42/5→649/41/3**, F1 **96.50%→96.72%**다. 개발용 30개를 다시 실행했으며 기존 대응 손실·새 FP·새 겹침은 0이다. 나머지 29개 지도 채점 지표는 동일하다.

기준 구현은 `00409a6`, 정답 재검수는 별도 커밋 `7eb373f`다. 이번 추출 보고서의 시작 커밋은 `7eb373f`이며 실제 실행 소스는 보고서의 파일별 SHA-256으로 고정했다. 입력·채점기·주 평가 v3를 변경하지 않았다. 별도 평가용 30개는 실행하지 않았다.

## 알고리즘 오류 2개

| 대상 | 원인 | 수정 | v3 결과 |
|---|---|---|---|
| A9119 · region-288 | 옅은 채움의 24×24 점유 영역이 원본 내부 프레임보다 큼 | 기존의 단일 직사각형을 원본 네 변이 확인된 포함 프레임 안으로만 축소 | IoU 0.840278→1.000000 |
| B4101 · 역사적 정답 ID B4001-House-of-Sauce | 주변 청록 부스와 다른 주황색 둥근 프레임으로 기존 같은 색 배치 조건을 통과하지 못함 | 기존 이웃의 공통 크기와 두 방향 이상의 배치, 닫힌 둥근 프레임, 내부 제목·독립된 하단 문자 구조로 복구 | 미검출→IoU 0.911899 |

옅은 바탕 보정은 기존 부스만 대상으로 한다. 면 내부가 밝고 옅은 색이며, 원본의 네 변에 바탕과 색상이 다른 더 진한 잉크가 연속으로 있고, 기존 경계 안에서 작은 폭으로 줄어드는 경우에 적용한다. 다중 다각형·빈 공간·비직사각형은 보존한다. 행사명·번호·좌표·정답을 운영 조건으로 사용하지 않는다.

둥근 프레임은 주변의 **기존** 부스 3개 이상에서 크기·가까운 배치 근거를 요구한다. 문자 구조가 없는 빈 상자, 하단 표기가 없는 제목 상자, 한쪽 줄만 있거나 먼 이웃, 다른 부스와 겹치는 후보는 제외한다. 실제 둥근 윤곽을 다각형으로 저장한다. 새 후보끼리 서로 복구 근거가 되지 않는다. 번호 OCR을 구현한 것은 아니며 B4101 명칭은 원본 검수 결과다.

## 정답 단위 3개 재검수

| 기존 정답 | 확인 결과 | 주 평가 v3 | 별도 참고 v5 |
|---|---|---|---|
| region-287 | A9118·A9117은 원본 구분선과 서로 다른 번호·업체가 있는 두 부스 | 합친 기존 단위로 FN 유지 | 원본 선분으로 두 단위 분리 |
| region-382 | 고해상도 원문은 Ticket box; 이전 Ticket bar 판독 정정 | 기존 FN 유지 | 공용 티켓 시설 제외 |
| region-481 | C5110·C5112 사이 무번호 공간의 실제 용도 불명 | 기존 FN 유지 | 정답 유지, 불확실성 기록 |

근거·PDF 선분·업체 목록·수정 주석은 [정답 단위 검수](foodweek-unit-review.md)에 별도로 보관했다. v5는 v4의 S0901·S0902도 계승한다. **재검수 3건은 수행했으나 그중 1건의 용도는 확정하지 못했다.** 구현 담당자의 검수이며 독립 검수 완료가 아니다. 아래 v5 수치를 v3 알고리즘 개선 수치와 섞지 않는다.

| 소스 · 정답 | Food Week TP / FP / FN | 전체 30개 TP / FP / FN |
|---|---:|---:|
| 이전 · 참고 v5 | 651 / 38 / 3 | 4,144 / 615 / 1,036 |
| 이후 · 참고 v5 | 653 / 37 / 1 | 4,146 / 614 / 1,034 |

## 같은 v3 개발 지도 30개

| 범위·IoU | 이전 TP / FP / FN | 이후 TP / FP / FN | 지도 평균 F1 | 부스 합산 F1 |
|---|---:|---:|---:|---:|
| 전체 30개 · 0.85 | 4,140 / 619 / 1,038 | 4,142 / 618 / 1,036 | 64.67%→64.68% | 83.32%→83.36% |
| 전체 30개 · 0.5 | 4,218 / 541 / 960 | 4,219 / 541 / 959 | 66.84%→66.84% | 84.89%→84.91% |
| 외부 29개 · 0.85 | 4,110 / 619 / 1,038 | 4,112 / 618 / 1,036 | 63.46%→63.46% | 83.22%→83.26% |
| 외부 29개 · 0.5 | 4,188 / 541 / 960 | 4,189 / 541 / 959 | 65.69%→65.69% | 84.80%→84.81% |

정답 5,178개, 예측 4,759→4,760개다. 성공 29개·기존 cfDNA 오류 1개·최종 실행 시간 초과 0개다. cfDNA 정답 12개도 FN에 포함했다. 엄격 통과 전체 3/30·외부 2/29, 겹침 16,994픽셀, 이미지 밖 예측 0을 유지했다. 최종 최대 실행 시간은 **47.820초**, 제한은 지도당 90초, 동시 작업자는 2개다.

| 지도 | 이전 TP / FP / FN | 이후 TP / FP / FN | F1 전→후 |
|---|---:|---:|---:|
| afsa-2025 | 14 / 0 / 30 | 14 / 0 / 30 | 48.28%→48.28% |
| ai-summit-seoul-2025 | 72 / 2 / 0 | 72 / 2 / 0 | 98.63%→98.63% |
| asset-performance-2025 | 14 / 22 / 14 | 14 / 22 / 14 | 43.75%→43.75% |
| bath-book-2025 | 70 / 0 / 20 | 70 / 0 / 20 | 87.50%→87.50% |
| buildex-2024 | 284 / 14 / 3 | 284 / 14 / 3 | 97.09%→97.09% |
| ceatec-2025 | 150 / 28 / 293 | 150 / 28 / 293 | 48.31%→48.31% |
| ces-unveiled-2025 | 56 / 15 / 0 | 56 / 15 / 0 | 88.19%→88.19% |
| cfdna-2025 | 0 / 0 / 12 | 0 / 0 / 12 | 0.00%→0.00% |
| crca-2024 | 0 / 26 / 124 | 0 / 26 / 124 | 0.00%→0.00% |
| ebme-2025 | 151 / 27 / 5 | 151 / 27 / 5 | 90.42%→90.42% |
| education-korea-2025 | 229 / 20 / 9 | 229 / 20 / 9 | 94.05%→94.05% |
| efttex-2025 | 99 / 14 / 22 | 99 / 14 / 22 | 84.62%→84.62% |
| fhca-2025 | 276 / 1 / 8 | 276 / 1 / 8 | 98.40%→98.40% |
| foodweek-2025 | 647 / 42 / 5 | 649 / 41 / 3 | 96.50%→96.72% |
| interbattery-europe-2025 | 104 / 12 / 43 | 104 / 12 / 43 | 79.09%→79.09% |
| k-edu-wave-2025 | 153 / 0 / 0 | 153 / 0 / 0 | 100.00%→100.00% |
| klibf-2025 | 18 / 24 / 8 | 18 / 24 / 8 | 52.94%→52.94% |
| korea-expo-2025 | 145 / 19 / 0 | 145 / 19 / 0 | 93.85%→93.85% |
| kpet-setec-2025 | 178 / 12 / 13 | 178 / 12 / 13 | 93.44%→93.44% |
| leadingage-2025 | 0 / 5 / 54 | 0 / 5 / 54 | 0.00%→0.00% |
| megazoo-2025 | 579 / 43 / 18 | 579 / 43 / 18 | 95.00%→95.00% |
| mwe-2025 | 112 / 0 / 46 | 112 / 0 / 46 | 82.96%→82.96% |
| nanotexnology-2025 | 7 / 21 / 15 | 7 / 21 / 15 | 28.00%→28.00% |
| original-sample | 30 / 0 / 0 | 30 / 0 / 0 | 100.00%→100.00% |
| ors-2025 | 20 / 1 / 12 | 20 / 1 / 12 | 75.47%→75.47% |
| pifa-2025 | 0 / 17 / 176 | 0 / 17 / 176 | 0.00%→0.00% |
| soracom-2025 | 1 / 16 / 34 | 1 / 16 / 34 | 3.85%→3.85% |
| spe-well-2025 | 0 / 2 / 17 | 0 / 2 / 17 | 0.00%→0.00% |
| tceq-etfc-2025 | 512 / 0 / 0 | 512 / 0 / 0 | 100.00%→100.00% |
| world-dental-2025 | 219 / 236 / 57 | 219 / 236 / 57 | 59.92%→59.92% |

## 변경 영향과 검증

기존 예측 4,759개 중 **4,752개 부스 JSON은 완전히 동일**하다. 7개 Food Week 직사각형은 원본 프레임으로 축소했으며 ID·이름·색·설명과 모든 지도 홀 메타데이터를 보존했다. 기존 예측 삭제는 0, 추가는 B4101 1개다. A9119의 기존 FP가 해소됐다. 두 IoU 기준 모두 기존 정답 대응 손실이 없으며 새 FP와 새 겹침도 없다.

바뀐 기존 경계는 예측 순번 51·58·62·79·92·137·177이다. 이 중 58이 A9119이며, 79는 v3가 합쳐 둔 A9117 단위와 관련돼 v3에서는 FP로 남는다. 그 외 기존 대응의 IoU 변화도 아래에 숨기지 않고 기록했다.

| 기존 대응 정답 ID | 이전 IoU | 이후 IoU |
|---|---:|---:|
| region-286 | 0.878472 | 0.956522 |
| region-120 | 0.918403 | 0.914934 |
| region-453 | 0.878472 | 0.956522 |
| region-450 | 0.878472 | 0.956522 |
| region-291 | 0.918403 | 0.914934 |

Food Week 전체 파이프라인을 4조건으로 실행했다. 첫 비트는 옅은 프레임 보정, 둘째는 둥근 프레임 복구다. 초기 색 후보 추출만 캐시했고 나머지 후처리·OCR은 매번 실행했다. `00`은 기준 `00409a6`의 **전체 JSON과 일치**, `11`은 최종 전체 실행 JSON과 일치한다. 기존 대응 중 Food Week 2개 IoU는 0.918403→0.914934로 소폭 낮아졌고 3개는 높아졌다. 0.85 대응 손실은 없지만 모든 개별 경계 지표가 좋아진 것은 아니다.

| 조건 | Food Week TP / FP / FN · v3 0.85 |
|---|---:|
| 00 | 647 / 42 / 5 |
| 10 | 648 / 41 / 4 |
| 01 | 648 / 42 / 4 |
| 11 | 649 / 41 / 3 |

Python **184개**, Node **6개** 검사가 통과했다. 새 13개 Python 검사는 열린/약한 선, 같은 색 계열의 어두운 테두리, 과도한 축소·팽창, 작은 내부 빈 공간, 반복 실행, 다른 색의 이웃, 확대, 제목만 있는 상자, 멀거나 한 방향뿐인 이웃, 기존 점유 충돌과 둥근 모양 보존을 검증한다. 새·변경 후보 8개 및 남은 정답 3개를 원본과 전후 오버레이로 확인했다.

CEATEC 시설명 OCR은 이전과 같은 모델·런타임으로 활성화했다. 두 라운지 제외를 유지한다. 기존 확대·JPEG 판독 실패 3조건은 이번 작업에서 수정하지 않았다. 전체 지도 입력 변형에 대한 일반화 검증이나 평가용 30개 검증을 대신하지 않는다.

## 실행 환경과 기록

Python 3.13.5, NumPy 2.2.6, OpenCV 4.13.0, Pillow 12.3.0, ONNX Runtime 1.32.0, CPUExecutionProvider를 사용했다. 작업 중 기존 Python 환경의 패키지 접근에 문제가 생겨 `outputs/final-runtime`에 고정 `requirements-ocr.txt`로 별도 환경을 구성했다. 모델 해시는 기존 매니페스트와 같으며 소스·입력·정답·예측·스크립트 해시는 검증 JSON에 보관했다.

초기 `full` 실행은 프로세스 종료, `accepted` 실행은 작은 내부 빈 공간 보호 검사를 추가하기 위해 중단했다. 그 다음 `verified` 실행은 30개를 끝냈지만 Food Week와 InterBattery에서 90초 시간 제한에도 각각 약 2,184초·2,171초의 경과 시간이 기록돼 시간 초과로 채점됐다. 원인을 코드 성능 문제로 확정하지 않았으며 그 [실패 실행 원채점 기록](../data/evaluations/development-foodweek-final-interrupted-2026-12-05.json)을 그대로 보존했다. 이 실패를 최종 실행에서 일부 성공 결과로 바꿔 끼우지 않았다. 다음 `complete` 실행은 같은 소스·90초 제한·2작업자로 **30개 전부 다시 추출**했다.


`complete` 실행은 건수상 회귀가 없었으나 World Dental의 같은 색 계열 테두리 39개를 축소해 기존 IoU가 모두 낮아졌다. [그 실행](../data/evaluations/development-foodweek-final-2026-12-05.json), [두 지도 4조건 비교](../data/evaluations/development-foodweek-final-comparison-2026-12-05.json), [당시 소스 원문·해시](../data/evaluations/development-foodweek-frame-trial-source-2026-12-05.json)를 채택하지 않은 실험으로 보존했다. 검은색에 가까운 같은 색 계열 테두리가 원본 프레임 보정 조건을 통과하던 것을 확인했다. 최종 조건은 바탕과 테두리의 색상 차이도 요구하며 이에 대한 회귀 검사를 추가했다. 최종 `guarded` 실행은 다시 30개를 모두 추출했고 World Dental의 39개를 포함해 Food Week 이외 도형을 보존했다. 실제 채택 결과는 파일명 `development-foodweek-final-guarded-*`다.

원실행 보고서는 v1 채점이며 주요 표는 그 예측을 동일 v3로 재채점한 결과다.

| 원채점 구분 · IoU 0.85 | TP / FP / FN | 지도 평균 F1 | 부스 합산 F1 |
|---|---:|---:|---:|
| 이전 · 원채점 v1 | 4,137 / 622 / 1,040 | 64.58% | 83.27% |
| 이후 · 원채점 v1 | 4,139 / 621 / 1,038 | 64.59% | 83.30% |

- [전체 실행·소스·입력·옵션](../data/evaluations/development-foodweek-final-guarded-2026-12-05.json)
- [동일 v3 전후·기존 도형 대응·4조건 재실행](../data/evaluations/development-foodweek-final-guarded-comparison-2026-12-05.json)
- [전체 FP·FN 기하 분석](../data/evaluations/development-foodweek-final-guarded-errors-2026-12-05.json)
- [기존 누락 5개 추적](../data/evaluations/development-foodweek-final-guarded-trace-2026-12-05.json)
- [원본 육안 검수](../data/evaluations/development-foodweek-final-guarded-visual-review-2026-12-05.json)
- [검증·해시·기존 IoU 변화](../data/evaluations/development-foodweek-final-guarded-validation-2026-12-05.json)
- [참고 v5 동일 예측 재채점](../data/evaluations/development-foodweek-final-guarded-v5-rescore-2026-12-05.json)

재현 명령은 아래와 같다. 새 실행은 다른 출력 경로를 사용해 기록을 덮어쓰지 않는다. 일반 의존성에 더해 [선택형 OCR](facility-ocr-setup.md)을 준비해야 두 CEATEC 라운지 제외까지 재현한다.

```powershell
outputs/final-runtime/Scripts/python.exe scripts/evaluate_development.py --output-dir outputs/development-foodweek-final-guarded-2026-12-05 --workers 2 --timeout 90 --date 2026-12-05
Copy-Item outputs/development-foodweek-final-guarded-2026-12-05/report.json data/evaluations/development-foodweek-final-guarded-2026-12-05.json
outputs/final-runtime/Scripts/python.exe scripts/experiments/foodweek_final_ablation.py --report data/evaluations/development-foodweek-final-guarded-2026-12-05.json --run-dir outputs/development-foodweek-final-guarded-2026-12-05 --output data/evaluations/development-foodweek-final-guarded-comparison-2026-12-05.json --ablation-dir outputs/foodweek-final-guarded-ablation-2026-12-05
outputs/final-runtime/Scripts/python.exe scripts/analyze_remaining_errors.py --report data/evaluations/development-foodweek-final-guarded-2026-12-05.json --run-dir outputs/development-foodweek-final-guarded-2026-12-05 --output data/evaluations/development-foodweek-final-guarded-errors-2026-12-05.json --preview-dir outputs/foodweek-final-guarded-errors-2026-12-05 --preview-map foodweek-2025 --date 2026-12-05
outputs/final-runtime/Scripts/python.exe scripts/rescore_annotation_revision.py --revision-index data/annotations/revisions/2026-12-05-foodweek-units/index.json --stage data/evaluations/development-foodweek-precision-2026-12-05.json outputs/development-foodweek-precision-full-2026-12-05 --stage data/evaluations/development-foodweek-final-guarded-2026-12-05.json outputs/development-foodweek-final-guarded-2026-12-05 --output data/evaluations/development-foodweek-final-guarded-v5-rescore-2026-12-05.json
outputs/final-runtime/Scripts/python.exe scripts/experiments/foodweek_final_trace.py --comparison data/evaluations/development-foodweek-final-guarded-comparison-2026-12-05.json --errors data/evaluations/development-foodweek-final-guarded-errors-2026-12-05.json --output data/evaluations/development-foodweek-final-guarded-trace-2026-12-05.json
outputs/final-runtime/Scripts/python.exe scripts/render_foodweek_final_review.py
outputs/final-runtime/Scripts/python.exe scripts/experiments/validate_foodweek_final.py --report data/evaluations/development-foodweek-final-guarded-2026-12-05.json --run-dir outputs/development-foodweek-final-guarded-2026-12-05 --comparison data/evaluations/development-foodweek-final-guarded-comparison-2026-12-05.json --trace data/evaluations/development-foodweek-final-guarded-trace-2026-12-05.json --visual-review data/evaluations/development-foodweek-final-guarded-visual-review-2026-12-05.json --python-log outputs/foodweek-final-work-2026-12-05/python-tests-guarded.txt --node-log outputs/foodweek-final-work-2026-12-05/node-tests.txt --output data/evaluations/development-foodweek-final-guarded-validation-2026-12-05.json
```

육안 검수 JSON은 원본을 실제 확인한 판정 기록이다. 렌더 스크립트는 비교 그림만 생성하며 검수 완료를 자동으로 판정하지 않는다.

## 남은 작업

| 작업 | 완료 |
|---|:---:|
| Food Week 알고리즘 오류 2개 개선 | ☑ |
| 정답 단위 3개 검토·별도 v5 보존 | ☑ |
| 동일 v3 개발 30개 재평가·전후 문서·회귀 검증 | ☑ |
| CEATEC FN 293개(경계 오류 3개 포함) 분석과 개선 | ☐ |
| region-481과 기존 다른 무번호 보류 FP의 용도 확정 | ☐ |
| 시설명 OCR 확대·압축 실패 보완 | ☐ |
| 독립 검수·고정 프로토콜의 별도 평가용 30개 검증 | ☐ |

다음 구현 우선순위는 **CEATEC 누락 293개**다. 기하 선별상 경계 오류 3개·부분 검출 16개·예측이 전혀 겹치지 않는 274개로 나뉜다. 경계 3개를 먼저 분석하고, 대규모 누락의 단계별 원인을 추적해 넓은 범위에 적용할 수 있는 조건부터 수정한다. Food Week의 불확실한 공간은 임의로 부스에 포함하거나 정답에서 삭제하지 않는다.
