# 누적 작업 커밋 정리 — 2026-12-04

기존 `79a84b3` 이후 로컬에 누적된 지도 수집·정답·평가·추출 개선을 **9개 작업 단위**로 정리한다. 기존 `fix/p0-extraction-accuracy` 브랜치와 [PR #2](https://github.com/typ0squir/venue-map-extraction-poc/pull/2)를 이어 사용한다. 초기 커밋 5개를 포함하면 PR은 총 14개 커밋이다.

과거에 커밋했던 것처럼 날짜를 소급하거나 평가 기록을 덮어쓰지 않았다. 저장된 단계별 소스를 Git 스테이징 영역에 넣어 각 단계의 실행 가능한 상태를 만들었고, 현재 작업 파일과 기존 보고서는 보존했다. 단일 파일을 목적 없이 쪼개지 않고 해당 구현·검사·전후 기록을 묶었다.

## 작업별 커밋

| 순서 | 커밋 | 작업 단위 | 해당 단계 Python 검사 |
|---:|---|---|---:|
| 1 | [6a69075](https://github.com/typ0squir/venue-map-extraction-poc/commit/6a690758a75eac8bc5ad4f6a5c5ad3776ce5c68d) | test: 개발·평가 지도 60개 출처와 분리 검증 추가 | 10개 통과 |
| 2 | [fe05cbc](https://github.com/typ0squir/venue-map-extraction-poc/commit/fe05cbce380bbbbabeaedd8764e921b41989aeb5) | test: 개발 지도 정답과 v3 재채점·오류 분석 기록 추가 | 18개 통과 |
| 3 | [f84d52f](https://github.com/typ0squir/venue-map-extraction-poc/commit/f84d52fb6fda92da390f5167010ef048ebf74cf8) | fix: 혼합 크기 부스 경계와 문자 후보 필터링 개선 | 31개 통과 |
| 4 | [38c07c7](https://github.com/typ0squir/venue-map-extraction-poc/commit/38c07c745e165d67b1906886194f8f3f919b8487) | fix: 색 테두리·옅은 채움 복원과 문서 잡음 억제 | 61개 통과 |
| 5 | [5f0b1b1](https://github.com/typ0squir/venue-map-extraction-poc/commit/5f0b1b1a35915c06e1b249cb4d1969cac810d6d0) | fix: 글자에 분리된 부스와 약한 색 테두리 복원 | 69개 통과 |
| 6 | [ba37563](https://github.com/typ0squir/venue-map-extraction-poc/commit/ba375635c3952a7046e37eeb716f7a0defee3dcb) | fix: 원본 채움 근거로 K-PET 실제 부스 후보 보호 | 79개 통과 |
| 7 | [7067aca](https://github.com/typ0squir/venue-map-extraction-poc/commit/7067aca075f807f2cd9e2c30b3c887f7c8b0126c) | fix: 후보 정리 후 B-13·D-08 결손 채움 재시도 | 87개 통과 |
| 8 | [ccd3977](https://github.com/typ0squir/venue-map-extraction-poc/commit/ccd3977f83b845e1e04070a4a3a620e1e94ce71f) | feat: 반복 외곽선 부스 복구와 v3 개발 30개 재평가 | 98개 통과 |
| 9 | 이 문서와 함께 생성하는 문서 커밋 | 최신 README·평가·체크리스트·PR 범위와 작업별 커밋 규칙 | 8번과 실행 소스·검사 동일 |

2번은 평가·정답을 현재 검수 기준으로 묶은 작업이다. 그 안의 과거 비교·검수 기록이 같은 시점에 새로 실행됐다는 의미는 아니다. 4번은 서로 연결된 색 영역 처리 단계의 누락 복구·테두리·문서 잡음·옅은 채움을 함께 포함하며, 세부 전후 비교 보고서는 각각 보존한다.

## 검증

- 커밋할 파일만 별도 폴더로 꺼내 Python 검사를 실행했다. 최종 구현의 **98개 검사**, 별도 Node **6개 검사**가 통과했다. 원본·축소·확대·밝기·JPEG 변형의 30개 대응과 겹침 0을 유지했다.
- 마지막 문서 커밋은 구현·검사를 바꾸지 않는다. 8번과 실행 파일이 같음을 확인하고 같은 검사 결과를 적용한다.
- 평가 소스를 기록한 6개 구현 커밋의 패키지 전체 SHA-256을 당시 보고서와 대조했다. 최신 소스 10개도 모두 일치한다.
- 출처·주석·평가 JSON **93개**의 Git 저장 바이트가 로컬 원본과 같다. 매니페스트 SHA-256은 `43a1e881662f9a5797e4782d01db57a9da42a845af3135a364583d3f850b7174`를 유지한다. JSON과 단계 분리 실험 스크립트의 기존 CRLF도 보존하도록 Git 속성을 지정했다.
- 외부 다운로드 원본·렌더·미리보기와 `outputs/`는 Git에 추가하지 않았다. 의도적으로 보관하는 출처·정답·평가 수치·검수 결정·재현 코드를 포함했다.

로컬 검사 로그: `outputs/commit-review-2026-12-04/01-python.txt`부터 `08-python.txt`, `08-node.txt`. 이 임시 로그·검사 사본은 Git 제외 대상이다. 커밋 후 해당 상태에서 아래 명령으로 검사를 재현할 수 있다.

```powershell
python -m unittest discover -s tests -v
node --test tests/test_editor.cjs
```

### 평가 소스와 Git 이력 대응

| 구현 커밋 | 동일 소스 해시를 확인한 실행 기록 |
|---|---|
| `f84d52f` | [development-candidate-filter-2026-12-01.json](../data/evaluations/development-candidate-filter-2026-12-01.json) |
| `38c07c7` | [development-pale-fill-2026-12-02.json](../data/evaluations/development-pale-fill-2026-12-02.json) |
| `5f0b1b1` | [development-fragment-recovery-2026-12-02.json](../data/evaluations/development-fragment-recovery-2026-12-02.json) |
| `ba37563` | [development-text-candidate-protection-2026-12-03.json](../data/evaluations/development-text-candidate-protection-2026-12-03.json) |
| `7067aca` | [development-deferred-fill-2026-12-03.json](../data/evaluations/development-deferred-fill-2026-12-03.json) |
| `ccd3977` | [development-outline-recovery-2026-12-03.json](../data/evaluations/development-outline-recovery-2026-12-03.json) |

과거 보고서의 `extractor_commit`은 실행 당시 HEAD인 `79a84b3`를 기록한다. 당시 구현 변경이 미커밋 상태였으므로 그 값만으로 평가 코드를 재현하면 안 된다. 보고서의 `source_hashes`와 위 구현 커밋의 실제 파일을 함께 확인한다. 이번 이력 정리는 평가를 새로 실행한 것으로 계산하지 않으며, 당시 결과·시간·정답·추출 옵션을 유지한다.

## PR과 최신 상태

PR #2의 제목·본문은 초기 원본 1장 검증에서 전체 개발 30개 v3 평가 범위로 갱신한다. 기존 README 초안 [PR #1](https://github.com/typ0squir/venue-map-extraction-poc/pull/1)은 현재 README·평가 문서로 대체하여 닫고, 브랜치와 대화 이력은 보존한다. PR #2는 검토용 Draft 상태를 유지하며 자동 병합하지 않는다.

최신 IoU 0.85 결과는 전체 TP/FP/FN **3,662/693/1,516**, 지도별 평균·합산 F1 **58.78%·76.83%**, 외부 29개 평균·합산 F1 **57.36%·76.68%**다. 추출 성공 29·실패 1(cfDNA), 엄격 통과 2/30이다. 이는 개발용 결과이며 독립 검수·별도 평가용 30개 검증은 남아 있다. [전체 전후 비교](outlined-booth-recovery.md)의 새 FP 25건과 남은 작업을 포함해 PR에 반영한다.

## 앞으로의 작업

[AGENTS.md](../AGENTS.md)와 [커밋·브랜치 전략](git-workflow.md)에 사용자 요청을 반영했다. 작업 단위를 완료하면 해당 검증과 전후 문서를 정리하고 **커밋한 뒤 다음 작업**으로 넘어간다. 최종 응답에 커밋 해시를 남긴다. 푸시·PR 갱신·병합은 해당 요청의 권한 범위를 따른다.
