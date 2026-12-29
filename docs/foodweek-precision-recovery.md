# Food Week 소형·회전 부스 복구와 CEATEC 라운지 제외 — 2026-12-05

Food Week 누락은 **17→5개**, 대응은 **635→647개**, FP는 **42개 유지**, F1은 **95.56%→96.50%**다. CEATEC의 새 라운지 오검출 2곳을 제거해 FP **30→28개**로 줄였다. 개발용 30개 전체에서 기존 정답 대응 손실·새 FP·새 겹침은 0이다.

기준 소스는 `510a8f1`이다. [직전 보고서](foodweek-residual-recovery.md)의 Food Week 누락 17개와 CEATEC 라운지 2개를 대상으로 분석했다. **주요 전후 수치는 같은 v3, IoU 0.85**이며 기본 정답·채점기·입력·페이지·원본 해상도를 변경하지 않았다. v1 원실행 점수와 분리해 재채점했고 별도 평가용 30개는 실행하지 않았다.

## 원인과 구현

| 원인 | 이전 누락 | 복구 | 남음 |
|---|---:|---:|---:|
| 인셋 경계에 붙은 문자 | 3 | 3 | 0 |
| 조밀하게 붙은 짧은 숫자 묶음 | 1 | 1 | 0 |
| 짧은 행의 비표준 크기·바탕 연속성 | 4 | 4 | 0 |
| 기울어진 닫힌 외곽선 | 4 | 4 | 0 |
| 기존 채움 경계 오차 | 1 | 0 | 1 |
| 주변 배치 근거가 부족한 둥근 프레임 | 1 | 0 | 1 |
| 정답 단위 재검수 필요 | 3 | 0 | 3 |
| **합계** | **17** | **12** | **5** |

문자가 한 픽셀 인셋에 닿았을 때 원본 테두리 바깥의 가장 가까운 비테두리 열을 확인한다. 밖으로 이어지는 문자, 양쪽에 잘린 문자, 단색 덩어리는 복구하지 않는다. 별도의 불규칙 문자가 같은 기준선에 있는 경우에만 조밀한 숫자 묶음도 인정한다. 기존 부스 배치 근거를 계속 요구한다.

짧은 부스 행은 같은 크기·색의 후보 3개 이상이 연결되고, 각 후보가 기존 부스와 충분한 길이의 변을 공유해야 한다. 전체가 서로 다른 기존 기준 부스 2개 이상에 붙어 있어야 하므로 고립된 안내 상자끼리 복구 근거가 되지 않는다. G01은 국소 바탕의 3면 연속성 대신 이 연결 근거로 통과했다. 진단의 `local_background` 경로는 기존과 같지만 이번 `detailEvidence`는 문자·연결 행 보완을 뜻한다.

회전 부스는 원본 잉크의 닫힌 내부 윤곽에서 최소 사각형을 구하고, 곧게 편 임시 패치에서 내부 문자를 확인한다. 같은 기울기·색·짧은 변을 가진 인접 후보 4개 이상만 복구한다. 실제 출력은 기울어진 사각형이며 공유 선의 겹침을 피하는 미세 인셋을 적용한다. 페이지 전체의 회전·원근 보정을 구현한 것은 아니다.

이 후보들은 기존 색 영역 추출·외곽선 추가·점유 충돌 복구가 끝난 뒤 처리하며 축척 추정에 사용하지 않는다. 행사명·좌표·부스 번호·정답 목록을 운영 조건에 넣지 않았다. 새 후보가 기존 도형을 덮거나 재배치하지 않는다.

## CEATEC 시설명 확인

| 이전 예측 순번 | 원본 번호 | 원본 표기 | 컬러 판독 평균 / 최소 | 이진화 판독 평균 / 최소 | 결과 |
|---:|---|---|---:|---:|---|
| 163 | 1H113 | Inter BEE ラウンジ | 0.9691 / 0.9130 | 0.9866 / 0.9658 | 비부스 제외 |
| 167 | 1H106 | Inter BEE ラウンジ | 0.9691 / 0.9130 | 0.9866 / 0.9658 | 비부스 제외 |

번호와 닫힌 사각형만으로는 부스와 구분할 수 없어 **선택형 로컬 OCR**을 추가했다. 완전한 `ラウンジ` 또는 `lounge` 행을 두 영상 변형에서 같은 단어로 읽고 신뢰도 기준을 충족할 때만 제외한다. `Inter BEE`, 위 번호와 좌표는 판정에 사용하지 않는다. 생존 부스의 ID·좌표·도형은 유지하고 진단의 최종 예측 순번을 갱신한다.

