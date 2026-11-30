# 커밋·브랜치 전략

작성일: 2026-11-30

작은 PoC에 맞춰 `main`과 작업별 짧은 브랜치를 사용한다. 문서는 docs/project-checklists 브랜치의 45b6fac, 구조 정리는 refactor/project-layout 브랜치의 1944c55로 커밋·푸시했다.

관련 작업은 [개선 체크리스트](improvement-checklist.md)의 ID로 연결한다.

## 브랜치

| 브랜치 | 용도 | 예시 |
|---|---|---|
| main | 검증을 마친 실행 가능한 상태 | main |
| docs/<주제> | 문서 작성·수정 | docs/project-checklists |
| refactor/<주제> | 동작을 유지하는 코드·구조 정리 | refactor/project-layout |
| fix/<항목-ID>-<주제> | 버그 수정 | fix/imp-13-reset-layout |
| feat/<항목-ID>-<주제> | 새 기능 구현 | feat/imp-09-image-upload |
| test/<항목-ID>-<주제> | 평가 자료·테스트 추가 | test/imp-01-map-fixtures |
| chore/<주제> | 의존성·개발 환경 설정 | chore/python-dependencies |

브랜치 하나는 검토 가능한 작업 하나를 다룬다. 밀접한 항목은 함께 처리할 수 있다. 예를 들어 Reset 복원과 중복 이벤트 수정은 IMP-13·IMP-14를 함께 연결한다. 디렉터리 정리와 추출 알고리즘 변경은 별도 브랜치로 진행한다. 선행 작업이 아직 main에 병합되지 않았다면 그 브랜치에서 후속 브랜치를 만들 수 있다. 이번 구현은 docs/project-checklists → refactor/project-layout → fix/p0-extraction-accuracy 순으로 이어지며, 최종 PR에서 선행 커밋을 함께 검토한다.

## 커밋

형식은 `타입: 변경 내용`으로 통일한다. 타입은 `feat`, `fix`, `refactor`, `docs`, `test`, `chore`를 사용하고 설명은 한국어로 작성한다.

```text
docs: 개선 체크리스트와 Git 작업 규칙 추가
refactor: 용도별 폴더 분리와 입력·출력 경로 정리
fix: 초기화 시 원본 부스 데이터 복원
feat: 지도 이미지 업로드와 미리보기 추가
test: 다른 격자 수와 L자형 부스 검증 추가
```

- 커밋 하나는 설명할 수 있는 변경 목적 하나를 담는다. 관련 코드·검증·문서는 함께 포함할 수 있다.
- 파일 이동과 필요한 경로 수정은 같은 커밋에 담아 실행 가능한 상태를 유지한다.
- 커밋 본문이나 PR에 체크리스트 ID와 검증 결과를 기록한다. 완료 기준을 충족하면 체크리스트도 갱신한다.
- `git add <파일>`로 필요한 변경만 선택하고 `git diff --cached`로 확인한다.
- 입력 샘플과 의도적으로 보관하는 기준 결과를 추적한다. 임시 출력, 가상환경, 캐시, 비밀값은 커밋에서 제외한다.

## 작업 순서

1. `git status`로 기존 작업을 확인한다. 기존 변경은 먼저 커밋하거나 보관한 뒤 기준 브랜치를 갱신한다.
2. 최신 `main`에서 작업 브랜치를 만든다.
3. 변경과 해당 범위의 검증을 수행하고 커밋한다.
4. 원격에 올릴 때 작업 브랜치를 푸시하고 `main` 대상 PR을 만든다.
5. PR에 변경 이유, 관련 체크리스트 ID, 검증 방법·결과를 적는다. 검토 후 Squash merge로 작업 하나를 커밋 하나로 병합한다.
6. 로컬 `main`을 갱신하고 병합 완료가 확인된 작업 브랜치를 정리한다.

아래는 기존 작업을 정리한 상태에서 시작하는 명령 예시다.

```powershell
git switch main
git pull --ff-only origin main
git switch -c docs/project-checklists

# 문서 작성·확인 후
git add docs/improvement-checklist.md docs/git-workflow.md
git diff --cached
git commit -m "docs: 개선 체크리스트와 Git 작업 규칙 추가"

# 원격에 올릴 준비가 되었을 때
git push -u origin docs/project-checklists
```

첫 구현 작업은 `refactor/project-layout`에서 디렉터리와 경로를 정리하는 것으로 권장한다. 이동 전후 추출 결과와 웹 표시가 같은지 확인한 뒤, 정확도 개선 작업을 이어간다.
