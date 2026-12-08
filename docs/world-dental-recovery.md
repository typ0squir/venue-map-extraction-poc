# World Dental 경계·분할 누락과 관련 오검출 개선

2026-12-08 · IMP-03·04·05·06 · 기준 커밋 `f075b44` → 이번 작업 커밋.

## 원인과 수정

기존 World Dental의 v3 누락 57개는 기하 분류상 경계 오류 34개와 분할 23개였다. 원본을 확인하면 작은 B/C 부스 33개와 큰 A/D·무번호 부스 24개다. 큰 `3D`도 경계 오류 34개에 포함되므로 두 분류를 혼동하지 않는다.

| 원본 구조 | 건수 | 기존 문제 | 개선 |
|---|---:|---|---|
| 작은 B/C 부스 | 33 | 큰 숫자가 연한 채움색을 나누고, 색 영역이 검은 실제 테두리보다 안쪽에 남음 | 정상적인 연한색 부스의 반복 크기를 원본에서 추정하고, 네 변의 실제 어두운 선을 확인해 경계를 보정 |
| 큰 A/D·무번호 부스 | 24 | 노란 번호판, 회사명 패널, 보조 격자를 각각 별도 부스로 취급 | 색 영역·번호판·외곽선·기존 점유 영역이 함께 뒷받침하는 경우 조각을 하나의 부스로 합침 |

자동 모드는 보조 격자를 약 24.5픽셀 단위로 판단했다. 기존 모드 전체를 바꾸는 실험은 느려져 완료 전에 중단했다. 최종 구현은 기존 추출 뒤의 국소 보정이며, 행사명·부스 번호 값·정답 좌표를 추출 입력으로 사용하지 않는다.

`colored_frame_reconciliation.py`는 원본의 반복된 연한색 사각형 6개 이상으로 도면 규칙과 축척을 확인한다. 작은 부스는 네 변의 어두운 선, 반복 크기, 내부 채움과 빈 공간을 검사한다. 큰 부스는 원본에서 추출한 고채도 색상, 문자 성분이 있는 번호판, 외곽선과 기존 후보 점유를 사용한다. 가는 지시선과 글자 획을 먼저 제거한 뒤 채움색의 틈을 연결한다. 같은 색이라도 전체를 가로지르는 어두운 실제 경계가 있으면 나눈다.

번호판이나 회사명 패널만으로 새 부스를 만들지 않는다. 이미 검출된 후보가 영역을 충분히 덮어야 하며, 다른 부스 점유와 큰 충돌이 있으면 거부한다. 내부 빈 공간과 L자 오목부를 보존한다. 기존 부스 ID 중 하나를 유지하고 합쳐진 부스의 진단 인덱스를 다시 연결한다. 자동 모드에만 적용한다.

다음 정답 단위는 기존 v3를 그대로 유지했다.

- `8A–10A` Colgate와 `11A–12A` Sensodyne은 각각 연속된 한 부스다.
- `2A`의 오른쪽 아래 돌출 영역은 포함하고, 오른쪽 위 빈 공간은 채우지 않는다.
- `13A`의 Dabur 패널은 부스 안을 가리므로 복원한다. `14A` 아래 회사명 패널은 부스 외부여서 확장 근거로 쓰지 않는다.
- `1A`와 남쪽 무번호 빨간 부스는 같은 색으로 붙어 있어도 실제 경계를 기준으로 분리한다.
- 음식 구역·좌석·건물 부속물·접수 영역은 기존 정답에 포함되지 않는다. 남은 `outside_reference` 판정은 기하 분류이며, 그 자체가 비부스 의미 검수를 대신하지 않는다.

## 고정된 평가 조건

