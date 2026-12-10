# World Dental JPEG 90의 4D 분할·보조 도형 개선

작성일: 2026-12-10. 기준 커밋: `942d237`. 주 정답 v3 유지.

JPEG 품질 90 전체 지도에서 **TP/FP/FN 275/4/1 → 276/0/0**, F1 **99.10% → 100.00%**로 개선했다. 4D의 본체와 번호 패널을 하나로 복원하고 벽 구조·문설주 오검출 2개를 제거했다. 등록대는 계속 제외된다. 다른 JPEG 부스 **275개 JSON**과 홀 정보·기존 정답 대응을 보존했다.

원본 개발용 30개 재평가와 JPEG 변형 실험은 별도 집계한다. 정답을 바꾸거나 JPEG를 31번째 개발용 지도로 추가하지 않았다.

## 원인과 변경

| 대상 | 압축 후 실패 원인 | 변경과 근거 | 결과 |
|---|---|---|---|
| 4D 본체 `booth_162`·번호 패널 `booth_246` | 번호 패널 둘레의 청록색 비율이 **0.16558 → 0.13393**, 기존 기준 0.15 미만. 본체와 번호 영역이 따로 남아 본체 IoU 0.64834·패널 IoU 0.09866 | 둘레색이 부족할 때만, 폭·정렬·거리 조건을 만족하는 넓은 본체와 **공통의 실제 외곽선**을 확인. 번호 패널의 짧은 가림 구간만 외곽선 지지율 계산에서 제외 | 기존 본체 ID로 통합. 4D IoU **0.90844**, FP 2·FN 1 해소 |
| 벽 구조 `booth_16` | 양옆 문 호의 높이가 **16 → 15픽셀**, 76픽셀 축척의 최소 높이 15.2에서 탈락 | 픽셀 크기와 동일하게 하한을 정수 반올림해 15픽셀로 판단. 타원 호 형상·실제 벽 구조·빈 내부 조건은 유지 | 양옆 호의 곡선 지지율 모두 1.0, 벽 연결 구조 4개를 확인해 제거 |
| 문설주 `booth_388` | 노란 평행선이 압축으로 붙어 성분 폭이 **10 → 17픽셀**, 높이 49픽셀. 전체 성분의 종횡비 3 조건 탈락 | 넓어진 성분 안에 후보와 교차하는 긴 직선이 실제로 있는지 가로·세로 각각 확인. 문 호의 실제 회전축도 후보 내부여야 함 | **[59, 2499, 4, 49]** 직선과 회전축 **[67, 2512]**를 확인해 제거 |

4D의 새 공통 프레임 근거는 **[2990, 1196, 68, 231]**, 네 변 지지율 **1.0 / 1.0 / 0.9875 / 1.0**이다. 이는 연결 여부의 근거이며, 최종 후보 경계는 기존 보수적인 채움 영역 복원 규칙을 따른다. F1 100%는 IoU 0.85 채점 기준을 모두 통과했다는 의미이며 픽셀 경계가 정답과 완전히 같다는 뜻은 아니다.

원본과 JPEG 확대, 후보 전후를 직접 대조했다. 좌표·행사명·부스 번호 값은 진단에만 쓰며 추출 조건으로 사용하지 않는다. 구현 에이전트의 검수로, 독립 검수는 아니다. [대상별 판정·출처 픽셀 측정](../data/evaluations/development-world-dental-jpeg90-cleanup-diagnosis-2026-12-10.json), [로컬 전후 이미지](../outputs/world-dental-jpeg90-cleanup-work-2026-12-10/jpeg90-cases-before-after.png)를 보관했다. 이미지는 커밋하지 않으며 재현 스크립트로 생성한다.

## 구현과 보호 조건

- `colored_frame_reconciliation.py`: 기존 둘레색 조건이 성공하면 그대로 처리한다. 실패 시에만 반복된 부스 프레임·번호 패널의 기존 검출 조건 아래에서 공통 프레임을 확인한다. 본체와 패널 사이의 검은 구분선, 가로 정렬 부족, 닫히지 않은 외곽선은 연결을 거부한다. 패널 가림을 제외해도 각 변의 최소 절반 이상과 지지율 0.85 이상이 필요하다.
- `drawing_facilities.py`: 문 호 최소 크기를 정수 픽셀로 반올림한다. 삼각형을 문 호로 취급하지 않으며, 실제 부스로 채워진 영역은 빈 벽 구조로 제거하지 않는다.
- `drawing_edges.py`: 넓어진 성분에 한해서 실제 직선 성분을 추가 확인한다. 선을 합성하거나 닫아 붙이지 않는다. 직선은 축척의 0.6배 이상·종횡비 3 이상이어야 하고 후보와 교차해야 한다. 기존 닫힌 검은 프레임·확인된 부스 보호, 후보 크기·벽 길이·문 회전축 조건을 유지한다.

