# 보류 6건 출처·정답 단위 재검수 — 2026-12-03

**6건을 모두 재검토해 5건을 판정하고 Food Week 1건은 보류했다.** Korea Expo 3건은 공용 서비스 공간, K-PET 1건은 실제 부스의 내부 조각, MEGAZOO 1건은 누락된 전시 부스다. 기존 추출 코드와 예측은 그대로다. 정답 수정본 v3와 저장된 9단계의 동일 v3 재채점 결과를 추가했다. 이번 검수도 같은 Codex 검수 계열이며 독립 검수는 아니다.

## 개별 판정

인덱스는 [분할 복원 실행](../data/evaluations/development-fragment-recovery-2026-12-02.json)의 `booths.json` 배열을 0부터 센 값이다. 원래 2026-12-01 검수 인덱스와 다를 수 있으며 해시·인덱스 대응은 [개별 검수 기록](../data/evaluations/pending-source-review-2026-12-03.json)에 보관했다.

| 판정 완료 | 대상 / 현재 인덱스 | 출처 확인 결과 | 정답·채점 처리 |
|:---:|---|---|---|
| ☑ | Korea Expo / 75, E14 | 같은 원본의 우측 하단 목록에 `PHOTO BOOTH`로 표기 | 공용 촬영 공간. 기존 제외 영역과 FP 유지 |
| ☑ | Korea Expo / 158, I01 | 같은 목록에 `Organizer Office`로 표기 | 운영사무실. 기존 제외 영역과 FP 유지 |
| ☑ | Korea Expo / 160, I02 | 같은 목록에 `Meeting Room`으로 표기 | 회의실. 기존 제외 영역과 FP 유지 |
| ☑ | K-PET / 140, B-08 | 공식 PDF 경로 94는 CHONGKER의 사각 부스 하나이며 글자 아래에 구분선이 없음 | 정답 `region-148`의 잘린 하단을 복원. 새 부스로 추가하지 않음. 예측은 전체의 일부여서 FP 유지 |
| ☑ | MEGAZOO / 437, 3117 | 원본 경로 541과 표기는 `3117 / 한국관광공사`. 경품 지급처는 별도 위치 | 누락 정답 `3117-part-1` 추가. 저장된 예측이 TP로 대응 |
| ☐ | Food Week / 60 | A861x 군집 안의 무번호 빈칸. 인접 부스 선들이 둘러싸지만 이 칸의 독립 경로·번호·용도는 확인되지 않음 | 정답 추가·비부스 확정 모두 보류. FP 유지, 음성 학습 예시로 사용하지 않음 |

