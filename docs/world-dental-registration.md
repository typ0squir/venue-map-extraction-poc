# World Dental 마지막 등록대 오검출 개선

작성일: 2026-12-10. 기준 커밋: `92e93e5`. 주 정답 v3 유지.

등록대 1개를 제외해 World Dental **TP/FP/FN 276/1/0 → 276/0/0**, F1 **99.82% → 100.00%**를 확인했다. 실제 부스 276개의 경계·ID·홀 정보와 정답은 바꾸지 않았다. 개발용 30개를 모두 다시 실행했으며 나머지 29개 지도 지표는 동일하다.

## 원본 분석

기준 예측 인덱스 **276**, ID **booth_420**, 원본 경계 약 **[1356, 2115, 870, 73]**인 긴 청록색 영역이다. 검은 테두리가 닫혀 있고 내부가 비어 있어 기하만으로는 긴 실제 부스와 구별할 수 없었다. 아래 `REGISTRATION` 라벨의 상단은 테두리에 가려져 있으며, 그 아래에는 긴 가로 프레임과 **둥근 의자 10개**가 일정 간격으로 연결된 데스크가 있다.

[출처 검수 기록](../data/evaluations/world-dental-registration-source-review-2026-12-10.json)에 원본 해시·기준 예측·직접 확인한 확대 이미지·판정 근거를 보존했다. 구현 에이전트의 직접 검수이며 독립 검수는 아니다. 고정 좌표는 이 출처 분석과 재현 실험에만 사용하며 생산 판별에는 넣지 않았다.

앞선 10조건 OCR 분석은 보존했다. 이번에는 채도 조건으로 사라지던 어두운 유색 획을 남기도록 **명도만으로** 글자를 추출해 4개 임계값을 비교했다. 최고 평균 OCR 신뢰도는 **0.6824**이며 기존 평균 ≥0.94·최소 문자 ≥0.8 기준의 완전한 `REGISTRATION` 판독은 여전히 0개다. 가려진 글자를 복원하거나 OCR 통과 기준을 낮추지 않았다.

## 구현과 보호 조건

새 `registration_counters.py`는 `auto` 모드에서 기존 시설·벽 조각 필터 이후 실행된다. 아래 근거가 **모두** 있을 때만 등록대로 제외한다.

1. 원본에서 확인된 연한색 부스가 12개 이상이며 전체 후보의 40% 이상인 도면이다. 확인된 부스와 앞서 복원된 부스는 보호한다.
2. 반복 부스 크기에 비해 길고, 검은 외곽선이 닫혀 있으며, 내부가 거의 균일한 고채도 채움색이다. 내부의 대비되는 번호·문자·다른 도형이 있으면 유지한다.
3. 아래 프레임에 실제로 가려진 글자 행이 있다. OpenCV의 이식 가능한 벡터 글꼴로 만든 일반 시설어 `REGISTRATION`의 하단 획과 비교한다. 관측한 유사도 **0.8033**, 기준 **0.78**이다. 이는 **부분 도형 유사도이며 OCR 확률이 아니다**. 행사명·부스 번호·정답 ID는 사용하지 않는다.
4. 라벨 바로 아래에 두 가로 레일과 규칙적인 좌석 행이 같은 데스크 프레임으로 이어져 있다. 둥근 좌석 빈 공간의 수·간격·크기·부모 윤곽선과 라벨 정렬을 함께 확인한다. 생산 조건은 좌석 6~30개이며, 이 원본에서는 10개다.

단순한 긴 사각형, 부분 문구, 의자 근접 중 어느 하나만으로 삭제하지 않는다. 남겨진 부스 JSON·홀 정보를 유지하고 진단 인덱스를 다시 연결한다. 분류 근거는 `registrationCounterRejections`에 저장한다. 새 외부 모델·폰트·의존성은 추가하지 않았다.

부분 글꼴 매칭은 지원 형태가 제한된 규칙이다. 보이지 않는 상단 문자를 구별한다고 주장하지 않으며, 비슷한 하단 획과 같은 데스크 배치를 가진 다른 시설·실제 부스는 독립 자료에서 추가 확인해야 한다.

## 동일 v3 평가 조건

