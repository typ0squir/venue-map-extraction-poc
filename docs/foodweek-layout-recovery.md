# Food Week 혼합 배치·경계 점유 복구 — 2026-12-05

Food Week 누락은 **68→29개**, 정답 대응은 **584→623개**, F1은 **91.54%→94.61%**로 개선됐다. 현재 v3 정답에 없는 번호 영역 2개가 새로 검출되어 FP는 **40→42개**다. 요청 대상 51개 중 39개를 복구했으며 12개는 남아 있다.

작업 시작 기준은 `98a31c0`이다. [직전 개선](foodweek-background-recovery.md)의 잔여 68개 중 **배치·크기 조건 43개와 점유 충돌 8개**를 고정해 분석했다. 이전 정답·입력·매니페스트·채점기는 변경하지 않는다. 이 문서의 지표는 이전과 이후를 **동일 v3, IoU 0.85**로 채점한 결과다.

## 고정한 51개 원인과 개선

| 기존 분류 | 이전 | 이번 추가 대응 | 남음 |
|---|---:|---:|---:|
| 배치·크기·선정 조건 | 43 | 31 | 12 |
| 선정 외곽선의 점유 충돌 | 8 | 8 | 0 |
| **요청 대상 합계** | **51** | **39** | **12** |
| 다른 원인의 기존 누락 | 17 | 0 | 17 |
| **Food Week 전체 누락** | **68** | **39** | **29** |

배치·크기 43개는 내부 문자와 닫힌 외곽선이 있는데도 같은 크기의 이웃이 부족하거나, 기존 선정 부스 3개가 각 후보의 가까운 범위에 없어서 탈락했다. C 계열처럼 작은 부스·가로로 긴 부스·큰 부스가 함께 놓인 구역과 A 계열의 큰 부스에서 확인했다. 새 판정은 이미 통과한 문자·외곽선 후보들이 같은 크기 단위와 테두리 색, 정렬된 변, 제한된 간격으로 연결되는지 검사한다. 연결된 전체에 기존 기준 부스가 최소 3개 있어야 하며, 후보를 순서대로 기준 부스로 승격시키지 않는다.

점유 충돌 8개는 B 계열의 `region-049·056·073·077·095·097·110·417`이다. 위쪽의 기존 유색 부스가 공통 테두리 한 줄을 차지해 새 외곽선을 전부 버리던 문제였다. 새 후보의 겹침이 얇은 외곽 띠에만 있고 원본 테두리 잉크가 확인될 때, 그 띠만 제외한 사각형을 다시 검사한다. 내부 점유가 있거나 원본 선 근거가 없거나 면적 감소가 10%를 넘으면 복구하지 않는다. 이번 8개는 모두 위쪽 1픽셀을 제외해 복구했다.

두 기능 모두 기존 후보 처리가 끝난 뒤 추가하며, 기존 부스 좌표·모양·ID를 바꾸지 않는다. 지도명·정답·특정 좌표·부스 번호는 추출 조건에 사용하지 않았다. 내부 대각선·빈 상자·문자 완전성·홀 경계 검사도 유지한다.

## 새 후보의 출처와 평가상 한계

새 예측은 63개이며 Food Week 41개·CEATEC 15개·MWE 4개·ORS 3개다. 원본·이전·이후 10장 시트에서 전부 대조했다. 이 중 61개는 v3 정답과 IoU 0.85에서 대응한다.

Food Week의 새 예측 **S0901·S0902**는 원본에 번호가 있는 닫힌 사각형으로 보이나, 현재 v3 정답과 겹치는 영역이 없다. 이를 정답에 추가하거나 채점에서 제외하지 않고 **FP 2개**로 유지한다. 원본의 회색 부가 영역까지 포함한 정답 단위는 별도 출처·주석 검수가 필요하다. 이번 원본 대조는 구현 담당자의 검수이며 독립 검수가 아니다.

두 번호는 현재 렌더에서 읽은 임시 판독명이다. 재검수 대상은 최종 예측 인덱스 **624·656**, 픽셀 경계 **[829, 1004, 24, 46]·[1031, 1004, 23, 46]**로 고정하며 정확한 번호 판독도 확인한다.

기존 Food Week 보류 후보 59(`booth_60`)도 그대로 유지한다. 기존 FP 617개의 점유 영역은 보존되므로 이전 분류를 이어받고, 새 2개를 출처·정답 검수 보류로 구분한다. 분류는 **비부스 375·기하 관련 241·보류 3 = FP 619개**다. CEATEC의 직전 새 경계 오류 3개는 이번 변경으로 해결되지 않았으며 FP 28개에 포함한다.

## 검증 범위