- 개발용 전체 30개, 원본 전체 이미지, `partition_mode=auto`, 자동 축척, 단위 길이 3m, 지도별 제한 90초, 작업자 2개.
- 최대 대응 수를 우선하는 일대일 매칭, IoU 0.5와 0.85. 추출 실패도 빈 예측으로 채점한다.
- 주 정답은 `data/annotations/revisions/2026-12-03-pending-review/index.json`의 v3다. 인덱스 SHA-256: `cb745a9fbc8d813ac2dfae57cda102b2bbc3c00fd516421e839623788a6318c1`.
- 비교 전 보고서: `data/evaluations/development-ceatec-cleanup-2026-12-08.json`; 예측: `outputs/development-ceatec-cleanup-final-2026-12-08/`.
- World Dental 원본 PDF: 수집 매니페스트의 [ExhibitionLayout-2025.pdf](https://wds.org.in/pdf/WDS/ExhibitionLayout-2025.pdf), SHA-256 `3538eb3bd0381d15704594b4ba0905dec56895434da60df28bad7fcaad309fe6`.
- 평가 입력은 기존 4000×2673 렌더 `data/external/rendered/world-dental-2025-p01.png`, SHA-256 `9fe3415f02b801b74d4bd4918a98ca70a489fb68e97b611b673c3c17ca0d6d79`.
- World Dental 정답 276개, SHA-256 `6533d9f1390b68ca95842232cac86e4c1760befe79ce5de6755445116927f6ca`. 이번 작업에서 정답은 수정하지 않았다.
- 원채점 보고서는 v1 주석으로 저장되며, 아래 주 결과와 비교 JSON은 같은 v3로 재채점한다. 참고 v7이나 별도 평가용 30개를 섞지 않는다.

## 검증과 한계

원본 기준 경계/조각 통합, 번호판, 내부·외부 회사명 패널, 빈 공간, L자 모양, 별도 부스 경계, 기존 점유 보호, 축척·색상 변형, ID·진단 보존과 재적용 안정성을 검사한다. 전체 지도 결과와 함께 기능 두 가지를 각각 켜고 끄는 네 조건도 재실행한다. 두 기능을 끈 전체 JSON은 이전 예측과, 모두 켠 JSON은 최종 예측과 비교한다.

개발용 결과의 개선이며 독립적인 일반화 검증은 아니다. 이번 원본 검수자는 구현 에이전트이며 독립 검수는 아니다. 임계값은 개발용 지도로 조정했다. 별도 평가용 30개 주석·고정 프로토콜 평가, 독립 검수, 전체 실제 지도 입력 변형과 실행 시간 여유 검증은 남아 있다. 원본·렌더·미리보기·임시 출력은 커밋하지 않는다.


## 동일 v3 전후 결과

| 범위 / 지표 | 이전 | 이후 |
|---|---:|---:|
| World Dental TP / FP / FN (IoU 0.85) | 219 / 236 / 57 | **276 / 111 / 0** |
| World Dental F1 | 59.92% | **83.26%** |
| World Dental TP / FP / FN (IoU 0.5) | 259 / 196 / 17 | 276 / 111 / 0 |
| World Dental 예측 수 | 455 | 387 |
| World Dental 겹침 픽셀 | 5,933 | 454 |
| 개발 30개 TP / FP / FN (IoU 0.85) | 4,425 / 591 / 753 | **4,482 / 466 / 696** |
| 개발 30개 평균 / 합산 F1 (IoU 0.85) | 66.36% / 86.82% | **67.14% / 88.52%** |
| 외부 개발 29개 평균 / 합산 F1 (IoU 0.85) | 65.20% / 86.74% | 66.01% / 88.46% |
| 개발 30개 TP / FP / FN (IoU 0.5) | 4,499 / 517 / 679 | 4,516 / 432 / 662 |
| 개발 30개 평균 / 합산 F1 (IoU 0.5) | 68.49% / 88.27% | 68.90% / 89.20% |
| 전체 겹침 픽셀 | 16,994 | 11,515 |
| 범위 밖 예측 / 엄격 지도 통과 | 0 / 3개 | 0 / 3개 |

평균은 지도별 F1의 산술평균이며, 합산은 모든 부스의 TP/FP/FN으로 계산한다. World Dental 1개만 개선되고 다른 29개의 전체 평가 지표는 같다. 기존 정답 대응 손실, 새 FP, 새 겹침은 모두 0이다. 기존 cfDNA 실패 1개와 그 정답 12개도 채점에 포함한다.

| 기존 World Dental FP 처리 | 건수 | 의미 |
|---|---:|---|
| 실제 부스의 경계·대표 조각을 보정해 TP로 전환 | 57 | 기존 ID 유지 |
| 같은 실제 부스에 속한 중복·부분 조각을 통합 | 68 | 별도 예측에서 제거하고 대표 부스에 통합 |
| 변하지 않은 FP | 111 | 전부 기존 `outside_reference`; 이번 작업에서 의미를 확정하거나 삭제하지 않음 |

기존 FP 기하 분류 중 `boundary_mismatch` 40개와 `contained_fragment` 85개가 해결됐다. 84개 부스 통합/보정 기록(작은 부스 60·큰 부스 24)을 남겼으며, 이 중 실제 점유 픽셀이 변한 것은 83개다. 하나는 중복 조각을 합치는 과정에서 좌표 표현만 바뀌고 점유 픽셀은 동일하다. 다른 부스 JSON 4,864개는 그대로이며, 성공 지도 중 World Dental 이외 28개는 전체 JSON까지 동일하다. 최종 ID는 모두 고유하고 홀 메타데이터는 유지한다.

`2A` IoU 0.8508, `13A` 0.8568, `3D` 0.8708 등은 0.85 기준을 통과했지만 정밀 경계의 여유가 작다. **FN 0은 정답 276개가 이 기준에서 대응됐다는 뜻이며, 완벽한 경계나 FP 0을 뜻하지 않는다.** 남은 FP 111개와 겹침 454픽셀, 실제 입력 변형에 대한 안정성은 후속 항목이다.

### 개발용 30개 전체 (IoU 0.85)

| 지도 | 이전 TP / FP / FN | 이후 TP / FP / FN | 결과 |
|---|---:|---:|---|
| afsa-2025 | 14 / 0 / 30 | 14 / 0 / 30 | 동일 |
| ai-summit-seoul-2025 | 72 / 2 / 0 | 72 / 2 / 0 | 동일 |
| asset-performance-2025 | 14 / 22 / 14 | 14 / 22 / 14 | 동일 |
| bath-book-2025 | 70 / 0 / 20 | 70 / 0 / 20 | 동일 |
| buildex-2024 | 284 / 14 / 3 | 284 / 14 / 3 | 동일 |
| ceatec-2025 | 433 / 1 / 10 | 433 / 1 / 10 | 동일 |
| ces-unveiled-2025 | 56 / 15 / 0 | 56 / 15 / 0 | 동일 |
| cfdna-2025 | 0 / 0 / 12 | 0 / 0 / 12 | 기존 추출 실패 유지 |
| crca-2024 | 0 / 26 / 124 | 0 / 26 / 124 | 동일 |
| ebme-2025 | 151 / 27 / 5 | 151 / 27 / 5 | 동일 |
| education-korea-2025 | 229 / 20 / 9 | 229 / 20 / 9 | 동일 |
| efttex-2025 | 99 / 14 / 22 | 99 / 14 / 22 | 동일 |
| fhca-2025 | 276 / 1 / 8 | 276 / 1 / 8 | 동일 |
| foodweek-2025 | 649 / 41 / 3 | 649 / 41 / 3 | 동일 |
| interbattery-europe-2025 | 104 / 12 / 43 | 104 / 12 / 43 | 동일 |
| k-edu-wave-2025 | 153 / 0 / 0 | 153 / 0 / 0 | 동일 |
| klibf-2025 | 18 / 24 / 8 | 18 / 24 / 8 | 동일 |
| korea-expo-2025 | 145 / 19 / 0 | 145 / 19 / 0 | 동일 |
| kpet-setec-2025 | 178 / 12 / 13 | 178 / 12 / 13 | 동일 |
| leadingage-2025 | 0 / 5 / 54 | 0 / 5 / 54 | 동일 |
| megazoo-2025 | 579 / 43 / 18 | 579 / 43 / 18 | 동일 |
| mwe-2025 | 112 / 0 / 46 | 112 / 0 / 46 | 동일 |
| nanotexnology-2025 | 7 / 21 / 15 | 7 / 21 / 15 | 동일 |
| original-sample | 30 / 0 / 0 | 30 / 0 / 0 | 동일 |
| ors-2025 | 20 / 1 / 12 | 20 / 1 / 12 | 동일 |
| pifa-2025 | 0 / 17 / 176 | 0 / 17 / 176 | 동일 |
| soracom-2025 | 1 / 16 / 34 | 1 / 16 / 34 | 동일 |
| spe-well-2025 | 0 / 2 / 17 | 0 / 2 / 17 | 동일 |
| tceq-etfc-2025 | 512 / 0 / 0 | 512 / 0 / 0 | 동일 |
| world-dental-2025 | 219 / 236 / 57 | 276 / 111 / 0 | 개선 |

### 기존 누락 57개 추적

이전 IoU는 해당 정답과 가장 많이 겹치는 단일 예측의 값이다. 이후는 일대일 매칭으로 확정된 예측의 IoU다. `region-*`는 기존 정답 ID이며 원본 인쇄 번호와 별개다.

| 정답 ID | 이전 기하 분류 | 이전 최대 IoU | 이후 IoU | 결과 |
|---|---|---:|---:|---|
| region-011 | 경계 | 0.8120 | 0.9870 | ☑ 복구 |
| region-012 | 경계 | 0.7556 | 0.9870 | ☑ 복구 |
| region-017 | 경계 | 0.5128 | 0.9870 | ☑ 복구 |
| region-018 | 경계 | 0.6112 | 0.9716 | ☑ 복구 |
| region-023 | 경계 | 0.7553 | 0.9615 | ☑ 복구 |
| region-024 | 경계 | 0.7997 | 0.9744 | ☑ 복구 |
| region-053 | 경계 | 0.7978 | 0.9615 | ☑ 복구 |
| region-054 | 경계 | 0.7978 | 0.9490 | ☑ 복구 |
| region-066 | 경계 | 0.6151 | 0.9740 | ☑ 복구 |
| region-073 | 경계 | 0.8113 | 0.9615 | ☑ 복구 |
| region-074 | 경계 | 0.8113 | 0.9740 | ☑ 복구 |
| region-109 | 경계 | 0.8352 | 1.0000 | ☑ 복구 |
| region-111 | 경계 | 0.8236 | 1.0000 | ☑ 복구 |
| region-113 | 경계 | 0.8004 | 1.0000 | ☑ 복구 |
| region-143 | 경계 | 0.7119 | 0.9677 | ☑ 복구 |
| region-161 | 경계 | 0.8037 | 0.9615 | ☑ 복구 |
| region-163 | 경계 | 0.7877 | 0.9615 | ☑ 복구 |
| region-165 | 경계 | 0.7877 | 0.9615 | ☑ 복구 |
| region-167 | 경계 | 0.7990 | 0.9615 | ☑ 복구 |
| region-186 | 경계 | 0.8099 | 0.9710 | ☑ 복구 |
| region-191 | 경계 | 0.6193 | 0.9615 | ☑ 복구 |
| region-192 | 경계 | 0.6112 | 0.9615 | ☑ 복구 |
| region-194 | 경계 | 0.6512 | 0.9870 | ☑ 복구 |
| region-199 | 경계 | 0.6193 | 0.9615 | ☑ 복구 |
| region-200 | 경계 | 0.6112 | 0.9615 | ☑ 복구 |
| region-205 | 경계 | 0.8314 | 0.9762 | ☑ 복구 |
| region-211 | 경계 | 0.8227 | 0.9615 | ☑ 복구 |
| region-212 | 경계 | 0.8120 | 0.9615 | ☑ 복구 |
| region-217 | 경계 | 0.8314 | 0.9665 | ☑ 복구 |
| region-223 | 경계 | 0.6193 | 0.9615 | ☑ 복구 |
| region-224 | 경계 | 0.6112 | 0.9615 | ☑ 복구 |
| region-233 | 경계 | 0.7997 | 0.9615 | ☑ 복구 |
| region-234 | 경계 | 0.7674 | 0.9742 | ☑ 복구 |
| 8A-9A-10A | 분할 | 0.3629 | 0.9760 | ☑ 복구 |
| 11A-12A | 분할 | 0.1126 | 0.9696 | ☑ 복구 |
| 13A | 분할 | 0.2508 | 0.8568 | ☑ 복구 |
| 14A | 분할 | 0.4702 | 0.9613 | ☑ 복구 |
| 16A | 분할 | 0.5331 | 0.9802 | ☑ 복구 |
| 15A | 분할 | 0.2854 | 0.9955 | ☑ 복구 |
| 7A | 분할 | 0.2854 | 0.9956 | ☑ 복구 |
| 17A | 분할 | 0.4969 | 0.9889 | ☑ 복구 |
| 18A | 분할 | 0.2276 | 0.9761 | ☑ 복구 |
| 1A | 분할 | 0.5602 | 0.9530 | ☑ 복구 |
| 3A | 분할 | 0.4346 | 0.9765 | ☑ 복구 |
| 2A | 분할 | 0.2215 | 0.8508 | ☑ 복구 |
| 4A | 분할 | 0.4244 | 0.9193 | ☑ 복구 |
| 5A | 분할 | 0.4324 | 0.9848 | ☑ 복구 |
| 6A | 분할 | 0.4015 | 0.9757 | ☑ 복구 |
| 19A | 분할 | 0.2639 | 0.9759 | ☑ 복구 |
| 20A | 분할 | 0.2867 | 0.9955 | ☑ 복구 |
| 21A | 분할 | 0.4293 | 0.9825 | ☑ 복구 |
| 22A | 분할 | 0.4324 | 0.9760 | ☑ 복구 |
| 2D | 분할 | 0.6501 | 0.8909 | ☑ 복구 |
| 3D | 경계 | 0.6759 | 0.8708 | ☑ 복구 |
| 4D | 분할 | 0.6703 | 0.9084 | ☑ 복구 |
| 1D | 분할 | 0.7657 | 0.9789 | ☑ 복구 |
| unlabelled-south-red | 분할 | 0.6602 | 0.9474 | ☑ 복구 |

## 기능별 분리 재현

| 연한색 경계 보정 | 번호판·채움 영역 통합 | World Dental TP / FP / FN |
|:---:|:---:|---:|
| 끔 | 끔 | 219 / 236 / 57 |
| 켬 | 끔 | 252 / 200 / 24 |
| 끔 | 켬 | 243 / 147 / 33 |
| 켬 | 켬 | 276 / 111 / 0 |

꺼짐/꺼짐은 기준 실행의 전체 JSON, 켬/켬은 최종 실행의 전체 JSON과 일치했다. 관측용 진단 수집 여부가 결과를 바꾸지 않으며, 최종 결과에 같은 보정을 다시 적용해도 전체 JSON은 같다.

## 재현·보존 기록

최종 전체 실행은 성공 29개·기존 cfDNA 실패 1개·시간 초과 0개다. World Dental 48.954초가 최장 실행이었다. 실행 시간은 당시 부하와 환경의 관측값으로, 이전 실행보다 알고리즘이 빨라졌다는 증거로 해석하지 않는다.

첫 전체 실행도 `development-world-dental-initial-2026-12-08.json`에 보존했다. 새 Python 파일의 줄바꿈을 저장소 규칙인 LF로 정규화한 뒤 최종 30개를 별도 디렉터리에서 다시 실행했다. 두 실행은 30개 지표와 성공 29개 예측 SHA-256이 모두 같다. 초기 소스는 최종 파일의 LF→CRLF 변환으로 바이트 단위 재구성해 해시를 검사한다. 실행 도중 소스를 바꾸거나 개별 성공 재시도로 실패를 대체하지 않았다.

최종 보고서의 `extractor_commit`은 실행 당시 HEAD인 `f075b44`이고, 실제 미커밋 구현은 `source_hashes` 24개로 식별한다. 변경된 추출 소스는 새 보정 모듈과 `extractor.py`뿐이다. 최종 커밋의 소스 바이트와 이 해시를 대조한다.

- [최종 원채점 실행](../data/evaluations/development-world-dental-2026-12-08.json)
- [동일 v3 전후·부스 대응·기능별 재현](../data/evaluations/development-world-dental-comparison-2026-12-08.json)
- [기존 누락 57개·FP 236개 원인/결과](../data/evaluations/development-world-dental-diagnosis-2026-12-08.json)
- [잔여 오류 기하 분석](../data/evaluations/development-world-dental-errors-2026-12-08.json)
- [변경 84개 원본 대조 기록](../data/evaluations/development-world-dental-visual-review-2026-12-08.json)
- [검사·해시·이력 무결성](../data/evaluations/development-world-dental-validation-2026-12-08.json)

평가 JSON은 의도적으로 버전 관리한다. 원본·렌더·예측 `outputs/`와 미리보기는 로컬 자료다. 다른 환경에서 이전 예측이 없으면 기준 커밋과 동일한 입력·OCR 환경으로 이전 실행부터 재생성해야 한다.

```powershell
$py = "outputs/final-runtime/Scripts/python.exe"
& $py -X utf8 -m unittest discover -s tests -v
node --test tests/test_editor.cjs
& $py -X utf8 scripts/evaluate_development.py --output-dir outputs/development-world-dental-final-2026-12-08 --workers 2 --timeout 90 --date 2026-12-08
# 위 실행 report.json을 최종 원채점 기록으로 보관한 뒤 비교한다.
& $py -X utf8 scripts/experiments/world_dental_ablation.py --report data/evaluations/development-world-dental-2026-12-08.json --run-dir outputs/development-world-dental-final-2026-12-08 --output data/evaluations/development-world-dental-comparison-2026-12-08.json
& $py -X utf8 scripts/analyze_remaining_errors.py --report data/evaluations/development-world-dental-2026-12-08.json --run-dir outputs/development-world-dental-final-2026-12-08 --output data/evaluations/development-world-dental-errors-2026-12-08.json --preview-dir outputs/world-dental-errors-2026-12-08 --preview-map world-dental-2025 --date 2026-12-08
& $py -X utf8 scripts/experiments/world_dental_diagnosis.py --comparison data/evaluations/development-world-dental-comparison-2026-12-08.json --errors data/evaluations/development-world-dental-errors-2026-12-08.json --run-dir outputs/development-world-dental-final-2026-12-08 --output data/evaluations/development-world-dental-diagnosis-2026-12-08.json
& $py -X utf8 scripts/render_world_dental_review.py --output-dir outputs/world-dental-regenerated-review
# 직접 검수한 visual-review 기록을 준비한 뒤 무결성 검사
& $py -X utf8 scripts/experiments/validate_world_dental.py --report data/evaluations/development-world-dental-2026-12-08.json --run-dir outputs/development-world-dental-final-2026-12-08 --comparison data/evaluations/development-world-dental-comparison-2026-12-08.json --diagnosis data/evaluations/development-world-dental-diagnosis-2026-12-08.json --visual-review data/evaluations/development-world-dental-visual-review-2026-12-08.json --python-log outputs/world-dental-work-2026-12-08/python-tests-final.log --node-log outputs/world-dental-work-2026-12-08/node-tests.log --output data/evaluations/development-world-dental-validation-2026-12-08.json
```

미리보기 생성은 검수 완료 판정을 만들지 않는다. 검수자가 원본을 직접 확인한 뒤 검수 기록과 함께 `validate_world_dental.py`에 전달한다. 네 조건 재현은 초기 색상 후보 생성만 캐시하고 추출 파이프라인을 다시 실행하며, 90초 제한을 적용한 정식 전체 평가와 구분한다.

| 이번 작업 완료 항목 | 확인 |
|---|:---:|
| 누락 57개 원본·원인 확인 및 동일 v3 개선 | ☑ |
| 관련 FP 125개 처리 내역과 잔여 111개 보존 | ☑ |
| 개발용 30개 전체 재평가·다른 지도 회귀 확인 | ☑ |
| Python 268개·Node 6개 검사 | ☑ |
| 전후 상세 Markdown·체크리스트·평가 JSON 보존 | ☑ |
| 별도 평가용 30개 평가·독립 검수 | ☐ |
| 실제 전체 지도 입력 변형·정밀 경계 검증 | ☐ |
