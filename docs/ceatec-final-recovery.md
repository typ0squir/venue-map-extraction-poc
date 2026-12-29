# CEATEC 실제 누락 18개 개선과 정답 단위 재검수

평가 기록일: 2026-12-08. 기준선 `0d84ac7`의 실제 부스 누락 18개를 분석해 **17개(직사각형 14·사다리꼴 3)를 복구**했다. 같은 v3 CEATEC는 **TP/FP/FN 415/26/28 → 432/26/11**, F1 **93.89% → 95.89%**다. 남은 실제 누락은 **region-317(5H324) 1개**다. 새 FP·기존 대응 손실·새 겹침은 0이며 다른 개발 지도 29개의 지표는 같다.

정답 재검수는 별도 커밋 `a7e129c`로 먼저 완료했다. [출처 재검수 문서](ceatec-nonbooth-review.md)의 회색 비전시 면 9개·AX Park Stage 1개를 별도 **v7**에서 제외했다. 이번 주 평가는 요청한 **v3·개발 30개·정답 5,178개**를 그대로 사용해 해당 10개도 FN으로 집계한다. v7 정정 효과를 추출 성능 개선에 합치지 않는다. 별도 평가용 30개와 독립 검수는 미실행이다.

## 실제 18개의 원인과 결과

직전 단계의 전체 누락 28개에서 출처 재검수 대상 10개를 분리하고, 나머지 18개를 원본과 대조했다. 아래는 이전의 더 넓은 104개 분류를 이어 붙인 값이 아니라 **직전 추출 단계 기준의 중복 없는 분류**다.

| 이전 탈락 원인 | 실제 누락 | 복구 | 남음 | 처리 |
|---|---:|---:|---:|---|
| 적합한 후보 미생성 | 9 | 8 | 1 | 이웃 부스의 크기·간격으로 위치를 제안하고 원본 선에 맞춤 |
| 업체명을 내부 구획으로 오인 | 3 | 3 | 0 | 짧고 진한 문자 띠와 양옆이 빈 얇은 구분선 구별 |
| 경계 확장 후 점유 충돌 | 1 | 1 | 0 | 작은 원본 윤곽은 우측·하단의 배타적 끝점 유지 |
| 원본 테두리 지지율 | 1 | 1 | 0 | 주변 셀과 일치하는 작은 원본 면 재검사 |
| 상단 번호 행 | 1 | 1 | 0 | 이웃에서 제안한 원본 선 위치로 번호 대역 정렬 |
| 사다리꼴 | 3 | 3 | 0 | 원본의 사선 포함 4변을 다각형으로 보존 |
| **합계** | **18** | **17** | **1** | 정답 수정과 별개 |

운영 코드에는 행사명·정답 ID·정답 좌표·번호 값이 없다. 참조 경계는 평가와 사후 탈락 단계 연결에만 사용한다. 새 후보는 다음 후보의 기준 부스로 승격되지 않는다.

## 구현

새 `cad_neighbor_frames.py`는 기존 상세 CAD 복구 뒤, 도면 잡음·시설명 제외 전에 실행된다. 원래 발견한 번호 CAD 외곽선 6개 이상에서 글자 크기를 추정한다. 이전 부스의 상하좌우와 긴 부스의 반복 셀 간격에서 후보를 만들지만, 배치만으로 추가하지 않고 원본의 상·하단 및 측면 선, 모서리, 상단 문자, 흰 바탕을 다시 요구한다.

작은 윤곽을 다시 시도할 때는 가까운 기존 부스의 정사각 셀 크기와 정렬을 확인한다. 이 검사가 없는 초안은 벽·회사명 조각 6개를 추가해 기각했다. 회사명 전체를 구획선으로 취급하지 않도록 연속한 얇은 행·열의 양쪽 빈 공간을 검사하며, 긴 대각선·X자 시설 기호는 기존 검사로 제외한다. 새 직사각형의 테두리 충돌만 공통 함수로 조정하고 기존 도형의 내부 점유는 보호한다.