개발용 30개의 고정된 전체 이미지를 자동 축척·자동 분할·실제 단위 3m 가정·작업자 2개·지도당 90초로 실행한다. 원실행 보고서는 v1이고, 전후 비교와 오류 분석은 같은 v3로 재채점한다. 실패 지도도 빈 예측으로 채점한다. 별도 평가용 30개는 실행하지 않는다.

초기 전체 실행에서는 `mixed_sizes=False`를 줘도 새 연결 판정이 켜지는 옵션 회귀가 발견됐다. 이 경로를 수정한 뒤 Python 148개·Node 6개 검사를 통과했고 최종 소스로 전체 30개를 다시 실행했다. 초기 실행은 당시 소스 전문과 함께 보존한다. 최종 기능별 검증은 두 기능을 모두 끄면 이전 전체 JSON, 모두 켜면 최종 전체 JSON과 같은지 확인한다.

새 회귀 검사 11개는 혼합 크기 연결, 후보 순서 불변성, 기준 부스 부족·거리·색·크기 불일치, 빈 상자와 대각선, 확대·축소·밝기·JPEG, 네 방향 경계 점유, 내부 충돌·큰 침범·원본 선 없는 충돌, 기존 도형 보존·겹침 방지·재적용을 다룬다. 기존 원본·50%·200% 크기·80% 밝기·JPEG 90의 30개 정답 대응·겹침 0도 유지했다.

실험 출력·다운로드 원본·렌더·미리보기는 Git에서 제외한다. 코드·회귀 검사·재현 스크립트·평가 JSON·전후 문서를 같은 작업 단위로 커밋한다.

## 같은 v3 전체 전후 결과

| 범위·기준 | 이전 TP / FP / FN | 이후 TP / FP / FN | 지도 평균 F1 전→후 | 부스 합산 F1 전→후 |
|---|---:|---:|---:|---:|
| 전체 30개, IoU 0.85 | 4,029 / 617 / 1,149 | 4,090 / 619 / 1,088 | 63.68%→64.25% | 82.02%→82.73% |
| 전체 30개, IoU 0.5 | 4,107 / 539 / 1,071 | 4,168 / 541 / 1,010 | 65.84%→66.41% | 83.61%→84.31% |
| 외부 29개, IoU 0.85 | 3,999 / 617 / 1,149 | 4,060 / 619 / 1,088 | 62.43%→63.01% | 81.91%→82.63% |
| 외부 29개, IoU 0.5 | 4,077 / 539 / 1,071 | 4,138 / 541 / 1,010 | 64.66%→65.25% | 83.51%→84.22% |

정답 5,178개·예측 4,646→4,709개다. 실행 성공 29·기존 cfDNA 오류 1·시간 초과 0이며, cfDNA 정답 12개를 누락에 포함했다. 최대 실행 시간은 51.316초다. 4개 지도 F1 상승·26개 모든 채점 지표 동일·하락 0개다. 엄격 통과는 전체 3/30·외부 2/29로 동일하다.

기존 **4,646개 부스 JSON과 홀 메타데이터가 동일**하며 기존 대응의 IoU 하락도 없다. IoU 0.5·0.85 양쪽 정답 대응 손실 0, 새 겹침 0이다. 기존 겹침 16,994픽셀과 이미지 밖 예측 0개를 유지했다. 새 63개 중 61개가 두 기준 모두 정답에 대응하고 2개는 두 기준 모두 FP다.