추가 12개 검사는 공통 외곽선, 분리선, 어긋난 패널, 축척·색상·상하 반전, ID·홀 정보·입력 불변성·진단 인덱스·재적용, 작은 문 호와 삼각형, 평행 벽선과 지그재그, 회전축 이동·닫힌 프레임·확인된 부스 보호, JPEG 압축된 빈 벽 구조와 실제 부스 구분을 다룬다. 새 모델·의존성은 없다.

## 평가 조건

| 구분 | 실행 | 정답·집계 |
|---|---|---|
| 원본 개발용 30개 | 고정 전체 이미지, 자동 축척·자동 분할, 단위 3m, 작업자 2개, 지도별 90초 제한 | 동일 v3 5,178개. 실패도 빈 예측으로 채점 |
| JPEG 90 전체 지도 4조건 | OpenCV 4.13.0 기본 JPEG 인코딩 품질 90 후 색상 디코딩, 크기 변경 없음. 전체 이미지 초기 색상 후보만 공유하고 이후 단계는 각각 실행 | World Dental v3 276개. 원본 집계와 구분. 이 실험에는 90초 제한을 설정하지 않음 |

기준 원본 보고서·예측은 `data/evaluations/development-world-dental-registration-jpeg90-2026-12-10.json`과 `outputs/development-world-dental-registration-jpeg90-2026-12-10/`이다. 이번 원본 예측은 `outputs/development-world-dental-jpeg90-cleanup-2026-12-10/`에 저장한다. 실행 HEAD는 `942d237`이며 실제 구현은 보고서의 **30개 소스 SHA-256**으로 식별한다. 변경된 운영 모듈은 위 3개뿐이다. 기존 등록대 필터는 변경하지 않았다.

JPEG 기준 구현은 `git show 942d237:<경로>`로 불러오고 직전 평가의 소스 해시와 대조했다. 구버전 문설주 필터가 사용하는 문 호 함수도 구버전으로 연결했다. 기준 전체 JPEG 결과는 직전 보존 JSON과 완전히 같았다. 다른 27개 운영 모듈은 같은 버전이다.

- v3 인덱스 SHA-256: `cb745a9fbc8d813ac2dfae57cda102b2bbc3c00fd516421e839623788a6318c1`.
- World Dental 원본 SHA-256: `9fe3415f02b801b74d4bd4918a98ca70a489fb68e97b611b673c3c17ca0d6d79`.
- World Dental 정답 SHA-256: `6533d9f1390b68ca95842232cac86e4c1760befe79ce5de6755445116927f6ca`.
- JPEG SHA-256: `c949199510a2d986528c773109d9dca8ed8cda0eb2958aef5b92c0d4b6ce0a75`.
- 디코딩 PNG SHA-256: `b252114c87c27ea18d55cb67d644696373e3133f4848a5f92ca719a721ddb5fa`. 크기는 4000×2673으로 동일하다.
- 기존 시설 OCR: 고정 `japan_PP-OCRv4_rec_mobile.onnx`, 모델 SHA-256 `e1075a67dba758ecfc7ebc78a10ae61c95ac8fb66a9c86fab5541e33f085cb7a`, ONNX Runtime 1.32.0 CPU.

원채점 실행 JSON은 기존 v1 정답의 기록이며, 아래 원본 비교는 양쪽 모두 **동일 v3 재채점**이다. 참고 v7·별도 평가용 30개는 섞지 않았다.

## JPEG 90 전체 지도 전후

| 적용 조건 | TP / FP / FN | F1 (IoU 0.85) | 의미 |
|---|---:|---:|---|
| 기준 `942d237` | 275 / 4 / 1 | 99.10% | 4D 본체·패널, 벽 구조·문설주가 남음 |
| 4D 수정만 | 276 / 2 / 0 | 99.64% | 4D 복구, 보조 도형 2개 유지 |
| 보조 도형 수정만 | 275 / 2 / 1 | 99.46% | 보조 도형 제거, 4D 오류 유지 |
| 전체 수정 | 276 / 0 / 0 | 100.00% | 대상 오류 모두 해소 |

4조건 전체 실행 시간은 각각 **46.599 / 43.602 / 45.992 / 45.725초**다. 수정 전후에 삭제된 ID는 `booth_16`, `booth_246`, `booth_388`이며, 변경된 ID는 `booth_162` 하나다. 새 ID는 없다. 나머지 **275개 부스 JSON**·홀 정보가 동일하고 IoU 0.5·0.85 기존 정답 대응 손실·추가 겹침은 0이다. 최종 JPEG 겹침·경계 밖 예측도 0이다. 등록대 `booth_381`은 계속 제외된다.

## 원본 개발용 30개 전후

주 지표는 IoU 0.85다.