사다리꼴은 원본의 닫힌 내부 윤곽에서 볼록 4각형을 찾고, 수평·수직에 가까운 3변과 실제 사선 1변, 상단 문자와 흰 내부·주변 배치를 요구한다. 작은 꼭짓점 요철만 근사하며 원본 윤곽의 면적이 근사 4각형 면적의 97% 이상인지 확인한다. 사선은 축 정렬 사각형으로 대체하지 않는다. 다각형 픽셀 점유와 기존 점유가 겹치면 추가하지 않는다.

홀 좌표·축척과 기존 부스는 바꾸지 않았다. 새 단계의 근거와 뒤 필터 적용 후 최종 인덱스를 진단 JSON에 기록한다. 규칙·임계값은 개발 자료에서 조정했으며 미사용 지도에 대한 일반화 성능을 뜻하지 않는다.

## 실행 기준과 전후 결과

- 기준선: `0d84ac7`, `development-ceatec-residual-2026-12-08.json`. 최종 실행 HEAD는 정답 문서 커밋 `a7e129c`이며 실제 수정 소스 전체 SHA-256은 평가 JSON에 동결했다.
- 입력: 고정 매니페스트의 전체 이미지. CEATEC 4000×2828, SHA-256 `e9127ffcd16e37b3023f960f70f5b62f1e11f7b9f97e1a457bc231d7c3cd3431`.
- 정답: `data/annotations/revisions/2026-12-03-pending-review/index.json`, SHA-256 `cb745a9fbc8d813ac2dfae57cda102b2bbc3c00fd516421e839623788a6318c1`. CEATEC 443개, SHA-256 `8e513bd590783e33ed6bedb107565e871439ff6f14741395d98678321d6b3991`.
- 자동 축척·auto 분할·단위 3m·IoU 0.5/0.85·지도당 90초·worker 2. 전체 이미지 그대로 실행. 시설명 OCR 모델과 ONNX Runtime 1.32.0 CPU는 기준선과 동일.
- 원채점 v1 보고서와 동일 v3 재채점 비교를 분리했다. 실패 지도도 빈 예측으로 채점했다.

| 동일 v3 · IoU 0.85 | 이전 | 개선 후 |
|---|---:|---:|
| CEATEC TP / FP / FN | 415 / 26 / 28 | **432 / 26 / 11** |
| 개발 30개 TP / FP / FN | 4,407 / 616 / 771 | **4,424 / 616 / 754** |
| 개발 30개 평균 / 합산 F1 | 66.20% / 86.40% | **66.27% / 86.59%** |
| 외부 개발 29개 TP / FP / FN | 4,377 / 616 / 771 | **4,394 / 616 / 754** |
| 외부 개발 29개 평균 / 합산 F1 | 65.04% / 86.32% | **65.10% / 86.51%** |
| 전체 예측 / 정답 | 5,023 / 5,178 | 5,040 / 5,178 |
| 겹침 픽셀 / 이미지 이탈 | 16,994 / 0 | 16,994 / 0 |
| 엄격 통과 지도 | 3 / 30 | 3 / 30 |

IoU 0.5 전체는 **4,481 / 542 / 697 → 4,498 / 542 / 680**, 평균·합산 F1 **68.32%·87.85% → 68.39%·88.04%**다. 성공 29·cfDNA 실패 1·시간 초과 0이며 실패 지도 FN 12개도 포함했다.

이번 최장 실행은 **86.789초**(World Dental)이며 CEATEC는 **82.539초**다. CEATEC 기준선 기록은 39.278초, 전체 최장 기록은 46.483초였다. 이번 실행은 더 길어 90초 제한에 대한 여유가 작다. 두 실행의 시간 차이에는 실행 환경 부하·내보내기가 포함되므로 알고리즘 단독 비용으로 해석하지 않는다. 아래 분리 실행 시간은 초기 색상 후보를 캐시한 추출·JSON 직렬화 구간을 한 번씩 측정한 값이다. 반복 성능 벤치마크는 아니다.

