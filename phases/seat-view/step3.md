# Step 3: board-rules

> 앞 단계 PR. 상태판 판정 규칙 코어만 만든다(입출력 없음). 루프 연결은 step 6 · 7.

## 읽어야 할 파일

- CLAUDE.md, docs/seat-view-2026-12-05/{PRD,ARCHITECTURE,ADR}.md — ADR-002 「결정」 질문 대기 예외 · 지울 worktree, PRD 「결정」 idle-wake-metric · cleanup-line · new-question-alert, ARCHITECTURE 「상태 관리 규약」 「ADR 문턱을 못 넘은 기술 결정」의 헛깨움 창
- `herdr/seat/seat.py` — `Board.tick`(구간 · 시간 초과 · `TIMEOUT_STATES`) · `_record` · `_utc_epoch` · `_epoch_of`
- 하네스 검사 수 규칙 원문(값을 옮겨 적지 말고 규칙만 따른다): `~/.claude/plugins/cache/jtwjs-plugins/claude-harness/0.56.0/hooks/lib/verify_busy.py` — `verify_cmds` · `TRIVIAL` · `_HEAD` · `_HEAD_PATH` · `_hit` · `running`(조상 중복 빼기) · `limit`
- 테스트: `herdr/seat/test_core_board_rules.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-5(검사 수) · AC-10(판정) · AC-22(시간 초과 예외) · AC-26(새 질문 고르기) · AC-27(헛깨움 판정) — 루프가 부를 판정을 시각 · 내용을 인자로 받는 함수로 고정한다

## 작업

🔴 파이썬 3.9 호환, 표준 라이브러리만. 모두 입출력 없는 함수다.

1. 질문 대기 예외 — `Board.tick(agents, now, tracks=None, waiting=None, restarts=None)`
   - `waiting`: 열린 질문이 있는 칸 이름 집합. 그 칸이 idle · done · unknown 구간이면 시간 초과로 깨우지 않는다(알림 · `_pending` 없음). blocked 구간의 승인 창 알림 · 시간 초과는 그대로다
   - `restarts`: 칸 이름 → 그 트랙 질문이 닫힌 시각. 시간 초과는 `now - max(구간 시작, 닫힌 시각) >= timeout_s`로 잰다
   - `t.rows` 항목에 `"waiting": bool`을 더한다. 두 인자가 None이면 지금 동작 그대로
2. 새 질문 고르기 — `new_alerts(seen: set, open_qs: list[dict], first: bool) -> tuple[list[dict], set]`
   - 처음 본 이름표 중 `blocks`가 참인 질문 목록과 새 `seen`을 돌려준다
   - `first`가 참이면(상태판 첫 바퀴) 목록은 비우고 열린 이름표를 모두 `seen`에 넣는다
3. 헛깨움 — `transcript_events(line: str) -> list[dict]`와 `wake_verdicts(wakes: list[float], events: list[dict], readable: bool) -> dict`
   - `transcript_events`: 대화 기록 한 줄에서 `{"at": epoch, "kind": "tool"|"end", "name": 도구 이름, "command": Bash 명령 또는 ""}` 목록. `type`이 assistant가 아니거나 `isSidechain`이 참이면 빈 목록. `message.content`의 `tool_use`마다 tool 하나, `message.stop_reason == "end_turn"`이면 end 하나
   - 할 일 있던 도구: 이름이 `SendMessage`, 또는 이름이 `Bash`이고 명령이 정규식 `\bseat\.py\s+(ask|track)\b` · `\bherdr\s+pane\s+close\b`에 맞음
   - `wake_verdicts`: wakes(오늘 넣은 timeout 시각들)마다 그 시각 뒤 첫 end까지의 tool을 본다. 할 일 있던 도구가 있으면 할 일 있음, end가 있고 없으면 헛깨움, end가 아직 없거나 `readable`이 거짓이면 판정 못 함. 돌려줌 `{"today": len(wakes), "idle": 헛깨움 수, "unknown": 판정 못 함 수}`
4. 지울 후보 — `parse_worktrees(porcelain: str) -> list[dict]`와 `cleanup_candidates(worktrees, merged: dict, dirty: set, seat_dir: str) -> list[dict]`
   - `parse_worktrees`: `git worktree list --porcelain` 글 → `{"path", "head", "branch"(refs/heads/ 뗀 이름 또는 None), "locked": bool, "main": bool(첫 항목)}` 목록
   - `cleanup_candidates`: 다 맞을 때만 후보 — 주 worktree가 아님 · `path != seat_dir` · 잠기지 않음 · `path`가 `dirty`에 없음 · `branch`가 `merged`(브랜치 → 머지된 PR의 `headRefOid`)에 있고 `head`와 같음
5. 검사 수 — `verify_running(ps_rows: list[tuple[int, int, str]], cmds: list[str]) -> int`와 `verify_cmds_of(harness_json_text: Optional[str]) -> list[str]`
   - 하네스 `verify_busy.py`의 `verify_cmds` · `_real` · `_hit` · `running`과 같은 규칙(같은 결과를 내야 한다). 늘 세는 명령 셋(`pnpm verify` · `pnpm run verify` · `npm run verify`)도 같다

가린 샘플

```text
worktree /tmp/r/repo
HEAD 1111111111111111111111111111111111111111
branch refs/heads/main