Korea Expo는 부스 번호만 보면 참가 부스로 오해할 수 있지만, **동일 이미지 안의 목록**이 용도를 명시한다. 온라인 검색에서 발견한 다른 배치의 I01·I02 표기는 고정 입력에 적용하지 않았다. [주최사 페이지](https://www.k-expo.org/floorplan-2025), [고정 원본](../data/external/raw/korea-expo-2025.jpg), [목록 확대](../outputs/source-review-2026-12-03/korea-directory.png)를 대조했다.

K-PET은 [공식 2025 세텍 페이지](https://k-pet.co.kr/visitor/25pet_s_booth/)에 연결된 **동일 `0310_1900` 버전** [배치도 PDF](https://d5bvmdkxgb6q.cloudfront.net/wp-content/uploads/2025/03/11035716/25PET_Sbooth_0310_1900.pdf)와 [목록 포함 PDF](https://d5bvmdkxgb6q.cloudfront.net/wp-content/uploads/2025/03/11035700/25PET_Sbooth_list_0310_1900.pdf)를 추가 확인했다. 부스 이름은 기존 검수의 CHONKER가 아니라 **CHONGKER**다. 예측에 맞추지 않고 원본 경계로 잘못 잘린 정답을 수정했다.

MEGAZOO는 [고정 원본 PDF](../data/external/raw/megazoo-2025.pdf)와 [공식 목록 포함 PDF](https://d3d4noupcxrf4g.cloudfront.net/app/uploads/2025/11/15020332/2025megazoo-boothmap-list.pdf)를 대조했다. 공용 카페 옆이어도 개별 번호·업체명·닫힌 경계가 있는 전시 부스는 기존 주석 기준에 따라 포함한다. 3117을 경품 지급처로 썼던 최초 주석의 설명은 잘못이었다.

Food Week는 [고정 원본 PDF](../data/external/raw/foodweek-2025.pdf) 2페이지의 경로 428·694·426·414·789 등을 확인했다. 빈칸의 경계는 주변 부스의 변으로도 설명되며, 별도 부스 경로나 명칭이 없다. 미판매 부스인지 부스 사이의 폐쇄 공백인지 결정할 근거가 부족하다. **빈 사각형이라는 이유만으로 정답에 추가하지 않았다.** 이는 현재 평가 참조의 알려진 불확실성이며, 주최사 확인 또는 독립 검수가 필요하다.

## 수정본 v3와 보존 범위

- [v3 인덱스](../data/annotations/revisions/2026-12-03-pending-review/index.json)는 AI Summit v2를 그대로 계승하고 K-PET·MEGAZOO 수정본만 추가한다. 부모는 각 지도 최초 정답의 해시로 연결하고 이전 v2 인덱스 해시도 기록했다.
- [K-PET 수정본](../data/annotations/revisions/2026-12-03-pending-review/kpet-setec-2025.json): `region-148`의 ID·좌·상·우 경계는 유지하고 하단 `y=737→757`만 수정했다. PDF 흰 테두리 안쪽의 실제 채움 끝은 고정 JPEG로 환산하면 약 757.196픽셀이다. 정답 수 **191개 유지**.
- [MEGAZOO 수정본](../data/annotations/revisions/2026-12-03-pending-review/megazoo-2025.json): 경로 541의 실제 사각형을 기존 벡터 주석과 같은 변환으로 추가했다. 정답 수 **596→597개**.
- 전체 개발 정답은 **5,177→5,178개**, 외부 29개는 **5,147→5,148개**다. 지도 수와 분리는 바뀌지 않는다.
- 최초 주석, v2, manifest, 입력, 기존 평가·예측, 운영 추출기와 채점기 해시는 그대로다. 원본 부스 경계를 예측 좌표에서 복사하지 않았다.

수정된 경계를 원본 위에 겹쳐 확인했다: [B-08 이전·수정 경계](../outputs/source-review-2026-12-03/kpet-setec-2025-revision.png), [3117 추가 경계](../outputs/source-review-2026-12-03/megazoo-2025-revision.png). 수정 주석의 중복 ID·이미지 밖 좌표·부스 간 겹침은 0이다. Food Week·MEGAZOO를 Poppler로 다시 렌더한 PNG는 고정 입력과 SHA-256이 같다. 추가 PDF는 별도 로컬 경로에 저장하고 URL·해시를 기록했다.

## 동일 예측의 재채점

최신 예측은 전혀 바뀌지 않았다. MEGAZOO의 누락 정답을 바로잡아 **TP +1, FP -1**이 된 것이며 새 추출 성능 개선이 아니다. K-PET B-08은 수정 전후 모두 미대응이다. 다만 이전에는 정답 밖으로 분류됐던 하단 조각이 이제 실제 부스 내부의 분할 오류로 드러난다.

| 최신 예측, IoU 0.85 | v2 | v3 |
|---|---:|---:|
| 외부 TP / FP / FN | 2,583 / 669 / 2,564 | 2,584 / 668 / 2,564 |
| 외부 지도별 평균 F1 | 42.07% | 42.08% |
| 외부 부스 합산 F1 | 61.51% | 61.52% |
| MEGAZOO 대응 / 정답 | 578 / 596 | 579 / 597 |
| K-PET 대응 / 정답 | 167 / 191 | 동일 |
| 원본 포함 TP / 정답 | 2,613 / 5,177 | 2,614 / 5,178 |
| 엄격 통과 외부 / 전체 | 0/29 / 1/30 | 동일 |
| 겹침 / 이미지 밖 예측 | 23,143 / 0 | 동일 |
| 실행 성공 / 오류 | 24 / 6 | 동일 |

잔여 FP **668건 = 비부스 429 + 경계·분할 관련 238 + 보류 1**이다. 이번에 668개를 모두 새로 의미 검수한 것은 아니다. 이전 형상별 분류에 이번 6건의 판정만 반영했다.

저장된 모든 채택 단계에도 같은 v3를 적용했다. 아래 외부 29개 지표는 단계 간 정답이 동일하다. 추출 재실행으로 과거 결과를 바꾸지 않았다.

| 저장된 단계 | TP / FP / FN, IoU 0.85 | 평균 F1 | 합산 F1 |
|---|---:|---:|---:|
| 최초 기준 | 806 / 1,351 / 4,342 | 16.81% | 22.07% |
| 경계 보존 | 2,147 / 1,781 / 3,001 | 31.06% | 47.31% |
| 후보 필터 | 2,348 / 1,008 / 2,800 | 36.28% | 55.22% |
| 누락 복구 | 2,366 / 1,023 / 2,782 | 36.40% | 55.43% |
| 색 테두리·내부 칸 | 2,380 / 984 / 2,768 | 37.73% | 55.92% |
| 목록·제목 억제 | 2,380 / 888 / 2,768 | 38.19% | 56.56% |
| 어두운 외곽선 | 2,484 / 784 / 2,664 | 39.95% | 59.03% |
| 번호·JPEG 결손 | 2,573 / 695 / 2,575 | 41.59% | 61.15% |
| 분할 부스 복원 | 2,584 / 668 / 2,564 | 42.08% | 61.52% |

[9단계 v1·v2·v3 재채점 기록](../data/evaluations/development-source-review-rescore-2026-12-03.json)에 부모·수정 주석 해시, 지도별 대응, 전체 합계를 저장했다. 이번 정답 수정으로 과적합 해소 여부를 판단할 수 없다.

## 검증과 후속 작업

채점 회귀 테스트 **8개 통과**. 수정 주석 3개(AI 계승 포함)의 기하·해시 검사, 9단계 전체 개발 입력·예측 해시 검사, 이전 결과 불변 검사를 통과했다. 후속 오류 분석을 위한 2개 지도 관찰 실행도 저장된 최종 JSON과 완전히 같았다. 별도 평가용 30개는 실행하지 않았다. [검증 기록](../data/evaluations/pending-source-review-validation-2026-12-03.json)을 참고한다.

```powershell
python -m unittest discover -s tests -p test_external_evaluation.py -v
python scripts/rescore_annotation_revision.py --revision-index data/annotations/revisions/2026-12-03-pending-review/index.json --stage data/evaluations/development-fragment-recovery-2026-12-02.json outputs/development-fragment-recovery-2026-12-02 --output outputs/source-review-new-check.json
```

9단계 검증을 재현하려면 재채점 기록의 각 `report`와 `run_dir`를 `--stage`로 반복 지정한다. 기본값은 이전 v2이므로 **v3 인덱스를 명시**해야 한다. 새 출력 경로를 사용해 기록을 덮어쓰지 않는다.

| 완료 | 작업 | 남은 기준 |
|:---:|---|---|
| ☑ | 보류 6건 출처 재검수 | 5건 판정, 1건 보류 사유·추가 필요 정보 기록 |
| ☑ | 원본 근거로 수정본 작성·동등 재채점 | K-PET 경계 정정·MEGAZOO 누락 추가, 9단계 동일 v3 |
| ☑ | 잔여 오류 전체 선별·KLIBF/K-PET 상세 분석 | [오류 분석 보고서](remaining-error-analysis.md) |
| ☐ | Food Week 무번호 빈칸 최종 판정 | 주최사 원도면·배정표 또는 독립 검수 |
| ☐ | 독립 주석 검수·최종 평가 준비 | 지원 범위·수용 기준·코드 고정 후 평가용 30개 |