| 지도 ID | 이전 TP / FP / FN | 이후 TP / FP / FN | F1 전→후, IoU 0.85 |
|---|---:|---:|---:|
| afsa-2025 | 14 / 0 / 30 | 14 / 0 / 30 | 48.28%→48.28% |
| ai-summit-seoul-2025 | 72 / 2 / 0 | 72 / 2 / 0 | 98.63%→98.63% |
| asset-performance-2025 | 14 / 22 / 14 | 14 / 22 / 14 | 43.75%→43.75% |
| bath-book-2025 | 70 / 0 / 20 | 70 / 0 / 20 | 87.50%→87.50% |
| buildex-2024 | 284 / 14 / 3 | 284 / 14 / 3 | 97.09%→97.09% |
| ceatec-2025 | 111 / 28 / 332 | 126 / 28 / 317 | 38.14%→42.21% |
| ces-unveiled-2025 | 56 / 15 / 0 | 56 / 15 / 0 | 88.19%→88.19% |
| cfdna-2025 | 0 / 0 / 12 | 0 / 0 / 12 | 0.00%→0.00% |
| crca-2024 | 0 / 26 / 124 | 0 / 26 / 124 | 0.00%→0.00% |
| ebme-2025 | 151 / 27 / 5 | 151 / 27 / 5 | 90.42%→90.42% |
| education-korea-2025 | 229 / 20 / 9 | 229 / 20 / 9 | 94.05%→94.05% |
| efttex-2025 | 99 / 14 / 22 | 99 / 14 / 22 | 84.62%→84.62% |
| fhca-2025 | 276 / 1 / 8 | 276 / 1 / 8 | 98.40%→98.40% |
| foodweek-2025 | 584 / 40 / 68 | 623 / 42 / 29 | 91.54%→94.61% |
| interbattery-europe-2025 | 104 / 12 / 43 | 104 / 12 / 43 | 79.09%→79.09% |
| k-edu-wave-2025 | 153 / 0 / 0 | 153 / 0 / 0 | 100.00%→100.00% |
| klibf-2025 | 18 / 24 / 8 | 18 / 24 / 8 | 52.94%→52.94% |
| korea-expo-2025 | 145 / 19 / 0 | 145 / 19 / 0 | 93.85%→93.85% |
| kpet-setec-2025 | 178 / 12 / 13 | 178 / 12 / 13 | 93.44%→93.44% |
| leadingage-2025 | 0 / 5 / 54 | 0 / 5 / 54 | 0.00%→0.00% |
| megazoo-2025 | 579 / 43 / 18 | 579 / 43 / 18 | 95.00%→95.00% |
| mwe-2025 | 108 / 0 / 50 | 112 / 0 / 46 | 81.20%→82.96% |
| nanotexnology-2025 | 7 / 21 / 15 | 7 / 21 / 15 | 28.00%→28.00% |
| original-sample | 30 / 0 / 0 | 30 / 0 / 0 | 100.00%→100.00% |
| ors-2025 | 15 / 1 / 17 | 18 / 1 / 14 | 62.50%→70.59% |
| pifa-2025 | 0 / 17 / 176 | 0 / 17 / 176 | 0.00%→0.00% |
| soracom-2025 | 1 / 16 / 34 | 1 / 16 / 34 | 3.85%→3.85% |
| spe-well-2025 | 0 / 2 / 17 | 0 / 2 / 17 | 0.00%→0.00% |
| tceq-etfc-2025 | 512 / 0 / 0 | 512 / 0 / 0 | 100.00%→100.00% |
| world-dental-2025 | 219 / 236 / 57 | 219 / 236 / 57 | 59.92%→59.92% |

## 기능별 효과 분리

| 연결된 혼합 배치 | 원본 테두리 충돌 복구 | Food Week TP / FP / FN |
|:---:|:---:|---:|
| 끔 | 끔 | 584 / 40 / 68 |
| 끔 | 켬 | 592 / 40 / 60 |
| 켬 | 끔 | 615 / 42 / 37 |
| 켬 | 켬 | 623 / 42 / 29 |

연결된 배치 판정은 31개, 충돌 복구는 8개를 대응한다. 새 FP 2개는 배치 판정에서 생겼으며 충돌 복구의 추가 FP는 없다. Food Week의 4조건과 변경된 나머지 3개 지도의 활성/비활성 실행을 재현했다. 초기 색상 후보만 캐시하고 나머지 추출 경로를 실행했다. 두 기능을 끄면 직전 전체 JSON, 켜면 최종 전체 JSON과 완전히 같다.

## 남은 Food Week 29개

| 현재 탈락 단계 | 수 |
|---|---:|
| 배치·크기·선정 조건 | 12 |
| 내부 문자 근거 | 6 |
| 대응하는 닫힌 윤곽 없음 | 5 |
| 내부 인쇄량 | 3 |
| 크기·비율·사각 점유 조건 | 1 |
| 국소 바탕 연속성 | 1 |
| 기존 후보 경계 불일치 | 1 |
| **합계** | **29** |

대상 43개 중 남은 12개는 다음과 같다. 기준 부스가 없는 작은 군집을 자체 근거만으로 승격하거나, 짧은 변을 임의의 분수 단위로 허용하는 변경은 이번 범위에 포함하지 않았다.

| 남은 원인 | 수 | 고정 정답 ID |
|---|---:|---|
| 같은 색·정렬·거리 조건으로 연결되는 기준 부스 부족 | 8 | region-278·279·280·282·325·326·396, B4001-House-of-Sauce |
| 기존 기준 부스의 공통 크기 단위와 맞지 않음 | 4 | region-376·377·378·382 |

공간 분류는 미검출 21·부분 검출 6·분할 1·경계 1이다. 4장 시트에서 29개를 모두 원본과 대조했다. 대상 51개 밖의 17개도 그대로 누락에 포함한다. A9119의 기존 경계 오류(IoU 0.8403), L006~L009 회전 부스, 매우 긴 B6001 등이 남는다. `Ticket bar` 등 시설명으로 보이는 정답 단위는 v3 해석을 유지하며 별도 독립 검수가 필요하다. `B4001-House-of-Sauce`는 기존 정답 ID이고 원본 번호는 B4101로 보인다. 이번 알고리즘 변경에서 주석 이름이나 영역을 수정하지 않았다.

