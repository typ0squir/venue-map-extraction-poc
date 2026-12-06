# CEATEC 경계 보정과 닫힌 CAD 부스 복구

작업 시작 2026-12-05, 최종 검증 2026-12-06. 같은 v3에서 CEATEC의 **TP/FP/FN은 150/28/293→184/25/259**, F1은 **48.31%→56.44%**다. 경계 오류 3개를 해소하고 미검출 부스 31개를 추가했다. 나머지 개발용 29개 지도는 채점 지표가 동일하다.

기준 구현은 `f095e03`이다. 최종 보고서의 `extractor_commit`은 작업 시작 커밋이며, 실제 실행한 미커밋 구현은 파일별 `source_hashes`로 고정했다. 입력·정답·채점기·추출 옵션은 그대로 유지했다. 원채점 v1 보고서와 동일 v3 비교를 구분하며 별도 v5를 이번 주 평가에 섞지 않았다. 별도 평가용 30개는 실행하지 않았다.

## 우선 경계 오류 3개

| v3 정답 ID | 이전 IoU | 이후 IoU | 완료 |
|---|---:|---:|:---:|
| region-305 | 0.847645 | 1.000000 | ☑ |
| region-328 | 0.800554 | 1.000000 | ☑ |
| region-400 | 0.810000 | 0.902500 | ☑ |

기존 `leading_stroke_interior` 처리는 작은 CAD 부스의 왼쪽·위 선을 추가로 제외했다. 약 19픽셀인 부스에서는 한두 줄의 손실만으로 IoU 0.85를 밑돌았다. 네 변의 원본 농도를 각각 측정해 선 중심을 구하고, 픽셀 중심과 변 사이의 좌표 차이를 반영한 뒤 정수 경계로 반올림한다. 이전 마스크를 일괄 확대하지 않는다.

이 보정은 이미 검출된 소형 부스 중 모서리 번호 형식과 밝은 내부가 확인된 경우에만 적용한다. 완전한 모서리 문자로 확인된 기존 부스 6개 이상이 먼저 필요하다. 빈 공간이 있는 도형·다중 다각형·점유 충돌·홀 밖 확장은 거부한다. 기존 부스 10개의 경계가 바뀌었고, 위 3개 외 기존 대응 7개의 IoU도 증가했다. 기존 ID·업체명·홀 메타데이터는 유지된다.

## 누락 293개 전체 분석과 복구

| 기준 구현에서 탈락한 단계 | 이전 FN | 이번 복구 | 남은 FN |
|---|---:|---:|---:|
| 정답과 대응하는 닫힌 윤곽 없음 | 186 | 0 | 186 |
| 반복 배치·크기 조건 | 43 | 18 | 25 |
| 문자 형태·대비 판정 | 33 | 11 | 22 |
| 최소 크기·종횡비·윤곽 면적 조건 | 16 | 0 | 16 |
| 내부 인쇄 밀도 조건 | 11 | 2 | 9 |
| 주변과 같은 밝은 바탕 조건 | 1 | 0 | 1 |
| 이미 검출된 부스의 경계 오류 | 3 | 3 | 0 |
| **합계** | **293** | **34** | **259** |

293개 모두를 기준 구현의 전역·국소 외곽선 단계와 추가 상세 단계에 대조했다. 각 단계의 관찰 결과가 원래 함수 결과와 같고, 시작 시 전체 추출 JSON이 저장된 기준 JSON과 같은 것도 확인했다. 표는 **기준 구현에서 가장 가까운 윤곽의 탈락 단계**다. 최종 구현의 탈락 이유를 새로 확정한 의미나 293개의 용도를 모두 독립 검수했다는 의미는 아니다.

큰 TDK·Sharp 등의 부스는 중앙 글자가 적어 내부 인쇄 밀도 하한을 통과하지 못했다. 다른 닫힌 부스는 크기·배치가 기존 반복 셀과 다르거나 작은 번호가 선에 연결되어 문자로 인정되지 않았다. 새 복구 단계는 원본의 중립색 네 변, 흰 내부, 왼쪽 위의 짧은 번호 형식, 같은 문자 크기를 가진 **기존 이웃 3개 이상**을 함께 확인한다. 큰 면의 낮은 인쇄 밀도나 기존 셀 크기만으로 탈락시키지 않는다.

