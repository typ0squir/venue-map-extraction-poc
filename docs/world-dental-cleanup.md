# World Dental 잔여 오검출·2A·13A 경계 개선

2026-12-08 · IMP-03·04·05·06 · 기준 커밋 `094b752` → 이번 작업 커밋.

## 출처 검수와 개선

이전 v3 World Dental은 TP/FP/FN **276/111/0**이었다. `outside_reference`로만 분류했던 FP 111개를 원본 전체 문맥과 5개 접촉 시트로 모두 확인했다. 정답 부스의 누락으로 판단한 항목은 없으며, 정답은 수정하지 않았다. 구현 에이전트가 검수했으므로 독립 검수는 아니다.

| 원본에서 확인한 종류 | 기존 FP | 제거 | 잔여 |
|---|---:|---:|---:|
| 제목·로고 | 15 | 15 | 0 |
| B/C 구역 표지와 내부 글자 조각 | 22 | 22 | 0 |
| 검은 부스 테두리 바깥으로 번진 연한 채움색 | 15 | 14 | 1 |
| 기둥·문·벽·파티션 등 건축 도면 요소 | 51 | 21 | 30 |
| 수용 인원·입구·출구 문자 조각 | 5 | 0 | 5 |
| 등록대 | 1 | 0 | 1 |
| 금지 기호 | 1 | 0 | 1 |
| 건축 경계선 조각 | 1 | 0 | 1 |
| **합계** | **111** | **72** | **39** |

정답에 없다는 이유로 후보를 지우지 않는다. 새 필터는 원본에서 닫힌 테두리가 확인된 연한색 부스가 12개 이상이고 전체 후보의 40% 이상인 도면에서만 작동한다. 확인된 부스와 앞 단계에서 복원한 부스는 보호한다.

- **구역 표지:** 같은 한 글자 형태가 3곳 이상 반복되고, 실제 어두운 테두리 대신 다른 고채도 색 테두리를 가지며, 같은 색 계열의 부스 격자에 붙은 패널을 확인한다. 표지와 그 안의 글자 조각을 함께 제외한다. 번호가 여러 글자인 부스와 독립된 실제 테두리를 가진 부스는 유지한다.
- **채움색 번짐:** 실제 부스 테두리 바깥의 좁은 색상 조각이 같은 색의 확인된 부스들과 충분히 인접해야 한다. 자체 테두리가 있는 좁은 부스는 제외 대상이 아니다.
- **기둥 표시:** 단색에 가까운 어두운 내부와 유색 테두리, 길고 성긴 건축 벽선, 반복되는 표시 6개 이상의 문맥을 함께 확인한다. 내부에 독립된 밝은 글자가 있는 검은 부스는 보존한다.
- **제목·로고:** 큰 글자가 많은 제목 행 2개 이상과 도면 사이의 가로 공백 띠를 확인한다. 제목에서 관측한 색상과 일치하는 작은 글자·장식만 제외한다. 페이지 좌표나 행사명을 하드코딩하지 않는다.

## 경계 정밀도

| 부스 | 기존 IoU | 개선 IoU | 원인과 보정 |
|---|---:|---:|---|
| 2A | 0.8508 | **0.9344** | 번호판 때문에 위쪽 채움색이 잘리고 L자 부분이 안쪽으로 축소됐다. 원본에서 따로 닫힌 두 면을 확인해 복원하고 오른쪽 위 빈 공간과 두 면 사이 틈을 보존했다. |
| 13A | 0.8568 | **0.9695** | Dabur 패널의 가로 폭을 부스 외곽으로 사용했고, 반투명 빨간 채움색 아래의 어두운 선을 놓쳤다. 채움색의 채도·명도와 비교해 착색된 원래 테두리를 찾아 패널 돌출부를 제외했다. |

0.85 기준 통과와 경계의 완전한 일치는 별개다. 2A의 일부 경계 오차와 기존 3D 등 다른 부스의 경계 여유, 실제 입력 변형에 대한 안정성 검증은 남아 있다.

## 평가 조건

- 개발용 30개 전체를 다시 추출하며 별도 평가용 30개는 실행하지 않는다.
- 원본 전체 이미지, 자동 축척·자동 분할, 단위 길이 3m, 지도별 제한 90초, 작업자 2개, 실패는 빈 예측으로 채점한다.
- 기준 실행: `data/evaluations/development-world-dental-2026-12-08.json`, 예측 디렉터리 `outputs/development-world-dental-final-2026-12-08/`.
- 동일 v3 인덱스: `data/annotations/revisions/2026-12-03-pending-review/index.json`, SHA-256 `cb745a9fbc8d813ac2dfae57cda102b2bbc3c00fd516421e839623788a6318c1`.
- World Dental의 고정 입력·정답·원본 PDF 해시는 [직전 보고서](world-dental-recovery.md)의 값을 유지한다. 주 정답 276개와 개발용 전체 정답 5,178개는 변경하지 않았다.
- 원채점 JSON은 기존 v1 기준이고, 전후 비교 JSON과 아래 주요 수치는 같은 v3로 재채점한다. 별도 평가용 성능이나 참고 v7과 섞지 않는다.
- 실행 보고서의 `extractor_commit`은 실행 시작 HEAD `094b752`이며, 실제 변경된 구현은 `source_hashes`의 파일별 해시로 식별한다.