| 범위 | 이전 TP / FP / FN | 개선 TP / FP / FN | 평균 F1 전 → 후 | 합산 F1 전 → 후 |
|---|---:|---:|---:|---:|
| 원본 개발용 30개 | 4,482 / 355 / 696 | 4,482 / 355 / 696 | 67.70% → 67.70% | 89.51% → 89.51% |
| 원본 외부 개발용 29개 | 4,452 / 355 / 696 | 4,452 / 355 / 696 | 66.59% → 66.59% | 89.44% → 89.44% |

30개 모든 지표와 성공 29개 지도의 부스 JSON **4,837개**·홀 정보가 같다. 전체 JSON까지 동일한 지도는 **29개**다. IoU 0.5·0.85 기존 정답 대응 손실·새 오검출·추가 겹침은 0이다. 전체 겹침 **11,061픽셀**, World Dental **0픽셀**, 경계 밖 예측 0, 엄격 통과 **4/30개**를 유지한다.

실행 성공 **29개**, 기존 cfDNA 추출 실패 **1개**, 시간 초과 **0개**다. cfDNA도 FN 12개로 채점에 포함했다. 지도별 최대 소요 시간은 **70.093초**다.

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
| world-dental-2025 | 276 / 0 / 0 | 276 / 0 / 0 | 100.00% → 100.00% |

## 검증과 재현

Python **339개**, Node **6개** 검사를 통과했다. JPEG 기준 전체 JSON 재현, 4조건 분리 실행, 출처 이미지·정답·모델·소스·예측 해시와 기존 평가 기록 보존을 확인한다. 로컬 임시 출력·JPEG·크롭·모델은 커밋하지 않는다.

```powershell
$py = 'outputs/final-runtime/Scripts/python.exe'
& $py -X utf8 -m unittest discover -s tests
node --test tests/test_editor.cjs
& $py -X utf8 scripts/experiments/world_dental_jpeg90_cleanup.py
& $py -X utf8 scripts/evaluate_development.py --output-dir outputs/development-world-dental-jpeg90-cleanup-2026-12-10 --workers 2 --timeout 90 --date 2026-12-10
# 원채점 report.json을 data/evaluations/development-world-dental-jpeg90-cleanup-2026-12-10.json에 보관
& $py -X utf8 scripts/experiments/compare_world_dental_jpeg90_cleanup.py
& $py -X utf8 scripts/analyze_remaining_errors.py --report data/evaluations/development-world-dental-jpeg90-cleanup-2026-12-10.json --run-dir outputs/development-world-dental-jpeg90-cleanup-2026-12-10 --output data/evaluations/development-world-dental-jpeg90-cleanup-errors-2026-12-10.json --preview-dir outputs/world-dental-jpeg90-cleanup-errors-2026-12-10 --preview-map world-dental-2025 --date 2026-12-10
& $py -X utf8 scripts/experiments/audit_world_dental_jpeg90_cleanup.py
```

감사 스크립트는 `outputs/world-dental-jpeg90-cleanup-work-2026-12-10/python-tests.log`와 `node-tests.log`를 읽는다. 위 테스트 출력도 해당 파일에 기록해야 한다. 새 검증 기록을 보존하려면 다른 날짜·출력 경로를 사용하고 이미 커밋된 평가 기록은 덮어쓰지 않는다.

| 기록 | 파일 |
|---|---|
| 원본 30개 원채점 실행 | [report](../data/evaluations/development-world-dental-jpeg90-cleanup-2026-12-10.json) |
| 동일 v3 원본 전후 비교 | [comparison](../data/evaluations/development-world-dental-jpeg90-cleanup-comparison-2026-12-10.json) |
| 원본 잔여 오류 기하 분석 | [errors](../data/evaluations/development-world-dental-jpeg90-cleanup-errors-2026-12-10.json) |
| JPEG 4조건 실행·후보 보존 | [experiment](../data/evaluations/world-dental-jpeg90-cleanup-experiment-2026-12-10.json) |
| JPEG 4개 후보 출처·판정 | [diagnosis](../data/evaluations/development-world-dental-jpeg90-cleanup-diagnosis-2026-12-10.json) |
| 해시·회귀 검사·감사 | [validation](../data/evaluations/development-world-dental-jpeg90-cleanup-validation-2026-12-10.json) |

## 남은 범위

World Dental 원본과 **이번 OpenCV JPEG 90 변형**의 대상 오류를 해결했다. 다른 압축 품질·다른 JPEG 인코더·재압축·해상도·회전·원근 변화 전체로 일반화한 결과는 아니다. 개발 자료에서 조정한 규칙이므로 독립 검수와 별도 평가용 30개 검증이 남아 있다. 기존 단계의 반복 적용 순서 의존성도 별도 과제다.

다른 지도의 잔여 오류, 특히 PIFA FN 176개와 cfDNA 추출 실패를 후속 대상으로 유지한다. IMP-01~06은 전체 개발 잔여 오류·독립 검증 때문에 미완료를 유지하고, 이번 개선은 IMP-04·05·07의 검증 범위에 추가한다.