| 분리 실행 | 꺼짐 | 켜짐 |
|---|---:|---:|
| 추출·JSON 직렬화 시간 | 56.691초 | 60.313초 |

### 정답 revision 분리

| 동일 최종 예측 · CEATEC | TP | FP | FN |
|---|---:|---:|---:|
| 주 평가 v3 | 432 | 26 | 11 |
| 이전 참고 v6 | 433 | 25 | 11 |
| 새 참고 v7 | 433 | 25 | 1 |

4H001 추가와 비전시 면 10개 제외는 정답 수정 효과다. v3 FP 26개와 FN 11개를 임의로 줄이지 않는다. v7은 총 434개 CEATEC 단위를 가지며 이전 v6와 v3는 보존한다.

### 개발 30개 상세

| 지도 | 이전 TP / FP / FN | 개선 후 TP / FP / FN | F1 이전 → 이후 |
|---|---:|---:|---:|
| afsa-2025 | 14 / 0 / 30 | 14 / 0 / 30 | 48.28% → 48.28% |
| ai-summit-seoul-2025 | 72 / 2 / 0 | 72 / 2 / 0 | 98.63% → 98.63% |
| asset-performance-2025 | 14 / 22 / 14 | 14 / 22 / 14 | 43.75% → 43.75% |
| bath-book-2025 | 70 / 0 / 20 | 70 / 0 / 20 | 87.50% → 87.50% |
| buildex-2024 | 284 / 14 / 3 | 284 / 14 / 3 | 97.09% → 97.09% |
| ceatec-2025 | 415 / 26 / 28 | 432 / 26 / 11 | 93.89% → 95.89% |
| ces-unveiled-2025 | 56 / 15 / 0 | 56 / 15 / 0 | 88.19% → 88.19% |
| cfdna-2025 | 0 / 0 / 12 | 0 / 0 / 12 | 0.00% → 0.00% |
| crca-2024 | 0 / 26 / 124 | 0 / 26 / 124 | 0.00% → 0.00% |
| ebme-2025 | 151 / 27 / 5 | 151 / 27 / 5 | 90.42% → 90.42% |
| education-korea-2025 | 229 / 20 / 9 | 229 / 20 / 9 | 94.05% → 94.05% |
| efttex-2025 | 99 / 14 / 22 | 99 / 14 / 22 | 84.62% → 84.62% |
| fhca-2025 | 276 / 1 / 8 | 276 / 1 / 8 | 98.40% → 98.40% |
| foodweek-2025 | 649 / 41 / 3 | 649 / 41 / 3 | 96.72% → 96.72% |
| interbattery-europe-2025 | 104 / 12 / 43 | 104 / 12 / 43 | 79.09% → 79.09% |
| k-edu-wave-2025 | 153 / 0 / 0 | 153 / 0 / 0 | 100.00% → 100.00% |
| klibf-2025 | 18 / 24 / 8 | 18 / 24 / 8 | 52.94% → 52.94% |
| korea-expo-2025 | 145 / 19 / 0 | 145 / 19 / 0 | 93.85% → 93.85% |
| kpet-setec-2025 | 178 / 12 / 13 | 178 / 12 / 13 | 93.44% → 93.44% |
| leadingage-2025 | 0 / 5 / 54 | 0 / 5 / 54 | 0.00% → 0.00% |
| megazoo-2025 | 579 / 43 / 18 | 579 / 43 / 18 | 95.00% → 95.00% |
| mwe-2025 | 112 / 0 / 46 | 112 / 0 / 46 | 82.96% → 82.96% |
| nanotexnology-2025 | 7 / 21 / 15 | 7 / 21 / 15 | 28.00% → 28.00% |
| original-sample | 30 / 0 / 0 | 30 / 0 / 0 | 100.00% → 100.00% |
| ors-2025 | 20 / 1 / 12 | 20 / 1 / 12 | 75.47% → 75.47% |
| pifa-2025 | 0 / 17 / 176 | 0 / 17 / 176 | 0.00% → 0.00% |
| soracom-2025 | 1 / 16 / 34 | 1 / 16 / 34 | 3.85% → 3.85% |
| spe-well-2025 | 0 / 2 / 17 | 0 / 2 / 17 | 0.00% → 0.00% |
| tceq-etfc-2025 | 512 / 0 / 0 | 512 / 0 / 0 | 100.00% → 100.00% |
| world-dental-2025 | 219 / 236 / 57 | 219 / 236 / 57 | 59.92% → 59.92% |