## 남은 오류 39개

건축 도면 요소 30개는 문·파티션·해치 무늬 기둥 등이며, 이번의 단색 어두운 내부·반복 벽선 조건을 충족하지 않는다. 문자 5개는 작은 `pax`와 입구·출구 조각이어서 큰 제목 행 조건에 해당하지 않는다. 등록대는 긴 청록색 사각형 아래에 이름이 있어 내부 문자만 읽는 기존 시설 필터로 판정하기 어렵다. 금지 기호 1개와 고립된 경계선 1개는 별도의 도형 문맥이 필요하다. 연한색 조각 1개는 확인된 부스와의 인접 범위가 부족해 보존했다.

다음 작업은 이 39개의 건축 기호·시설명·방향 문자 판정을 보완하는 것이다. 특정 지도에서만 후보를 삭제하는 예외 규칙은 넣지 않았다. 개발용 결과로 조정한 규칙이므로 별도 평가용 검증·독립 검수·실제 전체 입력 변형 검증 전까지 과적합 문제가 해소됐다고 판단하지 않는다.

## 동일 v3 전후 결과

주 지표는 IoU 0.85이며, 누락 0은 이 임계값에서의 대응을 의미한다.

| 범위 | 이전 TP / FP / FN | 개선 TP / FP / FN | 평균 F1 전 → 후 | 합산 F1 전 → 후 |
|---|---:|---:|---:|---:|
| 개발용 전체 30개 | 4,482 / 466 / 696 | 4,482 / 394 / 696 | 67.14% → 67.48% | 88.52% → 89.16% |
| 외부 개발용 29개 | 4,452 / 466 / 696 | 4,452 / 394 / 696 | 66.01% → 66.36% | 88.46% → 89.09% |
| World Dental | 276 / 111 / 0 | 276 / 39 / 0 | 83.26% → 93.40% | 동일 단일 지도 |

전체 겹침은 11,515 → 11,151픽셀, World Dental은 454 → 90픽셀이다. 새 겹침·새 FP·IoU 0.5 및 0.85 기존 정답 대응 손실은 모두 0이다. 경계 밖 예측은 0, 엄격 통과 지도는 3/30으로 같다.

다른 29개 지도는 모든 채점 지표가 같고, 그중 성공한 28개는 전체 예측 JSON도 동일하다. 기존 부스 JSON 4,874개를 유지하고 2개 경계만 바꿨으며, FP 72개만 삭제했다. 남은 부스 ID·홀 정보는 유지한다. 전체 검출은 4,948 → 4,876개다.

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
| world-dental-2025 | 276 / 111 / 0 | 276 / 39 / 0 | 83.26% → 93.40% |

## 기능별 재실행

| 경계 정밀화 | 비부스 필터 | World Dental TP / FP / FN |
|:---:|:---:|---:|
| 끔 | 끔 | 276 / 111 / 0 |
| 켬 | 끔 | 276 / 111 / 0 |
| 끔 | 켬 | 276 / 39 / 0 |
| 켬 | 켬 | 276 / 39 / 0 |

끔/끔은 기준 전체 JSON, 켬/켬은 정식 최종 실행 전체 JSON과 일치했다. 경계 정밀화만으로는 TP/FP/FN이 변하지 않지만 2A·13A IoU가 개선된다. 네 조건은 초기 색상 후보 생성만 캐시하고 이후 파이프라인을 각각 실행했다. 경계 보정과 필터는 각각 자기 출력에 재적용하면 전체 JSON이 같다.

**두 단계를 최종 결과에 함께 재적용하는 추가 검사는 동일성 조건을 충족하지 않았다.** 표지 제거 이후에는 앞 단계의 점유 충돌 조건이 달라져 `region-217`(`booth_126`)의 작은 결손이 추가로 채워진다. 이 부스 IoU는 0.9665→0.9870이며 TP/FP/FN 276/39/0은 같지만 부스 JSON 1개와 보정 진단이 달라진다. 원본에서 시작하는 정식 파이프라인의 결정성 검사와 구분해 진단·검증 JSON에 남겼다. 이번 구현은 한 번씩 순서대로 실행하며, 최종 결과를 두 단계에 반복 입력하는 사용은 안정성을 보장하지 않는다.

## 검증·재현 기록

Python **279개**, Node **6개**가 통과했다. 새 검사는 반복 표지의 크기·색상 변화, 여러 글자 번호·실제 테두리·좁은 부스·내부 번호가 있는 검은 부스 보호, 제목의 분리 공백, L자 빈 공간, 착색된 테두리를 포함한다. 이 합성 검사는 실제 지도 전체의 변형 평가를 대체하지 않는다.