worktree /tmp/r/repo-feat
HEAD 2222222222222222222222222222222222222222
branch refs/heads/feature/x
locked 다른 세션이 씀

worktree /tmp/r/repo-det
HEAD 3333333333333333333333333333333333333333
detached
```

```json
{"type":"assistant","timestamp":"2026-12-05T07:00:05.000Z","isSidechain":false,"message":{"id":"msg_A","stop_reason":"tool_use","content":[{"type":"tool_use","id":"t1","name":"Bash","input":{"command":"python3 ~/.config/herdr/seat/seat.py ask --track demo"}}],"usage":{"output_tokens":10}}}
{"type":"assistant","timestamp":"2026-12-05T07:00:09.000Z","isSidechain":false,"message":{"id":"msg_B","stop_reason":"end_turn","content":[{"type":"text","text":"끝"}],"usage":{"output_tokens":5}}}
```

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과
- 엣지 5축(`herdr/seat/test_core_board_rules.py`):
  - 빈 값·경계: `test_답을_적고_14분_뒤에는_깨우지_않고_15분이면_깨운다` · `test_오늘_깨움이_없으면_셋_다_0이다`
  - 비정상 입력: `test_JSON이_아닌_대화_기록_줄은_빈_목록이다` · `test_곁가지_대화_줄은_세지_않는다`
  - 실패 경로: `test_대화_기록을_못_읽으면_판정_못_함으로_센다` · `test_응답_끝이_아직_없으면_판정_못_함이다`
  - 상태 전이: `test_열린_질문의_트랙은_idle_20분이어도_깨우지_않는다` · `test_답_대기여도_blocked_알림은_그대로_난다` · `test_상태판_첫_바퀴에는_열린_질문으로_울리지_않는다` · `test_트랙을_멈추는_새_질문만_한_번_고른다`
  - 동시성: 해당 없음: 순수 함수
  - 그 밖: `test_조건_넷이_다_맞는_worktree만_지울_후보다` · `test_주_worktree와_지휘_자리_폴더는_늘_빠진다` · `test_SendMessage를_부른_깨움은_할_일_있음_글만_답한_깨움은_헛깨움이다` · `test_검사_수는_하네스_규칙과_같게_조상_중복을_뺀다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. ADR-002 「결정」 질문 대기 예외 · 지울 worktree와 대조한다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)를 읽지 않는다. 예외: 위 「읽어야 할 파일」의 하네스 플러그인 파일 하나.
- 하네스 파일을 import · 실행하지 않는다(설치본 경로 · 버전이 바뀐다). 규칙만 옮긴다.