- 개발용 **30개 전체**, 고정 전체 이미지, 자동 축척·자동 분할, 단위 길이 3m, 작업자 2개, 지도별 90초 제한. 실패 지도도 빈 예측으로 채점한다.
- 기준 보고서: `data/evaluations/development-world-dental-last-five-2026-12-09.json`; 기준 예측: `outputs/development-world-dental-last-five-2026-12-09/`.
- 이번 예측: `outputs/development-world-dental-registration-2026-12-10/`. 실행 당시 HEAD는 `92e93e5`이며 실제 구현은 **30개 소스 SHA-256**으로 식별한다. 소스 LF를 고정한 뒤 실행했다.
- v3 인덱스: `data/annotations/revisions/2026-12-03-pending-review/index.json`, SHA-256 `cb745a9fbc8d813ac2dfae57cda102b2bbc3c00fd516421e839623788a6318c1`.
- World Dental 입력 SHA-256 `9fe3415f02b801b74d4bd4918a98ca70a489fb68e97b611b673c3c17ca0d6d79`, 정답 SHA-256 `6533d9f1390b68ca95842232cac86e4c1760befe79ce5de6755445116927f6ca` 유지.
- 정답 World Dental 276개·개발 전체 5,178개 불변. 원채점 실행 기록은 v1이며, 아래 비교는 **동일 v3 재채점**이다. 참고 v7·별도 평가용 30개는 실행하거나 혼합하지 않았다.
- 기존 시설 OCR은 고정 모델 SHA-256 `e1075a67dba758ecfc7ebc78a10ae61c95ac8fb66a9c86fab5541e33f085cb7a`, ONNX Runtime 1.32.0 CPU로 실행했다. 새 등록대 필터는 이 OCR 판독값에 의존하지 않는다.

## 전후 결과

주 지표는 IoU 0.85다.

| 범위 | 이전 TP / FP / FN | 개선 TP / FP / FN | 평균 F1 전 → 후 | 합산 F1 전 → 후 |
|---|---:|---:|---:|---:|
| 개발용 전체 30개 | 4,482 / 356 / 696 | 4,482 / 355 / 696 | 67.69% → 67.70% | 89.50% → 89.51% |
| 외부 개발용 29개 | 4,452 / 356 / 696 | 4,452 / 355 / 696 | 66.58% → 66.59% | 89.43% → 89.44% |
| World Dental | 276 / 1 / 0 | 276 / 0 / 0 | 99.82% → 100.00% | 단일 지도 |

다른 29개 지도의 모든 지표와 성공 28개 전체 JSON이 동일하다. 남겨진 **4,837개 부스 JSON**과 점유 픽셀, IoU 0.5·0.85 기존 대응을 보존했다. 새 FP·기존 대응 손실·추가 겹침 0, 전체 겹침 **11,061→11,061픽셀**, World Dental **0→0픽셀**, 경계 밖 예측 0이다. 엄격 통과는 **3→4/30개**, 외부 지도는 **2→3/29개**다. 2A·13A 등 기존 부스 경계는 바뀌지 않았다.

| 지도 | 이전 TP / FP / FN | 개선 TP / FP / FN | F1 전 → 후 |
|---|---:|---:|---:|
| afsa-2025 | 14 / 0 / 30 | 14 / 0 / 30 | 48.28% → 48.28% |
| ai-summit-seoul-2025 | 72 / 2 / 0 | 72 / 2 / 0 | 98.63% → 98.63% |
| asset-performance-2025 | 14 / 22 / 14 | 14 / 22 / 14 | 43.75% → 43.75% |
| bath-book-2025 | 70 / 0 / 20 | 70 / 0 / 20 | 87.50% → 87.50% |
| buildex-2024 | 284 / 14 / 3 | 284 / 14 / 3 | 97.09% → 97.09% |
| ceatec-2025 | 433 / 1 / 10 | 433 / 1 / 10 | 98.75% → 98.75% |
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
| world-dental-2025 | 276 / 1 / 0 | 276 / 0 / 0 | 99.82% → 100.00% |

## 전체 파이프라인 재현과 변형 민감도

World Dental 전체 이미지에서 초기 색상 후보만 캐시하고 이후 파이프라인을 독립 실행했다. 새 필터를 끄면 **276/1/0**으로 기준 전체 JSON과 같고, 켜면 **276/0/0**으로 정식 평가 전체 JSON과 같다. 기준 최종 결과에 새 필터만 적용해도 정식 결과와 같으며 새 필터를 다시 적용해도 결과는 바뀌지 않는다.

아래는 **원본 전체 이미지와 기존 후보 좌표를 함께 변형해 새 필터만 실행한 민감도 검사**다. 상위 후보 생성·경계 복구까지 다시 실행한 검증은 아니다. 원본 포함 11조건 중 10조건에서 등록대를 제거했고 다른 후보 제거는 모두 0개다. **JPEG 품질 90에서는 등록대를 유지**하므로 압축 변형 대응을 완료로 표시하지 않는다.

| 조건 | 등록대 | 다른 후보 제거 |
|---|---|---:|
| `original` | 제거 | 0 |
| `translated` | 제거 | 0 |
| `area_0.8` | 제거 | 0 |
| `cubic_1.25` | 제거 | 0 |
| `cubic_1.5` | 제거 | 0 |
| `nearest_2` | 제거 | 0 |
| `hue_30` | 제거 | 0 |
| `hue_90` | 제거 | 0 |
| `brightness_0.9` | 제거 | 0 |
| `jpeg_95` | 제거 | 0 |
| `jpeg_90` | 유지 | 0 |

