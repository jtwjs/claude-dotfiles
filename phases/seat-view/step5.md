# Step 5: cleanup-scan

> 앞 단계 PR. gh · git · ps를 부르는 셸 함수만 만든다. 상태판 루프 연결은 step 6(열린 PR) · step 7(지울 후보 · 깨우기).

## 읽어야 할 파일

- CLAUDE.md, docs/seat-view-2026-12-05/{PRD,ARCHITECTURE,ADR}.md — ADR-002 「결정」 지울 worktree, PRD 「결정」 gh-poll, ARCHITECTURE 「ADR 문턱을 못 넘은 기술 결정」의 gh 호출 · 머지 대기 PR
- `herdr/seat/seat.py` — Step 3 코어(`parse_worktrees` · `cleanup_candidates` · `verify_running` · `verify_cmds_of`)
- 테스트: `herdr/seat/test_cleanup_scan.py` · `herdr/seat/test_support.py` (검증 세션이 먼저 커밋한다. 가짜 `gh` 만들기와 임시 git 레포 · worktree 만들기 도우미가 들어간다)

## 의도

- 채우는 수용 조건: AC-10 · AC-12(조회 부분) · AC-5(검사 수 읽기) — 진짜 git worktree 다섯에서 조건 넷이 맞는 것만 후보가 되고, gh가 실패하면 실패로 드러나며, 아무것도 지우지 않는다

## 작업

`herdr/seat/seat.py`에 셸 함수를 더한다. 🔴 파이썬 3.9 호환, 표준 라이브러리만. 바깥 명령은 인자 목록으로, 한 호출 10초 제한.

- `conductor_conf() -> Optional[dict]` — `SEAT_CONDUCTOR_CONF`(없으면 `~/.claude/conductor.json`)를 읽어 `{"seat": 실제 경로, "repos": [실제 경로 …]}`. 없거나 깨졌거나 `repos`가 목록이 아니면 None
- `gh_scan(conf: dict, prev: Optional[dict], now: float) -> dict`
  - 레포마다 `gh pr list --state open --json number,title,isDraft,headRefName` (cwd = 레포). 초안이 아닌 것이 머지 대기 PR
  - 레포마다 `git -C <레포> worktree list --porcelain` → `parse_worktrees`
  - 주 worktree가 아니고 브랜치가 있는 worktree마다 `gh pr list --head <브랜치> --state merged --json number,headRefOid,mergedAt --limit 1` (cwd = 레포)
  - worktree마다 `git -C <worktree> status --porcelain` 출력이 비어 있지 않으면 바뀐 파일 있음(추적 안 된 파일 포함)
  - 돌려줌: `{"ok": True, "last_ok": now, "prs": [{"repo": 레포 이름, "number", "title"}], "candidates": [{"repo", "path"}]}`
  - gh가 하나라도 실패하면(종료 0이 아님 · 시간 초과 · JSON 아님 · 실행 파일 없음) `{"ok": False, "last_ok": prev의 last_ok 또는 None, "prs": prev의 prs 또는 [], "candidates": prev의 candidates 또는 []}` — 🔴 실패한 바퀴에는 후보를 새로 늘리지 않는다
  - git이 실패한 레포는 그 레포만 건너뛴다
- `verify_count(conf: dict) -> tuple[int, int]` — (도는 검사 수, 상한). 프로세스 목록은 `CLAUDE_VERIFY_PS` 파일이 있으면 그 줄들, 없으면 `ps -Ao pid=,ppid=,command=`. 명령은 레포마다 `.claude/harness.json`을 `verify_cmds_of`로 읽어 합친다. 상한은 `CLAUDE_VERIFY_MAX`(1 미만 · 숫자 아님이면 2)
- 🔴 이 함수들은 파일 · 폴더 · worktree를 지우거나 바꾸지 않는다

가린 샘플(가짜 gh가 내는 꼴)

```json
[{"number": 186, "title": "정리 줄", "isDraft": false, "headRefName": "feature/x"}]
[{"number": 12, "headRefOid": "2222222222222222222222222222222222222222", "mergedAt": "2026-12-05T01:00:00Z"}]
```

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과(git이 없으면 건너뜀)
- 엣지 5축(`herdr/seat/test_cleanup_scan.py`):
  - 빈 값·경계: `test_지휘_설정이_없으면_None이다` · `test_열린_PR이_없으면_머지_대기가_0이다`
  - 비정상 입력: `test_gh가_JSON이_아닌_글을_내면_실패로_본다` · `test_깨진_harness_json은_늘_세는_명령만_쓴다`
  - 실패 경로: `test_gh가_실패하면_ok가_거짓이고_후보를_새로_늘리지_않는다` · `test_git이_실패한_레포는_건너뛴다`
  - 상태 전이: `test_gh가_다시_성공하면_마지막_성공_시각이_바뀐다`
  - 동시성: 해당 없음: 상태판 하나가 차례로 부른다
  - 그 밖: `test_worktree_다섯_중_조건_넷이_다_맞는_것만_후보다` · `test_주_worktree는_늘_빠진다` · `test_스캔_뒤에도_모든_worktree_폴더가_남아_있다` · `test_초안_PR은_머지_대기가_아니다` · `test_가짜_ps_목록으로_검사_1_상한_2를_센다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. ARCHITECTURE 「불변 규칙」(지우지 않음 · gh 실패 바퀴에 후보 안 늘림 · 주 worktree · 지휘 자리 빼기)과 대조한다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정 · `conductor.json`)를 읽지 않는다. 손으로 돌려 볼 때도 `SEAT_CONDUCTOR_CONF`를 임시 파일로 둔다.
- 진짜 `gh`로 GitHub를 부르지 않는다(테스트 · 손 시험 모두 가짜 `gh`).
