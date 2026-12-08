# CEATEC 마지막 실제 누락과 비부스 오검출 개선

평가 기록일: 2026-12-08. 기준선 `90a2936`에서 남은 실제 부스 **5H324 1개**와 v3 오검출 **26개**를 전수 분석했다. 회사명이 공유 경계를 가린 5H324를 복구하고, 바로 아래 5H321의 윗변을 2픽셀 조정했다. 제목·가구·시설·범례 **25개를 제외**하고 실제 부스 **4H001 파빌리온은 유지**한다.

같은 v3 CEATEC는 **TP/FP/FN 432/26/11 → 433/1/10**, F1 **95.89% → 98.75%**다. 개발 30개 전체는 **4,424/616/754 → 4,425/591/753**, 평균·합산 F1은 **66.27%·86.59% → 66.36%·86.82%**다. 최종 실행은 성공 29·기존 cfDNA 실패 1·시간 초과 0이며, 실패 지도도 FN 12개로 포함했다.

주 평가는 기존 **v3·개발 30개·정답 5,178개**를 그대로 사용한다. v3에는 이전에 비전시 면으로 확인한 10개가 정답에 남아 있고, 실제 4H001은 빠져 있다. 이 10개 FN과 1개 FP를 임의로 지우지 않는다. 정답은 이번 작업에서 수정하지 않았으며, 이전 [v7 재검수](ceatec-nonbooth-review.md)는 참고 채점으로 분리한다. 별도 평가용 30개·독립 검수는 미실행이다.

## 5H324와 5H321의 공유 경계

5H324(region-317)의 번호는 있지만 업체명이 왼쪽 아래 모서리와 아래 부스의 공유 경계를 가린다. 기존 이웃 후보는 `(817,1325,20,18)` 부근에서 모서리 검사에 탈락했다. 이미 복구된 아래 5H321(region-318)의 윗변은 원본보다 2픽셀 위에 있었다. 모서리만 완화하면 잘못 정렬된 후보나 겹침이 생기므로 두 영역의 관계를 함께 확인한다.

새 `cad_occluded_frames.py`는 원본에서 번호 CAD 관례가 확인된 외곽선 6개 이상과 기존 직사각형 배치를 사용한다. 바로 옆 열의 연속한 두 행에서 원본 상단 선이 실제로 보이는지 확인한 다음 한 셀을 제안한다. 추가 셀의 상단·양 측면 선, 모서리의 위쪽 부분, 번호 형태, 흰 내부, 가려진 경계를 가로지르는 진한 인쇄 근거를 요구한다. 인접 부스의 침범은 글자 크기에 비례한 작은 범위만 허용하고, 다른 부스의 내부 점유는 보호한다.

새 셀은 원본 좌표 `[816,1325,19,19]`, 아래 부스는 `[816,1344,19,18]`로 맞춘다. 이 좌표는 실행 후 진단값이며 운영 코드의 조건이 아니다. 새 후보는 다음 후보의 배치 근거로 사용하지 않는다. 홀 좌표·축척, 보존한 부스의 ID·설명은 유지하며 경계를 고친 5H321은 별도로 기록한다.

| 부스 | 이전 상태 / IoU | 개선 후 IoU |
|---|---:|---:|
| 5H324 · region-317 | 누락 | **1.0000** |
| 5H321 · region-318 | 0.8571 | **0.9474** |

## 기존 오검출 26개의 출처와 처리