모델·런타임이 없으면 기존 도형을 유지하고 상태를 JSON에 기록한다. **이번 평가에서는 OCR을 설치하고 활성화했다.** 일반 업체명·부스 번호 OCR이나 한국어 시설명 판독은 완료 범위에 포함하지 않는다. 설치 명령·고정 모델 출처·해시·라이선스는 [OCR 설정 문서](facility-ocr-setup.md), [매니페스트](../data/models/manifest.json)에 기록했다. 추출 중 네트워크 사용이나 이미지 전송은 없다.

국소 판독 변형 10조건 중 **7조건에서 제외에 성공**했다. 원본·위치 이동·밝기 85%는 두 시설 모두 성공했지만, 1.3배 확대는 둘 다 실패했고 JPEG 90은 1H113에서 실패했다. 실패 조건에서는 후보를 그대로 남긴다. 이는 전체 지도 재평가와 다른 국소 실험이며 확대·압축에 강건한 OCR이라는 근거로 삼지 않는다. [변형 결과](../data/evaluations/development-foodweek-precision-ocr-2026-12-05.json)를 그대로 보존했다.

## 같은 v3 개발 30개 전후

| 범위·IoU | 이전 TP / FP / FN | 이후 TP / FP / FN | 지도 평균 F1 | 부스 합산 F1 |
|---|---:|---:|---:|---:|
| 전체 30개 · 0.85 | 4,128 / 621 / 1,050 | 4,140 / 619 / 1,038 | 64.64%→64.67% | 83.17%→83.32% |
| 전체 30개 · 0.5 | 4,206 / 543 / 972 | 4,218 / 541 / 960 | 66.80%→66.84% | 84.74%→84.89% |
| 외부 29개 · 0.85 | 4,098 / 621 / 1,050 | 4,110 / 619 / 1,038 | 63.42%→63.46% | 83.06%→83.22% |
| 외부 29개 · 0.5 | 4,176 / 543 / 972 | 4,188 / 541 / 960 | 65.65%→65.69% | 84.65%→84.80% |

정답 5,178개, 예측 **4,749→4,759개**다. 2지도 F1 상승·28지도 모든 채점 지표 동일·하락 0이다. 성공 29·기존 cfDNA 오류 1·시간 초과 0이며 실패 지도의 12개도 FN에 포함했다. 최대 실행 시간은 **50.164초**, 제한은 지도당 90초, 작업자는 2개다. 엄격 통과 전체 3/30·외부 2/29, 겹침 16,994픽셀, 이미지 밖 예측 0개를 유지했다.

| 지도 | 이전 TP / FP / FN | 이후 TP / FP / FN | F1 전→후 |
|---|---:|---:|---:|
| afsa-2025 | 14 / 0 / 30 | 14 / 0 / 30 | 48.28%→48.28% |
| ai-summit-seoul-2025 | 72 / 2 / 0 | 72 / 2 / 0 | 98.63%→98.63% |
| asset-performance-2025 | 14 / 22 / 14 | 14 / 22 / 14 | 43.75%→43.75% |
| bath-book-2025 | 70 / 0 / 20 | 70 / 0 / 20 | 87.50%→87.50% |
| buildex-2024 | 284 / 14 / 3 | 284 / 14 / 3 | 97.09%→97.09% |
| ceatec-2025 | 150 / 30 / 293 | 150 / 28 / 293 | 48.15%→48.31% |
| ces-unveiled-2025 | 56 / 15 / 0 | 56 / 15 / 0 | 88.19%→88.19% |
| cfdna-2025 | 0 / 0 / 12 | 0 / 0 / 12 | 0.00%→0.00% |
| crca-2024 | 0 / 26 / 124 | 0 / 26 / 124 | 0.00%→0.00% |
| ebme-2025 | 151 / 27 / 5 | 151 / 27 / 5 | 90.42%→90.42% |
| education-korea-2025 | 229 / 20 / 9 | 229 / 20 / 9 | 94.05%→94.05% |
| efttex-2025 | 99 / 14 / 22 | 99 / 14 / 22 | 84.62%→84.62% |
| fhca-2025 | 276 / 1 / 8 | 276 / 1 / 8 | 98.40%→98.40% |
| foodweek-2025 | 635 / 42 / 17 | 647 / 42 / 5 | 95.56%→96.50% |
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

## 17개 개별 추적과 남은 작업