## 18개 개별 추적

| 정답 ID | 이전 단계 원인 | 복구 | 최종 IoU |
|---|---|:---:|---:|
| region-005 | 후보 미생성 | ☑ | 1.0000 |
| region-161 | 업체명 구획 오인 | ☑ | 1.0000 |
| region-178 | 업체명 구획 오인 | ☑ | 0.8689 |
| region-206 | 경계 확장·점유 충돌 | ☑ | 0.9655 |
| region-225 | 업체명 구획 오인 | ☑ | 0.9655 |
| region-289 | 후보 미생성 | ☑ | 1.0000 |
| region-291 | 후보 미생성 | ☑ | 1.0000 |
| region-300 | 후보 미생성 | ☑ | 0.9500 |
| region-304 | 후보 미생성 | ☑ | 1.0000 |
| region-311 | 후보 미생성 | ☑ | 0.9048 |
| region-313 | 후보 미생성 | ☑ | 0.9500 |
| region-317 | 후보 미생성 | ☐ | — |
| region-318 | 테두리 지지율 | ☑ | 0.8571 |
| region-322 | 후보 미생성 | ☑ | 0.9487 |
| region-386 | 사다리꼴 | ☑ | 0.9569 |
| region-387 | 사다리꼴 | ☑ | 0.9464 |
| region-388 | 사다리꼴 | ☑ | 0.9493 |
| region-425 | 번호 행 | ☑ | 0.8957 |

region-317의 5H324 번호는 보이지만 회사명이 왼쪽 아래 모서리와 5H321과의 공유 경계를 가린다. 이웃 셀로 후보는 제안되었으나 원본 모서리 검사를 통과하지 못했다. 실제 부스로 확인했으며 FN으로 유지한다. 모서리 조건을 전체적으로 완화하면 문자·치수선으로 만든 가짜 상자를 허용할 수 있어 이번 변경에서는 채택하지 않았다.

## 검증과 남은 작업

- Python **242개**, Node **6개** 통과. 두 해상도, 이웃 셀·사다리꼴 보존, 빈 면·회색 면·열린 변·번호 부재, 기존 원본 기준 부족, 비정렬 회사명 크기, 얇은 구획·진한 문자 구별, 점유 보호, 반복 적용·진단 불변성을 검사했다.
- CEATEC 전체 파이프라인의 새 단계 꺼짐은 기준선 **전체 JSON**, 켜짐은 정식 평가 **전체 JSON**과 각각 일치했다. 실제 새 단계 직전 입력을 저장해 28개 추적에 사용했다.
- 기존 **5,023개** 부스 JSON·ID·원본 점유 픽셀·홀 정보와 양쪽 IoU 대응·개별 IoU를 보존했다. CEATEC 외 정상 28개 전체 JSON과 cfDNA를 포함한 나머지 29개 지표가 같다.
- 신규 17개와 잔여 v3 FN 11개의 원본·전후 패널을 전수 확인했다. 이번 작업 담당자의 검수이며 독립 검수 완료로 표시하지 않는다. 원본 PDF·렌더·미리보기·outputs는 커밋하지 않는다.
- 기존 보고서·정답·재현 스크립트의 고정 해시와 v7 정답 커밋을 검사했다. 시설명 모델 해시·CPU 실행 및 기존 라운지 2건 제외도 유지했다.