아래 인덱스는 기준선 `90a2936`의 CEATEC 최종 예측을 0부터 센 값이다. 번호가 붙은 실제 부스를 제거하도록 정답에 맞춘 필터를 만들지 않고, [공식 원본 PDF](https://www.ceatec.com/2025/download/ja/CEATEC_2025_floormap_venue.pdf)와 원본·전후 패널을 대조해 도형의 의미를 판정했다. 범례 24번은 별도의 큰 문맥에서 `Emergency exit` 표기를 확인했다. 17번의 세부 시설 용도는 확정하지 않고 반복 가구 기호라는 관찰만 사용한다.

| 출처 분류 | 기준선 FP 인덱스 | 수 | 결과 |
|---|---|---:|---|
| General Exhibits 제목 | 1, 9 | 2 | 제외 |
| Partners & Global Park 제목 조각 | 7, 8 | 2 | 제외 |
| AX Park·Next Generation Park 제목 | 12, 15 | 2 | 제외 |
| 벽 옆 책상·의자 반복 기호 | 0, 11 | 2 | 제외 |
| 특별초대 라운지의 가구 영역 | 3, 20, 22, 23 | 4 | 제외 |
| Working Lounge의 U/L자 가구 영역 | 5, 6, 13, 14, 16 | 5 | 제외 |
| 휴게소·Next Generation 영역·AX Park Stage의 가구 | 10, 17, 18 | 3 | 제외 |
| X자 시설 상자의 위·아래 삼각형 조각 | 2, 4, 19, 21 | 4 | 제외 |
| 3행 다국어 범례 안의 비상구 기호 | 24 | 1 | 제외 |
| 실제 4H001 파빌리온 | 318 | 1 | **유지**, v3 FP로 집계 |
| **합계** | 서로 중복 없는 전체 목록 | **26** | 비부스 25개 제외·실제 부스 1개 유지 |

`cad_diagram_filter.py`는 기존 도면 잡음 필터에서 호출된다. 원본에서 흰 CAD 부스의 번호 관례를 확인한 뒤에만 작동하며, 색만으로 제외하지 않는다.

- **제목:** 낮고 긴 색 띠에 정렬된 큰 글자들이 대부분의 폭을 차지하고, 위·아래 여백이 있으며 실제 부스의 중립색 테두리가 없는지 확인한다. 떨어진 제목 조각은 같은 색의 원본 연결 영역에서도 확인한다.
- **가구:** 검은 테두리를 가진 작은 채움 기호들이 같은 간격의 행·열이나 책상 양옆의 의자 형태로 반복되는지 확인한다. U/L자 영역의 반쪽 책상은 오목한 모양과 반복 배치가 함께 필요하다.
- **X자 시설:** 색 영역 전체에 두 대각선이 실제로 이어지는지 확인한다. 삼각형 조각 하나만 보고 판단하지 않는다.
- **범례:** 작은 비정형 아이콘 주위에 같은 크기의 칸이 3행 이상 정렬되고, 각 행의 이웃 칸에 두 줄의 문자가 있는 표 구조를 요구한다.

운영 코드에는 행사명·정답 좌표·부스 번호 값·일본어 시설명 목록을 넣지 않았다. 원본 PDF 텍스트와 수동 분류는 사후 검수용이며 추출 입력이 아니다. 규칙과 임계값을 이 개발 자료에서 조정했으므로, 미사용 지도에 대한 일반화 검증으로 해석하지 않는다.

## 실행 기준과 동일 v3 전후 비교

- 기준선: `90a2936`, `development-ceatec-final-2026-12-08.json`. 최종 실행도 HEAD `90a2936`에 이번 수정을 적용한 상태였으며, 실제로 실행한 소스 23개 파일의 SHA-256은 새 평가 보고서에 기록했다. 커밋 전 스테이징 소스와 이 해시를 대조한다.
- 입력: 고정 매니페스트의 전체 이미지. CEATEC 4000×2828, SHA-256 `e9127ffcd16e37b3023f960f70f5b62f1e11f7b9f97e1a457bc231d7c3cd3431`.
- 정답 v3 index: `data/annotations/revisions/2026-12-03-pending-review/index.json`, SHA-256 `cb745a9fbc8d813ac2dfae57cda102b2bbc3c00fd516421e839623788a6318c1`. CEATEC 정답 443개, SHA-256 `8e513bd590783e33ed6bedb107565e871439ff6f14741395d98678321d6b3991`.
- 자동 축척·auto 분할·단위 3m·IoU 0.5/0.85·지도당 90초·worker 2. 시설명 모델 해시와 ONNX Runtime 1.32.0 CPU는 기준선과 같다.
- 원채점 v1 보고서와 같은 v3 재채점 비교를 구분한다. 실패한 지도도 빈 예측으로 채점한다.

| 동일 v3 · IoU 0.85 | 이전 | 개선 후 |
|---|---:|---:|
| CEATEC TP / FP / FN | 432 / 26 / 11 | **433 / 1 / 10** |
| 개발 30개 TP / FP / FN | 4,424 / 616 / 754 | **4,425 / 591 / 753** |
| 개발 30개 평균 / 합산 F1 | 66.27% / 86.59% | **66.36% / 86.82%** |
| 외부 개발 29개 TP / FP / FN | 4,394 / 616 / 754 | **4,395 / 591 / 753** |
| 외부 개발 29개 평균 / 합산 F1 | 65.10% / 86.51% | **65.20% / 86.74%** |
| 전체 예측 / 정답 | 5,040 / 5,178 | 5,016 / 5,178 |
| 겹침 픽셀 / 이미지 이탈 | 16,994 / 0 | 16,994 / 0 |
| 엄격 통과 지도 | 3 / 30 | 3 / 30 |

IoU 0.5 전체는 **4,498 / 542 / 680 → 4,499 / 517 / 679**, 평균·합산 F1은 **68.39%·88.04% → 68.49%·88.27%**다.

### 정답 revision을 분리한 CEATEC 참고 채점

| CEATEC 정답 기준 | 이전 TP / FP / FN | 같은 기준의 최종 TP / FP / FN |
|---|---:|---:|
| 주 평가 v3 · 443개 | 432 / 26 / 11 | **433 / 1 / 10** |
| 참고 v6 · 444개 | 433 / 25 / 11 | **434 / 0 / 10** |
| 참고 v7 · 434개 | 433 / 25 / 1 | **434 / 0 / 0** |

v7에서는 CEATEC 단독으로 모든 정답이 IoU 0.85 이상 대응하고 FP·FN·겹침·이미지 이탈이 0이다. 이는 이미 재검수한 정답으로 본 개발 지도 한 장의 결과다. 주 평가 v3의 전체 엄격 통과 수를 올리거나 별도 평가용 검증 결과로 사용하지 않는다. v3 잔여 FN은 region-008·011·012·044·231·376·377·378·379·416이며, FP는 유지한 4H001이다.

### 첫 실행의 시간 초과와 재실행

첫 전체 실행은 World Dental이 90초를 넘어 기각했다. 이 지도는 빈 예측으로 채점했고, 성공한 단독 재실행 결과로 실패 행을 대체하지 않았다. 단독 진단에서 전체 추출 약 89.15초, 새 공유 경계 단계 약 0.30초였고 결과 JSON은 기준선과 같았다. 저장된 최종 후보에 새 도형 필터만 적용하면 약 0.10초였으며 제거는 없었다. 이 진단은 정식 평가를 대체하지 않는다.

기존 `_artwork`는 마지막에 원본 색 잉크가 이미지 가장자리에 닿아야 페이지 장식으로 판정한다. 이제 그 필수 조건을 먼저 검사해, 해당 색이 가장자리에 전혀 없으면 전체 이미지 팽창·연결 성분 분석을 생략한다. 판정 조건·출력 형상은 바꾸지 않았다. 동일 World Dental 후보에서 최적화 유무를 비교하는 별도 스크립트와 네 방향 가장자리 검사를 보존했다.

최적화 후 재실행은 5개 완료 시점에 중단했다. 추가 합성 점검에서 이미지 가장자리의 제목 후보 확장으로 빈 crop이 만들어지는 경우를 확인했기 때문이다. 원본 범위 검사를 추가하고 Python 258개 검사를 통과한 뒤 전체 30개를 다시 실행했다. 중단 실행은 5개 행과 중단 사유를 보존하며 30개 평가 결과로 집계하지 않는다.

| 실행 | 완료 지도 / 상태 | 같은 v3 전체 TP / FP / FN | 시간 |
|---|---|---:|---|
| 첫 전체 실행 · 기각/보존 | 30개: 성공 28·cfDNA 실패 1·World Dental 시간 초과 1 | 4,206 / 355 / 972 | World Dental 90.062초 |
| 중단 실행 · 보존 | 5개 완료 후 중단 | 전체 집계 안 함 | 최종 소스와 다름 |
| 최종 전체 실행 | 30개: 성공 29·cfDNA 실패 1·시간 초과 0 | **4,425 / 591 / 753** | World Dental **80.312초**, 최장 CEATEC **84.976초** |

첫 전체 실행의 평균·합산 F1은 **64.37%·86.37%**다. 시간 초과로 455개 예측이 사라져 겹침·FP가 줄어든 값도 성공적인 정확도 개선으로 해석하지 않는다. 최종 실행에서는 World Dental의 원래 **219/236/57**을 유지했다. 90초 제한에 대한 여유는 여전히 작으므로 안정적인 실행 시간 확보는 남은 작업이다.

| 같은 저장 후보의 장식 필터 비교 | 최적화 전 | 최적화 후 |
|---|---:|---:|
| World Dental 필터 시간 | 17.185초 | 6.407초 |
| 제거 대상 | 0 | 0 |

위 시간은 각 조건 한 번의 순차 측정이며 분리 재현 작업이 함께 실행되는 환경이었다. 반복 벤치마크나 알고리즘 단독 실행 시간 보장이 아니다. 최종 30개 시간은 별도 전체 추출·내보내기 실행에서 측정했다.

### 개발 30개 상세

| 지도 | 이전 TP / FP / FN | 개선 후 TP / FP / FN | F1 이전 → 이후 |
|---|---:|---:|---:|
| afsa-2025 | 14 / 0 / 30 | 14 / 0 / 30 | 48.28% → 48.28% |
| ai-summit-seoul-2025 | 72 / 2 / 0 | 72 / 2 / 0 | 98.63% → 98.63% |
| asset-performance-2025 | 14 / 22 / 14 | 14 / 22 / 14 | 43.75% → 43.75% |
| bath-book-2025 | 70 / 0 / 20 | 70 / 0 / 20 | 87.50% → 87.50% |
| buildex-2024 | 284 / 14 / 3 | 284 / 14 / 3 | 97.09% → 97.09% |
| ceatec-2025 | 432 / 26 / 11 | 433 / 1 / 10 | 95.89% → 98.75% |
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

### 두 기능의 분리 검증

5H324 복구와 비부스 제외를 각각 켜고 끈 네 조합으로 CEATEC 전체 추출 과정을 재실행한다. 초기 색상 후보만 캐시하고 이후 모든 단계는 실행한다. `00`은 기준선 전체 JSON, `11`은 최종 정식 평가 전체 JSON과 비교한다. `10`과 `01`은 두 기능의 개별 효과를 측정한다.

| 공유 경계 복구 | 비부스 필터 | CEATEC TP / FP / FN | 추출·JSON 직렬화 시간 |
|:---:|:---:|---:|---:|
| 꺼짐 | 꺼짐 | 432 / 26 / 11 | 60.744초 |
| 켜짐 | 꺼짐 | 433 / 26 / 10 | 62.708초 |
| 꺼짐 | 켜짐 | 432 / 1 / 11 | 60.291초 |
| 켜짐 | 켜짐 | 433 / 1 / 10 | 61.862초 |

각 조건은 한 번 실행했다. 초기 후보 캐시·동시 분석 작업·실행 환경 때문에 위 시간은 정식 90초 제한의 전체 CLI 시간과 직접 비교하지 않는다. 두 기능의 효과를 분리한 정확도 검증이며 반복 성능 실험은 아니다.

## 검증 범위와 남은 작업

- Python **258개**, Node **6개** 통과. 가려진 경계의 원본·번호·배치 근거, 기존 내부 점유·ID·반복 적용, 실제 색 부스 보호, 제목의 두 해상도, X자 두 대각선, 검은 테두리와 반복 가구, 3행 범례, 이미지 밖 제목 후보와 네 방향 원본 가장자리 접촉을 검사했다.
- 두 기능의 네 조합을 실행했고, 완전 비활성은 기준선 전체 JSON, 완전 활성은 최종 전체 JSON과 일치했다. 실제 공유 경계 단계 직전과 도면 필터 직전 입력을 해시와 함께 보관했다.
- 기존 **5,014개** 부스 JSON·ID·원본 점유 픽셀을 보존했다. 삭제 25개는 모두 기존 FP이며, 새 영역 1개는 5H324다. 변경한 기존 영역은 5H321 1개이고 IoU는 양쪽 기준에서 개선됐다. 다른 기존 대응의 개별 IoU는 같다.
- CEATEC 외 정상 28개는 전체 JSON이 같고, cfDNA를 포함한 나머지 29개 지표가 같다. IoU 0.5·0.85 기존 정답 대응 손실·새 FP·새 겹침은 0이며 최종 ID 중복도 없다. 홀 정보는 모두 같다.
- 변경된 두 경계·기존 FP 26개·잔여 v3 FN 10개·범례 문맥을 원본과 대조했다. 검수 패널의 해시와 개별 판정을 기록했으며 담당자 검수와 독립 검수를 구분했다.
- 기준선 소스를 Git `90a2936`에서 대조하고 기존 보고서·정답·재현 스크립트의 해시 불변을 확인했다. v7 정답과 출처 재검수는 `a7e129c`와 같다. 시설명 OCR 모델·CPU 실행 및 기존 라운지 2건 제외도 유지했다.
- 첫 전체 시간 초과 실행도 v3로 채점했고 중단 실행은 별도로 표시했다. 최종 30개는 수정 후 처음부터 실행했으며 실패 지도 행을 성공한 개별 실행으로 교체하지 않았다.

합성 제목 검사는 원래 크기와 2배 최근접 확대에서 통과했다. 탐색 중 1.5배 선형 확대에서는 먼저 번호 CAD 관례가 성립하지 않아 제목을 유지했다. 임의 배율·보간에 대한 강건성을 확인한 것은 아니며, CEATEC 전체의 축소·확대·밝기·JPEG 변형 검증은 남아 있다. 원본·합성 자료의 기존 회귀 검사와 외부 지도 전체 변형 검증을 구분한다.

| 작업 | 완료 |
|---|:---:|
| 5H324 원인 추적·공유 경계 복구와 5H321 경계 보정 | ☑ |
| 기존 FP 26개 출처 검수·비부스 25개 제외·4H001 유지 | ☑ |
| 고정 v3 개발 30개 전체 재실행·실패 포함 채점·전후 기록 | ☑ |
| 두 기능 4조건 재현·기존 대응·겹침·ID 검증 | ☑ |
| 코드·회귀 검사·평가 기록을 같은 개선 단위로 커밋 | ☑ |
| 실행 시간 여유 및 CEATEC 전체 입력 변형 검증 | ☐ |
| 독립 정답 검수·프로토콜 고정 후 별도 평가용 30개 검증 | ☐ |
| World Dental·PIFA 등 다른 지도 잔여 오류와 cfDNA 실패 개선 | ☐ |

## 기록과 재현

- [최종 원채점 v1 보고서](../data/evaluations/development-ceatec-cleanup-2026-12-08.json), [동일 v3 비교·4조건 재현](../data/evaluations/development-ceatec-cleanup-comparison-2026-12-08.json)
- [전체 FP/FN 기하 분석](../data/evaluations/development-ceatec-cleanup-errors-2026-12-08.json), [5H324·기존 FP 26개 원인 추적](../data/evaluations/development-ceatec-cleanup-diagnosis-2026-12-08.json)
- [원본 시각 검수](../data/evaluations/development-ceatec-cleanup-visual-review-2026-12-08.json), [종합 검증·별도 v6/v7 채점](../data/evaluations/development-ceatec-cleanup-validation-2026-12-08.json)
- [첫 전체 시간 초과 실행](../data/evaluations/development-ceatec-cleanup-attempt1-2026-12-08.json), [중단 실행](../data/evaluations/development-ceatec-cleanup-interrupted-2026-12-08.json), [첫 실행 v3 재채점과 중단 사유](../data/evaluations/development-ceatec-cleanup-attempts-2026-12-08.json)
- [장식 필터 시간·판정 동일성](../data/evaluations/development-ceatec-cleanup-runtime-2026-12-08.json)

아래는 실제 최종 실행 경로다. 재실행할 때는 새 출력 디렉터리와 새 보고서 이름을 사용해 이 기록을 덮어쓰지 않는다. 비교 스크립트의 기준선은 `90a2936`의 저장된 출력이다. 시설명 OCR 모델도 기존과 같은 해시로 준비한다.

```powershell
$python = 'outputs/final-runtime/Scripts/python.exe'
& $python -X utf8 -m unittest discover -s tests -v
node --test tests/test_editor.cjs

& $python -X utf8 scripts/evaluate_development.py --output-dir outputs/development-ceatec-cleanup-final-2026-12-08 --workers 2 --timeout 90 --date 2026-12-08
# 위 실행의 report.json을 최종 원채점 보고서로 복사한 뒤 아래 명령 실행
$report = 'data/evaluations/development-ceatec-cleanup-2026-12-08.json'
$run = 'outputs/development-ceatec-cleanup-final-2026-12-08'
$comparison = 'data/evaluations/development-ceatec-cleanup-comparison-2026-12-08.json'
$errors = 'data/evaluations/development-ceatec-cleanup-errors-2026-12-08.json'
$diagnosis = 'data/evaluations/development-ceatec-cleanup-diagnosis-2026-12-08.json'
& $python -X utf8 scripts/experiments/ceatec_cleanup_ablation.py --report $report --run-dir $run --output $comparison
& $python -X utf8 scripts/analyze_remaining_errors.py --report $report --run-dir $run --output $errors --preview-dir outputs/ceatec-cleanup-errors-2026-12-08 --preview-map ceatec-2025 --date 2026-12-08
& $python -X utf8 scripts/experiments/ceatec_cleanup_diagnosis.py --comparison $comparison --errors $errors --run-dir $run --output $diagnosis
& $python -X utf8 scripts/render_ceatec_cleanup_review.py --comparison $comparison --run-dir $run
& $python -X utf8 scripts/experiments/ceatec_cleanup_runtime.py --output data/evaluations/development-ceatec-cleanup-runtime-2026-12-08.json
& $python -X utf8 scripts/experiments/ceatec_cleanup_attempts.py --output data/evaluations/development-ceatec-cleanup-attempts-2026-12-08.json

# 패널 직접 검수 후 작성한 visual-review JSON과 실제 테스트 로그를 사용
& $python -X utf8 scripts/experiments/validate_ceatec_cleanup.py --report $report --run-dir $run --comparison $comparison --diagnosis $diagnosis --visual-review data/evaluations/development-ceatec-cleanup-visual-review-2026-12-08.json --runtime data/evaluations/development-ceatec-cleanup-runtime-2026-12-08.json --attempt-review data/evaluations/development-ceatec-cleanup-attempts-2026-12-08.json --python-log outputs/ceatec-cleanup-work-2026-12-08/python-tests-verified.txt --node-log outputs/ceatec-cleanup-work-2026-12-08/node-tests-verified.txt --output data/evaluations/development-ceatec-cleanup-validation-2026-12-08.json
```

시각 검수 스크립트는 패널만 만든다. 담당자가 원본을 직접 확인한 뒤 별도 검수 JSON에 판정을 기록했으며 독립 검수로 표시하지 않았다. 원본 PDF·렌더·미리보기·`outputs/`·캐시를 커밋하지 않는다. 별도 평가용 자료를 일반 회귀 검사에 섞지 않는다.
