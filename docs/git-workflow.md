# 커밋·브랜치 전략

작성일: 2026-11-30

최종 갱신: 2026-12-04. 사용자 요청에 따라 **완료한 작업 단위마다 검증 후 즉시 커밋**한다. 다음 작업까지 미커밋 변경을 누적하지 않으며, 별도 커밋 요청을 기다리지 않는다. 에이전트용 규칙은 [AGENTS.md](../AGENTS.md)에도 기록했다.

작은 PoC에 맞춰 `main`과 작업별 짧은 브랜치를 사용한다. 문서는 docs/project-checklists 브랜치의 45b6fac, 구조 정리는 refactor/project-layout 브랜치의 1944c55로 커밋·푸시했다.

관련 작업은 [개선 체크리스트](improvement-checklist.md)의 ID로 연결한다.

## 브랜치

| 브랜치 | 용도 | 예시 |
|---|---|---|
| main | 검증을 마친 실행 가능한 상태 | main |
| codex/<주제> | 앞으로 만드는 에이전트 작업 브랜치의 기본 이름 | codex/kedu-false-positives |
| docs/<주제> | 문서 작성·수정 | docs/project-checklists |
| refactor/<주제> | 동작을 유지하는 코드·구조 정리 | refactor/project-layout |
| fix/<항목-ID>-<주제> | 버그 수정 | fix/imp-13-reset-layout |
| feat/<항목-ID>-<주제> | 새 기능 구현 | feat/imp-09-image-upload |
| test/<항목-ID>-<주제> | 평가 자료·테스트 추가 | test/imp-01-map-fixtures |
| chore/<주제> | 의존성·개발 환경 설정 | chore/python-dependencies |

브랜치 하나는 검토 가능한 작업 하나를 다룬다. 밀접한 항목은 함께 처리할 수 있다. 예를 들어 Reset 복원과 중복 이벤트 수정은 IMP-13·IMP-14를 함께 연결한다. 디렉터리 정리와 추출 알고리즘 변경은 별도 브랜치로 진행한다. 선행 작업이 아직 main에 병합되지 않았다면 그 브랜치에서 후속 브랜치를 만들 수 있다. 이번 구현은 docs/project-checklists → refactor/project-layout → fix/p0-extraction-accuracy 순으로 이어지며, 최종 PR에서 선행 커밋을 함께 검토한다.

위 `docs/`, `fix/`, `test/` 등의 이름은 기존 브랜치와 일반 용도 예시다. 새 에이전트 브랜치는 `codex/` 접두사를 기본으로 사용한다. 기존 PR을 갱신할 때는 연결된 브랜치를 유지한다.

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
- 완료한 작업 단위의 검증이 통과하면 바로 커밋하고 짧은 해시·검증 결과를 보고한다. 검증 실패 시 완료로 표시하지 않고 실패 원인을 남긴다.
- 파일 이동과 필요한 경로 수정은 같은 커밋에 담아 실행 가능한 상태를 유지한다.
- 커밋 본문이나 PR에 체크리스트 ID와 검증 결과를 기록한다. 완료 기준을 충족하면 체크리스트도 갱신한다.
- `git add <파일>`로 필요한 변경만 선택하고 `git diff --cached`로 확인한다.
- 입력 샘플과 의도적으로 보관하는 기준 결과를 추적한다. 임시 출력, 가상환경, 캐시, 비밀값은 커밋에서 제외한다.
- 외부 행사 지도는 `data/external/manifest.json`과 수집 스크립트를 추적한다. 재배포 조건이 확인되지 않은 다운로드 원본·렌더·미리보기는 로컬에 보관하고 커밋에서 제외한다.
- Python 소스는 `.gitattributes`로 LF를 고정한다. 평가 기록에 해시를 남긴 단계 분리 실험(`*_ablation.py`)과 참조 JSON은 기존 CRLF 파일도 포함하므로 줄바꿈 변환을 금지해 당시 바이트와 해시를 보존한다.
- 푸시·PR 갱신은 요청의 권한 범위에서 수행한다. 완료한 작업의 로컬 커밋은 기본 절차지만, 자동 병합이나 이후 모든 작업의 원격 게시까지 포함하지 않는다.

## 작업 순서

1. `git status`로 기존 작업을 확인한다. 기존 변경은 먼저 커밋하거나 보관한 뒤 기준 브랜치를 갱신한다.
2. 최신 `main`에서 작업 브랜치를 만든다.
3. 변경과 해당 범위의 검증을 수행하고 커밋한다.
4. 원격에 올릴 때 작업 브랜치를 푸시하고 `main` 대상 PR을 만든다.
5. PR 제목·본문을 최종 구현과 최신 평가에 맞게 갱신한다. 여러 독립 작업의 커밋 이력을 보존할 필요가 있으면 merge/rebase 방식을 선택하고, 작업 하나인 PR은 Squash merge를 사용할 수 있다. 병합은 별도 요청·검토 뒤에 수행한다.
6. 로컬 `main`을 갱신하고 병합 완료가 확인된 작업 브랜치를 정리한다.

아래는 기존 작업을 정리한 상태에서 시작하는 명령 예시다.

```powershell
git switch main
git pull --ff-only origin main
git switch -c codex/project-checklists

# 문서 작성·확인 후
git add docs/improvement-checklist.md docs/git-workflow.md
git diff --cached
git commit -m "docs: 개선 체크리스트와 Git 작업 규칙 추가"

# 원격에 올릴 준비가 되었을 때
git push -u origin codex/project-checklists
```

2026-12-04 이력 정리는 기존 `fix/p0-extraction-accuracy` 브랜치와 [PR #2](https://github.com/typ0squir/venue-map-extraction-poc/pull/2)에 모은다. 그동안의 미커밋 변경은 저장된 평가 당시 소스와 대조해 작업별 커밋으로 나누며, 과거에 커밋했던 것처럼 날짜나 평가 보고서를 바꾸지 않는다. 상세 목록과 검증은 [커밋 정리 기록](commit-consolidation-2026-12-04.md)에 기록한다.