전체 실행은 **성공 29개·기존 cfDNA 실패 1개·시간 초과 0개**다. cfDNA의 정답 12개를 누락으로 포함했다. 최장 실행 44.351초이며 World Dental은 40.226초였다. 이는 당시 환경과 부하의 관측값이다. 평가 시작 전에 소스 LF를 고정했고 실제 실행 소스 25개의 해시, 입력·정답·OCR 모델 해시와 이전 기록의 불변을 검사했다.

- [전체 원채점 실행(v1)](../data/evaluations/development-world-dental-cleanup-2026-12-08.json)
- [동일 v3 전후·부스 대응·네 조건 재현](../data/evaluations/development-world-dental-cleanup-comparison-2026-12-08.json)
- [111개 출처·처리 결과와 잔여 원인](../data/evaluations/development-world-dental-cleanup-diagnosis-2026-12-08.json)
- [전체 잔여 오류 기하 분석](../data/evaluations/development-world-dental-cleanup-errors-2026-12-08.json)
- [변경 경계 2개 원본 검수](../data/evaluations/development-world-dental-cleanup-visual-review-2026-12-08.json)
- [검사·해시·기존 기록 무결성](../data/evaluations/development-world-dental-cleanup-validation-2026-12-08.json)
- [FP 111개 개별 출처 검수](../data/evaluations/world-dental-cleanup-source-review-2026-12-08.json)

평가 JSON·재현 스크립트를 커밋한다. 외부 원본·렌더·접촉 시트·예측·로그는 로컬 `outputs/`에 보존하며 커밋하지 않는다. 이전 예측이 없으면 기준 커밋 `094b752`와 같은 입력·OCR 환경으로 기준 실행부터 재생성해야 한다. 미리보기 생성은 검수 판정을 만들지 않으며 실제 원본 대조 후 검수 기록을 작성한다.

```powershell
$py = "outputs/final-runtime/Scripts/python.exe"
& $py -X utf8 -m unittest discover -s tests -v
node --test tests/test_editor.cjs
& $py -X utf8 scripts/evaluate_development.py --output-dir outputs/development-world-dental-cleanup-2026-12-08 --workers 2 --timeout 90 --date 2026-12-08
# 해당 report.json을 원채점 기록으로 보관한 뒤 비교한다.
& $py -X utf8 scripts/experiments/world_dental_cleanup_ablation.py --report data/evaluations/development-world-dental-cleanup-2026-12-08.json --run-dir outputs/development-world-dental-cleanup-2026-12-08 --output data/evaluations/development-world-dental-cleanup-comparison-2026-12-08.json
& $py -X utf8 scripts/analyze_remaining_errors.py --report data/evaluations/development-world-dental-cleanup-2026-12-08.json --run-dir outputs/development-world-dental-cleanup-2026-12-08 --output data/evaluations/development-world-dental-cleanup-errors-2026-12-08.json --preview-dir outputs/world-dental-cleanup-errors-2026-12-08 --preview-map world-dental-2025 --date 2026-12-08
& $py -X utf8 scripts/experiments/world_dental_cleanup_diagnosis.py --comparison data/evaluations/development-world-dental-cleanup-comparison-2026-12-08.json --errors data/evaluations/development-world-dental-cleanup-errors-2026-12-08.json --run-dir outputs/development-world-dental-cleanup-2026-12-08 --output data/evaluations/development-world-dental-cleanup-diagnosis-2026-12-08.json
& $py -X utf8 scripts/render_world_dental_cleanup_review.py
# 직접 검수한 visual-review 기록을 준비한 뒤 무결성 검사
& $py -X utf8 scripts/experiments/validate_world_dental_cleanup.py --report data/evaluations/development-world-dental-cleanup-2026-12-08.json --run-dir outputs/development-world-dental-cleanup-2026-12-08 --comparison data/evaluations/development-world-dental-cleanup-comparison-2026-12-08.json --diagnosis data/evaluations/development-world-dental-cleanup-diagnosis-2026-12-08.json --visual-review data/evaluations/development-world-dental-cleanup-visual-review-2026-12-08.json --python-log outputs/world-dental-cleanup-work-2026-12-08/python-tests-final.log --node-log outputs/world-dental-cleanup-work-2026-12-08/node-tests.log --output data/evaluations/development-world-dental-cleanup-validation-2026-12-08.json
```

| 이번 작업 항목 | 확인 |
|---|:---:|
| 기존 FP 111개 출처 검수·72개 개선·39개 잔여 원인 기록 | ☑ |
| 2A·13A 원본 경계 정밀화·빈 공간 보존 | ☑ |
| 같은 v3 개발 30개 전체 재평가·네 조건 재현·회귀 확인 | ☑ |
| Python 279개·Node 6개 검사와 전후 문서 | ☑ |
| 잔여 39개 추가 개선 | ☐ |
| 별도 평가용 30개·독립 검수·실제 전체 입력 변형 | ☐ |