| 작업 | 완료 |
|---|:---:|
| 정답 후보 10개 원본 재검수·별도 v7 보존 | ☑ |
| 실제 부스 18개 원인 분석과 17개 복구 | ☑ |
| 동일 v3 개발 30개 전체 재평가·전후 기록 | ☑ |
| 새 17개·남은 11개 원본 대조·회귀 검증 | ☑ |
| 5H324 실제 누락 1개와 기존 FP 26개 후속 개선 | ☐ |
| 독립 검수·별도 평가용 30개 검증·CEATEC 전체 변형 평가 | ☐ |

## 산출물과 재현

[원채점 v1](../data/evaluations/development-ceatec-final-2026-12-08.json), [동일 v3 전후 비교](../data/evaluations/development-ceatec-final-comparison-2026-12-08.json), [전체 잔여 오류](../data/evaluations/development-ceatec-final-errors-2026-12-08.json), [28개 단계 추적](../data/evaluations/development-ceatec-final-trace-2026-12-08.json), [원본 대조 기록](../data/evaluations/development-ceatec-final-visual-review-2026-12-08.json), [검증 JSON](../data/evaluations/development-ceatec-final-validation-2026-12-08.json)을 보존한다.

```powershell
outputs/final-runtime/Scripts/python.exe -X utf8 -m unittest discover -s tests -v
node --test tests/test_editor.cjs
outputs/final-runtime/Scripts/python.exe -X utf8 scripts/evaluate_development.py --output-dir outputs/development-ceatec-final-2026-12-08 --workers 2 --timeout 90 --date 2026-12-08
```

생성된 report.json은 원채점 v1이다. 고정 보고서는 덮어쓰지 말고 재실행 시 다른 출력 이름을 사용한다. 같은 v3 비교·추적은 아래 스크립트의 CLI를 사용한다. 시각 검수 기록은 생성된 패널을 직접 확인한 뒤만 작성한다.

```powershell
outputs/final-runtime/Scripts/python.exe -X utf8 scripts/experiments/ceatec_final_ablation.py --report data/evaluations/development-ceatec-final-2026-12-08.json --run-dir outputs/development-ceatec-final-2026-12-08 --output data/evaluations/development-ceatec-final-comparison-2026-12-08.json
outputs/final-runtime/Scripts/python.exe -X utf8 scripts/analyze_remaining_errors.py --report data/evaluations/development-ceatec-final-2026-12-08.json --run-dir outputs/development-ceatec-final-2026-12-08 --output data/evaluations/development-ceatec-final-errors-2026-12-08.json --preview-dir outputs/ceatec-final-errors-2026-12-08 --preview-map ceatec-2025 --date 2026-12-08
outputs/final-runtime/Scripts/python.exe -X utf8 scripts/experiments/ceatec_final_trace.py --comparison data/evaluations/development-ceatec-final-comparison-2026-12-08.json --errors data/evaluations/development-ceatec-final-errors-2026-12-08.json --run-dir outputs/development-ceatec-final-2026-12-08 --output data/evaluations/development-ceatec-final-trace-2026-12-08.json
outputs/final-runtime/Scripts/python.exe -X utf8 scripts/render_ceatec_final_review.py
```

검수 패널을 확인하고 Python·Node 로그를 저장한 후 다음 무결성 검사를 실행한다.

```powershell
outputs/final-runtime/Scripts/python.exe -X utf8 scripts/experiments/validate_ceatec_final.py --report data/evaluations/development-ceatec-final-2026-12-08.json --run-dir outputs/development-ceatec-final-2026-12-08 --comparison data/evaluations/development-ceatec-final-comparison-2026-12-08.json --trace data/evaluations/development-ceatec-final-trace-2026-12-08.json --visual-review data/evaluations/development-ceatec-final-visual-review-2026-12-08.json --python-log outputs/ceatec-final-work-2026-12-08/python-tests.txt --node-log outputs/ceatec-final-work-2026-12-08/node-tests.txt --output data/evaluations/development-ceatec-final-validation-2026-12-08.json
```