선에 붙은 작은 번호를 재검사할 때는 긴 수평·수직 선만 분리한다. 이 경우 더 강한 네 변 연속성(95%)과 소형 면 조건을 요구한다. 완전한 문자로 확인된 기존 부스들이 문서의 번호 형식을 먼저 정해야 하며, 새 후보가 다른 새 후보의 근거가 되지 않는다. 원래 축척을 결정한 뒤 빈 점유 영역에만 추가하고 시설 OCR도 그대로 적용한다. 행사명·번호 문자열·좌표·정답은 운영 조건으로 사용하지 않는다.

원본/이전/이후 패널로 **신규 31개와 보정 10개 전부**를 확인했다. 4H030·4H004 파빌리온도 번호와 외곽 경계가 있는 기존 v3 단위를 유지했다. 새 오검출은 0이다. 나머지는 선택한 원본 사례를 검수했으며 독립 검수는 수행하지 않았다.

## 같은 v3 개발용 30개 재평가

주 임계값은 IoU 0.85다. 정답은 5,178개로 동일하며, 원본 샘플을 제외한 외부 지도는 29개다.

| 범위·지표 | 이전 | 이후 |
|---|---:|---:|
| CEATEC TP / FP / FN | 150 / 28 / 293 | 184 / 25 / 259 |
| CEATEC precision / recall | 84.27% / 33.86% | 88.04% / 41.53% |
| CEATEC F1 | 48.31% | 56.44% |
| 전체 TP / FP / FN | 4,142 / 618 / 1,036 | 4,176 / 615 / 1,002 |
| 전체 지도별 평균 / 부스 합산 F1 | 64.68% / 83.36% | 64.95% / 83.78% |
| 외부 TP / FP / FN | 4,112 / 618 / 1,036 | 4,146 / 615 / 1,002 |
| 외부 지도별 평균 / 부스 합산 F1 | 63.46% / 83.26% | 63.74% / 83.68% |
| 전체 IoU 0.5 TP / FP / FN | 4,219 / 541 / 959 | 4,250 / 541 / 928 |
| 전체 IoU 0.5 평균 / 합산 F1 | 66.84% / 84.91% | 67.08% / 85.26% |
| 기존 대응 손실 · 새 FP · 새 겹침 | — | 0 · 0 · 0 |
| 전체 겹침 / 이미지 밖 예측 | 16,994픽셀 / 0 | 16,994픽셀 / 0 |
| 엄격 통과 | 3/30 | 3/30 |
| 실행 성공 / 실패 / 시간 초과 | 29 / 1 / 0 | 29 / 1 / 0 |

기존 부스 JSON 4,750개는 완전히 동일하고 10개 경계만 수정했다. 삭제한 예측은 없으며 새 예측은 31개다. 성공 지도 중 CEATEC를 제외한 28개는 전체 JSON도 같다. 실패한 cfDNA는 빈 예측으로 FN 12개를 포함했다. 모든 입력·정답 해시와 실행 상태를 기준 보고서와 대조했다.

## 단계별 실행 검증

CEATEC 전체 이미지를 네 조건으로 다시 실행했다. 초기 색 영역만 캐시했고 이후 추출·필터·OCR·채점은 모두 실행했다. 비활성 JSON은 기준 저장본, 모두 활성 JSON은 최종 저장본과 완전히 같다.

| 경계 보정 | CAD 후보 복구 | TP | FP | FN |
|:---:|:---:|---:|---:|---:|
| 꺼짐 | 꺼짐 | 150 | 28 | 293 |
| 켜짐 | 꺼짐 | 153 | 25 | 290 |
| 꺼짐 | 켜짐 | 181 | 28 | 262 |
| 켜짐 | 켜짐 | 184 | 25 | 259 |

Python **193개**, Node **6개** 검사가 통과했다. 새 합성 검사는 희소 인쇄, 1.5배 확대, 1·2픽셀 원본 선, 빈 상자·중앙 제목·열린 선·대각선·회색 채움·색 테두리·먼 이웃의 거부, 기존 점유·ID·홀 보존, 빈 공간 보존과 반복 적용을 확인한다. 확대 시 문자 위치와 높이가 반대 방향으로 반올림되는 실패를 먼저 재현해 반 픽셀 양자화 허용치를 적용했다. 실제 CEATEC 전체의 변형 성능을 입증한 검사는 아니다.