실제 원본에서 라벨을 지우거나 데스크를 지운 경우, 카운터 내부에 번호를 넣은 경우, 기존 확인 부스로 보호한 경우에는 모두 후보를 유지했다. 이 4개 반례는 입력을 의도적으로 변경한 필터 검사이며 새 정답 자료가 아니다.

## 검증과 남은 작업

Python **320개**, Node **6개** 통과. 새 합성 검사 9개는 근거 결합, 부분 근거만 있는 사례, 다른 문구 6종, 적은 좌석·독립 의자, 내부 번호·확인된 부스 보호, 연한색 부스 관례가 없는 도면, 열린 테두리, 라벨과 테두리의 실제 접촉, 생존 JSON·진단 인덱스·입력 불변·재적용을 검사한다.

전체 실행은 성공 **29개**, 기존 cfDNA 추출 실패 **1개**, 시간 초과 **0개**다. cfDNA 정답 12개도 FN에 포함했다. 이번 환경의 최대 실행 시간은 **65.189초**다. 실제 소스·입력·정답·모델·기존 평가 기록 해시를 검증했다.

World Dental의 현재 v3 오검출·누락은 0이다. 다른 지도에는 전체 FP 355·FN 696, PIFA FN 176·cfDNA 실패 등이 남아 있다. JPEG 90 등록대 미제거, 기존 경계 보정의 반복 적용 순서 의존성, 독립 검수·별도 평가용 30개·실제 전체 입력 변형 검증도 후속 과제다. 개발 자료에서 조정한 결과만으로 과적합이 해소됐다고 해석하지 않는다.

| 작업 항목 | 완료 |
|---|:---:|
| 등록대 원본·부분 라벨·데스크 10좌석 재검수 | ☑ |
| 결합 판별과 실제 부스 보호 조건 구현 | ☑ |
| 동일 v3 개발용 30개·켜짐/꺼짐 재현·보존 검사 | ☑ |
| Python 320개·Node 6개·전후 문서·체크리스트 | ☑ |
| 전체 추출 과정의 변형 검증·JPEG 90 개선 | ☐ |
| 별도 평가용 30개·독립 검수 | ☐ |

## 기록과 재현

- [전체 원채점 실행(v1)](../data/evaluations/development-world-dental-registration-2026-12-10.json)
- [동일 v3 전후·전체 부스 대응·켜짐/꺼짐 재현](../data/evaluations/development-world-dental-registration-comparison-2026-12-10.json)
- [전체 잔여 오류 기하 분석](../data/evaluations/development-world-dental-registration-errors-2026-12-10.json)
- [등록대 출처별 처리](../data/evaluations/development-world-dental-registration-diagnosis-2026-12-10.json)
- [검사·해시·기존 기록 무결성](../data/evaluations/development-world-dental-registration-validation-2026-12-10.json)

원본·렌더·미리보기·예측·로그·모델은 로컬에 보존하고 커밋하지 않는다. 평가 JSON·출처 검수·재현 스크립트를 코드·검사·문서와 같은 작업 단위로 커밋한다. 기준 예측이 없다면 `92e93e5`와 동일 입력·OCR 환경으로 먼저 생성한다. 증거 스크립트는 이미지·실험을 재생성하며 수동 검수 여부를 선언하지 않는다.

아래는 이번 실행 명령 기록이다. 재실행할 때는 새 출력 경로·보고서 이름을 사용해 기존 평가 기록을 보존한다.

```powershell
$py = "outputs/final-runtime/Scripts/python.exe"
& $py -X utf8 -m unittest discover -s tests -v
node --test tests/test_editor.cjs
& $py -X utf8 scripts/evaluate_development.py --output-dir outputs/development-world-dental-registration-2026-12-10 --workers 2 --timeout 90 --date 2026-12-10
Copy-Item outputs/development-world-dental-registration-2026-12-10/report.json data/evaluations/development-world-dental-registration-2026-12-10.json
& $py -X utf8 scripts/experiments/world_dental_registration_ablation.py --report data/evaluations/development-world-dental-registration-2026-12-10.json --run-dir outputs/development-world-dental-registration-2026-12-10 --output data/evaluations/development-world-dental-registration-comparison-2026-12-10.json
& $py -X utf8 scripts/analyze_remaining_errors.py --report data/evaluations/development-world-dental-registration-2026-12-10.json --run-dir outputs/development-world-dental-registration-2026-12-10 --output data/evaluations/development-world-dental-registration-errors-2026-12-10.json --preview-dir outputs/world-dental-registration-errors-2026-12-10 --preview-map world-dental-2025 --date 2026-12-10
& $py -X utf8 scripts/experiments/world_dental_registration_evidence.py
# 원본 직접 검수·출처 기록·검사 로그를 준비한 뒤 검사한다.
& $py -X utf8 scripts/experiments/audit_world_dental_registration.py
```