| 고정 정답 ID | 원본 표기 | 이번 결과 | 근거·잔여 원인 |
|---|---|---|---|
| region-190 | A5506 | 복구 · IoU 0.8784 | 인셋 경계에 붙은 문자; 원본 바깥으로 이어지지 않음 |
| region-225 | A3403 | 복구 · IoU 0.9366 | 이웃 부스 문자를 잘린 글자의 연속으로 오인하던 검사 보완 |
| region-287 | A9117·A9118 | 남음 | 원본에는 번호·테두리가 각각 있으나 v3는 합친 단위. 별도 정답 재검수 |
| region-288 | A9119 | 남음 | 기존 채움 24×24픽셀, 정답 22×22픽셀; IoU 0.8403. 기존 경계 보정 필요 |
| region-307 | A6506 | 복구 · IoU 0.9149 | 경계 근처 문자와 기존 얇은 테두리 인셋 적용 |
| region-358 | S1101 | 복구 · IoU 0.9565 | 조밀한 숫자 묶음과 같은 기준선의 별도 문자 확인 |
| region-375 | G01 | 복구 · IoU 0.8502 | 바탕 연속성 부족; 기존 부스 변과 연결된 짧은 행으로 확인 |
| region-376 | G02 | 복구 · IoU 0.8502 | 표준 단위와 다른 짧은 높이; 기존 부스 변에 연결 |
| region-377 | G03 | 복구 · IoU 0.9444 | 표준 단위와 다른 짧은 높이; 기존 부스 변에 연결 |
| region-378 | G04 | 복구 · IoU 0.9034 | 표준 단위와 다른 짧은 높이; 기존 부스 변에 연결 |
| region-382 | Ticket bar | 남음 | 시설을 포함한 v3 정답 단위 재검수; 부스로 강제 복구하지 않음 |
| region-481 | 무번호 C 격자 | 남음 | 빈칸에 번호 근거 없음. 실제 부스 여부 재검수 |
| L009 | L009 | 복구 · IoU 0.9211 | 같은 짧은 변·기울기를 가진 2배 길이 회전 부스 |
| L008 | L008 | 복구 · IoU 0.8956 | 닫힌 회전 외곽선·내부 문자·연속 배치 |
| L007 | L007 | 복구 · IoU 0.8885 | 닫힌 회전 외곽선·내부 문자·연속 배치 |
| L006 | L006 | 복구 · IoU 0.8849 | 닫힌 회전 외곽선·내부 문자·연속 배치 |
| B4001-House-of-Sauce | B4101 | 남음 | 주변 청록 부스와 색·배치가 다른 주황 둥근 프레임; 충분한 기준 부스 없음 |

기존 예측에서 라운지 2개를 제외한 **4,747개의 부스 JSON과 모든 홀 메타데이터가 그대로 보존**됐다. 기존 양쪽 IoU 정답 대응과 0.85 대응의 IoU도 동일하다. 새 부스 12개 전부·라운지 2개·잔여 5개를 원본과 대조했다. 구현 담당자의 검수이며 독립 검수는 아니다. G01·G02의 IoU는 각각 **0.8502**로 기준에 근접하므로 독립 경계 검수와 해상도 변화 검증이 필요하다.

v3 잔여 FP 619개는 기존 분류에서 라운지 2개만 제거한 **비부스 375·기하 관련 241·확인된 정답 누락 2·보류 1개**다. S0901·S0902의 별도 v4 보완은 유지하며 이번 주요 점수에 섞지 않았다. Food Week의 A9119 경계 보정과 B4101 후보 복구, 의심 정답 단위 3개의 별도 revision 검수, CEATEC 기존 경계 3개·FN 293개가 다음 과제다. 독립 검수와 평가용 30개 검증도 남아 있다.

## 검증·기록