시설 OCR은 기존 체크섬의 일본어 모델, ONNX Runtime 1.32.0, CPUExecutionProvider로 실행했다. 기존 라운지 제외 2건을 유지한다. 최종 지도별 최대 실행 시간은 **55.605초**, 제한은 기존과 같은 90초다.

첫 전체 실행은 K-PET·LeadingAge 시간 초과를 포함한다. 보고된 경과 시간이 각각 47,242.858초·47,249.510초인 실행 중단 흔적이 있어 이 값만으로 알고리즘 처리 시간의 회귀라고 단정하지 않는다. 그 보고서와 당시 소스를 별도로 보존하고 실패를 빈 예측으로 채점했다. 해당 행만 성공 결과로 바꾸지 않았으며, 최종 구현으로 30개 모두를 새 출력 디렉터리에서 재실행했다. 첫 실행 소스는 확대 합성 검사에서도 실패한 중간안이므로 최종 결과와 구분한다.

## 남은 작업과 완료 확인

남은 CEATEC FN은 **259개**이며 공간 분류는 예측과 겹치지 않음 240개·부분 겹침 19개다. 기존 경계 오류 3개는 모두 해결했다. 기존 FP 25개는 남아 있다. 새 작은 부스 region-310의 IoU 0.857143도 여유가 작으므로 변형 검증에서 주의해서 확인해야 한다.

다음 우선순위는 **닫힌 윤곽이 잡히지 않는 186개**다. 원본 표본에서 회사명이 양쪽 벽을 끊거나 지시선과 얽히는 사례를 확인했다. 모서리·동일 직선상의 단절·부스 번호를 함께 이용해 끊어진 경계를 복구하되, 인접 부스나 건물 선을 합치지 않는 검사가 필요하다. 이 186개 모두가 같은 의미의 실제 부스 오류라고 확정한 것은 아니다.

| 작업 | 완료 |
|---|:---:|
| 누락 293개의 기준 단계·최종 대응 추적 | ☑ |
| 경계 오류 3개 개선 | ☑ |
| 닫힌 CAD 부스 31개 복구·신규/변경 41개 원본 대조 | ☑ |
| 같은 v3 개발 30개 재평가·네 조건 JSON 재현 | ☑ |
| 회귀 검사·전후 Markdown·체크리스트 갱신 | ☑ |
| 열린 윤곽 186개 및 나머지 누락·기존 FP 개선 | ☐ |
| CEATEC 전체 해상도·밝기·압축 변형 검증 | ☐ |
| 독립 정답 검수·고정 프로토콜의 별도 평가용 30개 검증 | ☐ |

## 출처·보고서·재현