## 평가 기록과 재현

기준 출력은 `outputs/development-foodweek-background-accepted-2026-12-05`, 최종 출력은 `outputs/development-foodweek-layout-accepted-2026-12-05`다. 최종 실행의 `extractor_commit`은 시작 HEAD `98a31c0`이며 실제 실행 코드는 `source_hashes`로 식별한다. 초기 전체 실행과 최종 실행의 예측 JSON 해시는 29개 모두 같다. 최종 소스는 혼합 크기 기능을 끄는 옵션도 정상적으로 존중한다.

- [최종 원실행 보고서(v1)](../data/evaluations/development-foodweek-layout-2026-12-05.json)
- [같은 v3 비교·기능별 실행·기존 도형 보존](../data/evaluations/development-foodweek-layout-comparison-2026-12-05.json)
- [43개·8개 고정 대상의 이전 소스 진단](../data/evaluations/development-foodweek-layout-diagnosis-2026-12-05.json)
- [기존 누락 68개 전후 단계 추적](../data/evaluations/development-foodweek-layout-trace-2026-12-05.json)
- [전체 개발 지도 오류 분석](../data/evaluations/development-foodweek-layout-errors-2026-12-05.json)
- [새 후보 63개·잔여 29개 원본 검수](../data/evaluations/development-foodweek-layout-visual-review-2026-12-05.json)
- [검증·소스·입력·정답·검사 해시](../data/evaluations/development-foodweek-layout-validation-2026-12-05.json)
- [옵션 회귀 수정 전 초기 전체 실행과 소스](../data/evaluations/development-foodweek-layout-initial-2026-12-05.json)

아래는 새 출력 경로에서 재현하는 명령이다. 출처 입력과 직전 기준 출력이 필요하며 기존 평가 기록을 덮어쓰지 않는다.

```powershell
python -X utf8 -m unittest discover -s tests -v
node --test tests/test_editor.cjs
python -X utf8 scripts/evaluate_development.py --workers 2 --timeout 90 --date 2026-12-05 --output-dir outputs/foodweek-layout-replay
python -X utf8 scripts/experiments/foodweek_layout_ablation.py --report outputs/foodweek-layout-replay/report.json --run-dir outputs/foodweek-layout-replay --output outputs/foodweek-layout-replay/comparison.json --ablation-dir outputs/foodweek-layout-replay/ablation
python -X utf8 scripts/analyze_remaining_errors.py --report outputs/foodweek-layout-replay/report.json --run-dir outputs/foodweek-layout-replay --output outputs/foodweek-layout-replay/errors.json --preview-dir outputs/foodweek-layout-replay/previews --preview-map foodweek-2025 --date 2026-12-05
python -X utf8 scripts/experiments/foodweek_layout_trace.py --report outputs/foodweek-layout-replay/report.json --run-dir outputs/foodweek-layout-replay --errors outputs/foodweek-layout-replay/errors.json --output outputs/foodweek-layout-replay/trace.json
python -X utf8 scripts/experiments/foodweek_layout_diagnosis.py --comparison outputs/foodweek-layout-replay/comparison.json --run-dir outputs/foodweek-layout-replay --output outputs/foodweek-layout-replay/diagnosis.json
python -X utf8 scripts/render_foodweek_layout_review.py --comparison outputs/foodweek-layout-replay/comparison.json --run-dir outputs/foodweek-layout-replay --output-dir outputs/foodweek-layout-replay/review
```

[검증 스크립트](../scripts/experiments/validate_foodweek_layout.py)는 저장된 비교·검수 기록·테스트 로그로 소스·참조 해시와 기존 JSON 보존을 검사한다. 실제 실행 파일의 경로와 해시는 검증 JSON에 남겼다. 의미 판정은 렌더러가 자동으로 생성하지 않는다.

- [x] 고정 대상 43개·8개 원인 분석과 전후 추적.
- [x] 혼합 배치의 연결 근거와 새 후보 테두리 충돌 복구 구현.
- [x] 같은 v3 개발 30개 전체 재평가와 실패 포함 채점.
- [x] 기능별 활성/비활성 재현, 기존 도형·정답 대응·겹침 검증.
- [x] Python 148개·Node 6개 통과, 새 후보 63개·잔여 29개 원본 대조.
- [x] 전후 Markdown·평가 JSON·개선 체크리스트 갱신.
- [ ] Food Week 잔여 29개 및 CEATEC FN 317개·기존 경계 FP 3개 개선.
- [ ] S0901·S0902와 기존 Food Week 보류 1건의 출처·정답 단위 재검수.
- [ ] 독립 정답 검수·프로토콜 고정·별도 평가용 30개 검증.