- Python **171개**, Node **6개** 통과. 새 12개 검사는 경계 근처 문자·연결 행·회전 배치의 각도/크기 변화·빈칸 제외·반복 적용·OCR의 단어 전체 일치·두 판독 합의·신뢰도·미설치/해시 오류 처리를 검증한다.
- 변경된 두 지도에서 `000`(전체 비활성), `100`(소형 프레임만), `010`(회전만), `001`(OCR만), `111`(전체 활성)의 5조건을 실제 실행했다. 비활성은 직전 JSON, 활성은 이번 전체 실행 JSON과 완전히 일치했다. 색 후보 생성 결과만 캐시하고 후속 추출은 다시 실행했다.
- Food Week는 소형 프레임 경로에서 8개, 회전 경로에서 4개 대응이 늘었다. CEATEC는 OCR 경로에서만 FP 2개가 줄었다.
- [원실행 JSON](../data/evaluations/development-foodweek-precision-2026-12-05.json)은 v1 원채점과 실제 소스/입력/주석 해시를 담는다. [v3 전후·단계 분리](../data/evaluations/development-foodweek-precision-comparison-2026-12-05.json), [17개 추적](../data/evaluations/development-foodweek-precision-trace-2026-12-05.json), [전체 오류](../data/evaluations/development-foodweek-precision-errors-2026-12-05.json), [원본 검수](../data/evaluations/development-foodweek-precision-visual-review-2026-12-05.json), [검증 기록](../data/evaluations/development-foodweek-precision-validation-2026-12-05.json)을 함께 보존한다.
- 입력은 출처 매니페스트의 고정 전체 이미지, `auto`, 자동 축척, 3m 단위다. Python 3.13·NumPy 2.2.6·OpenCV 4.13.0·ONNX Runtime 1.32.0 CPU를 사용했다. 정확한 버전과 모델 해시는 실행 JSON·검증 기록에 있다. 외부 원본·렌더·미리보기·모델·실행 outputs는 커밋하지 않는다.

## 재현

먼저 [OCR 설정](facility-ocr-setup.md)을 완료한다. 이번 실행의 전용 가상환경을 사용하는 명령은 다음과 같다.

```powershell
outputs/ocr-runtime/Scripts/python.exe -m unittest discover -s tests -v
node --test tests/test_editor.cjs
outputs/ocr-runtime/Scripts/python.exe scripts/evaluate_development.py --output-dir outputs/development-foodweek-precision-full-2026-12-05 --workers 2 --timeout 90 --date 2026-12-05
Copy-Item outputs/development-foodweek-precision-full-2026-12-05/report.json data/evaluations/development-foodweek-precision-2026-12-05.json
outputs/ocr-runtime/Scripts/python.exe scripts/experiments/foodweek_precision_ablation.py --report data/evaluations/development-foodweek-precision-2026-12-05.json --run-dir outputs/development-foodweek-precision-full-2026-12-05 --output data/evaluations/development-foodweek-precision-comparison-2026-12-05.json
python scripts/analyze_remaining_errors.py --report data/evaluations/development-foodweek-precision-2026-12-05.json --run-dir outputs/development-foodweek-precision-full-2026-12-05 --output data/evaluations/development-foodweek-precision-errors-2026-12-05.json --preview-dir outputs/foodweek-precision-errors-2026-12-05 --preview-map foodweek-2025 --date 2026-12-05
python scripts/experiments/foodweek_precision_trace.py --comparison data/evaluations/development-foodweek-precision-comparison-2026-12-05.json --errors data/evaluations/development-foodweek-precision-errors-2026-12-05.json --output data/evaluations/development-foodweek-precision-trace-2026-12-05.json
python scripts/render_foodweek_precision_review.py
outputs/ocr-runtime/Scripts/python.exe scripts/experiments/facility_ocr_probe.py
outputs/ocr-runtime/Scripts/python.exe scripts/experiments/validate_foodweek_precision.py --report data/evaluations/development-foodweek-precision-2026-12-05.json --run-dir outputs/development-foodweek-precision-full-2026-12-05 --comparison data/evaluations/development-foodweek-precision-comparison-2026-12-05.json --trace data/evaluations/development-foodweek-precision-trace-2026-12-05.json --visual-review data/evaluations/development-foodweek-precision-visual-review-2026-12-05.json --python-log outputs/foodweek-precision-work-2026-12-05/python-tests.txt --node-log outputs/foodweek-precision-work-2026-12-05/node-tests.txt --output data/evaluations/development-foodweek-precision-validation-2026-12-05.json
```

새 실행은 다른 출력 디렉터리와 보고서 이름을 사용해 이 기록을 덮어쓰지 않는다. 위 경로는 당시 실행을 식별하기 위한 기록이다. 원본 검수 JSON은 렌더된 그림을 실제 확인한 판정 기록이며 렌더 스크립트가 자동으로 승인하지 않는다.

| 작업 | 완료 |
|---|:---:|
| Food Week 기존 누락 17개 원인·개별 결과 기록 | ☑ |
| 작은 부스 8개·회전 부스 4개 복구 | ☑ |
| CEATEC 라운지 2곳 출처·시설명 확인과 제외 | ☑ |
| 같은 v3 개발 30개 재평가·회귀·전후 문서 | ☑ |
| 남은 Food Week 알고리즘 오류 2개 | ☐ |
| 의심 정답 단위 3개 별도 revision·독립 검수 | ☐ |
| OCR 확대·압축 실패 조건 개선 | ☐ |
| 별도 평가용 30개 검증 | ☐ |