- 입력: `data/external/rendered/ceatec-2025-p01.png`, 4000×2828, SHA-256 `e9127ffcd16e37b3023f960f70f5b62f1e11f7b9f97e1a457bc231d7c3cd3431`.
- 원본: [CEATEC 2025 공식 도면](https://www.ceatec.com/2025/download/ja/CEATEC_2025_floormap_venue.pdf)의 고정된 1페이지. 로컬 PDF SHA-256 `f7bde55bdffde1086d04123c6abacc11ab7b14c484c0b173dbdfc458e1fc0902`.
- CEATEC 정답: `data/annotations/development/ceatec-2025.json`, SHA-256 `8e513bd590783e33ed6bedb107565e871439ff6f14741395d98678321d6b3991`. 이 지도는 v1과 v3의 정답이 같다. 전체 v3는 `data/annotations/revisions/2026-12-03-pending-review/index.json`을 적용한다.
- [293개 기준 진단](../data/evaluations/development-ceatec-diagnosis-2026-12-05.json), [최종 추출·원채점 v1](../data/evaluations/development-ceatec-recovery-2026-12-06.json), [같은 v3 전후·단계별 실행](../data/evaluations/development-ceatec-recovery-comparison-2026-12-06.json).
- [전체 FP/FN 공간 분석](../data/evaluations/development-ceatec-recovery-errors-2026-12-06.json), [293개 전후 추적](../data/evaluations/development-ceatec-recovery-trace-2026-12-06.json), [원본 시각 검수](../data/evaluations/development-ceatec-recovery-visual-review-2026-12-06.json), [검증·해시](../data/evaluations/development-ceatec-recovery-validation-2026-12-06.json).
- [첫 전체 실행](../data/evaluations/development-ceatec-interrupted-2026-12-05.json), [당시 CAD 소스](../data/evaluations/development-ceatec-trial-source-2026-12-05.json). 원본·렌더·미리보기·임시 출력은 커밋하지 않는다.

재현 환경은 Python 3.13.5, NumPy 2.2.6, OpenCV 4.13.0.92, Pillow 12.3.0이다. 아래는 이번 실행에 사용한 명령이며 기준 출력 `outputs/development-foodweek-final-guarded-2026-12-05`가 필요하다. 다시 실행할 때는 기존 보고서·출력을 덮어쓰지 않도록 새 디렉터리와 파일명을 지정한다. 평가한 소스 해시가 일치하는 상태에서 실행한다.

```powershell
outputs/final-runtime/Scripts/python.exe scripts/evaluate_development.py --output-dir outputs/development-ceatec-recovery-2026-12-06 --workers 2 --timeout 90 --date 2026-12-06
Copy-Item outputs/development-ceatec-recovery-2026-12-06/report.json data/evaluations/development-ceatec-recovery-2026-12-06.json
outputs/final-runtime/Scripts/python.exe scripts/experiments/ceatec_recovery_ablation.py --report data/evaluations/development-ceatec-recovery-2026-12-06.json --run-dir outputs/development-ceatec-recovery-2026-12-06 --output data/evaluations/development-ceatec-recovery-comparison-2026-12-06.json
outputs/final-runtime/Scripts/python.exe scripts/analyze_remaining_errors.py --report data/evaluations/development-ceatec-recovery-2026-12-06.json --run-dir outputs/development-ceatec-recovery-2026-12-06 --output data/evaluations/development-ceatec-recovery-errors-2026-12-06.json --preview-dir outputs/ceatec-recovery-errors-2026-12-06 --preview-map ceatec-2025 --date 2026-12-06
outputs/final-runtime/Scripts/python.exe scripts/experiments/ceatec_recovery_trace.py --comparison data/evaluations/development-ceatec-recovery-comparison-2026-12-06.json --errors data/evaluations/development-ceatec-recovery-errors-2026-12-06.json --output data/evaluations/development-ceatec-recovery-trace-2026-12-06.json
outputs/final-runtime/Scripts/python.exe scripts/render_ceatec_recovery_review.py
```

시각 검수 JSON은 생성된 패널을 실제로 확인한 뒤 기록한 판정이며 렌더 스크립트가 자동으로 작성하지 않는다. 기준 진단의 `--verify-extraction`은 `f095e03`의 소스 상태에서 실행하는 검사다. 최종 구현에서는 `ceatec_recovery_ablation.py`의 비활성 조건으로 기준 전체 JSON을 재검증한다.

## 개발용 지도별 전후 상세

아래 TP/FP/FN과 F1은 모두 같은 v3, IoU 0.85다. 실패 지도도 포함한다.

| 지도 | 이전 TP/FP/FN | 이후 TP/FP/FN | 이전 F1 | 이후 F1 | 상태 |
|---|---:|---:|---:|---:|---|
| afsa-2025 | 14 / 0 / 30 | 14 / 0 / 30 | 48.28% | 48.28% | 동일 |
| ai-summit-seoul-2025 | 72 / 2 / 0 | 72 / 2 / 0 | 98.63% | 98.63% | 동일 |
| asset-performance-2025 | 14 / 22 / 14 | 14 / 22 / 14 | 43.75% | 43.75% | 동일 |
| bath-book-2025 | 70 / 0 / 20 | 70 / 0 / 20 | 87.50% | 87.50% | 동일 |
| buildex-2024 | 284 / 14 / 3 | 284 / 14 / 3 | 97.09% | 97.09% | 동일 |
| ceatec-2025 | 150 / 28 / 293 | 184 / 25 / 259 | 48.31% | 56.44% | 개선 |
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
