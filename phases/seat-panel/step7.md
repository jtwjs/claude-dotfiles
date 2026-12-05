# Step 7: board-inbox-loop

## 읽어야 할 파일

- CLAUDE.md, docs/seat-panel-2026-12-06/{PRD,ARCHITECTURE,ADR}.md (ADR-003) — 설계서 「10. 상세 설계」 셸 `BoardLoop._once` · `board.json`, 「8. 상황별 동작」
- `herdr/seat/seat.py` — `BoardLoop`(`__init__` · `_once` · `_bare_model` · `_notify`) · `Board.tick`(waiting · restarts) · `conductor_conf` · step 3 `track_phase` · step 4 `inbox_load` · step 5 `link_threads` · `local_midnight`
- 옛 테스트: `test_board_herdr.py`(board.json 칸 단언) · `test_bar.py`
- 새 테스트: `herdr/seat/test_board_inbox_herdr.py`(이름 붙인 herdr 세션 + 가짜 Inbox 폴더 `SEAT_INBOX_DIR`)

## 의도

- 채우는 수용 조건: AC-18 · AC-19 · AC-20 · AC-21 · AC-37, board.json 새 꼴(ADR-003 결정할 것 5) — 답 대기와 「결정 대기」 알림을 Inbox 기준으로

## 작업

1. `conductor_conf()` 결과에 `"vault"`(설정 `secondBrain.path`를 `~` 풀고 실제 경로로, 없으면 None)를 더한다
2. `BoardLoop.__init__`: `self._inbox_cache = {}`, `self._repo_of = {}`(worktree → 레포 경로), `self._seen_q = set()`, `self._first_q = True`
3. 트랙 정보(셸, 바퀴마다 열린 장부 트랙마다): 레포 = `git -C <cwd> rev-parse --path-format=absolute --git-common-dir` 출력의 부모 폴더 실제 경로(worktree로 캐시, 실패면 None), 브랜치 = `git -C <cwd> branch --show-current`(실패 · 빈 출력이면 None). 짧은 이름 = `_short_track(track, repo_prefixes)`
4. `inbox = inbox_load(_inbox_dir(), self._inbox_cache)`. 보이는 프로젝트 = root가 지휘 설정 레포 중 하나 또는 지휘 자리(`conf["seat"]`)인 것(실제 경로로 비교). 지휘 설정이 없으면 보이는 프로젝트는 없다
5. `links = link_threads(보이는 프로젝트, 트랙 정보)`
6. 답 대기: 이어진 스레드에 `open`이 있거나 `track_phase(cwd)["blocked"]`가 비지 않은 트랙의 장부 칸 이름들 = waiting. restarts = 트랙마다 (이어진 스레드 `closed_at` 최대, blocked가 지난 바퀴에 있었고 이번 바퀴에 없으면 이번 바퀴 `now` — `self._unblocked_at[트랙]`에 남겨 다음 바퀴에도 쓴다) 중 최대를 그 트랙 칸 이름들에. `tick(..., waiting=..., restarts=...)`
7. 「결정 대기」 알림: 보이는 프로젝트의 사람 몫 질문 중 `stopped`이고 처음 본 id마다 `_notify("결정 대기", "<프로젝트 이름> <스레드 name>: <prompt>")`. 첫 바퀴는 울리지 않고 본 id만 채운다
8. board.json 꼴(설계서 「10. 상세 설계」):
   - `projects`: 지휘 설정 레포 폴더 이름(설정 순서)
   - `tracks[]`에 `"project"`(트랙 레포 폴더 이름 또는 None) · `"thread"`(그 트랙에 이어진 스레드 중 `last_at` 최대의 id 또는 None) · `"step"` · `"blocked"`
   - `threads`: 보이는 프로젝트에서 이어졌거나 사람 몫(open · doc · 열린 PR)이 있는 스레드 `{"id", "project", "name", "track": 이어진 트랙 이름 | None, "last_at"}`. 프로젝트 이름은 레포면 폴더 이름, 지휘 자리면 `"지휘"`
   - `finn`: 스레드마다 `question`(open 질문마다 `prompt` · `since` · `stopped`) · `doc`(`name` · `open`) · `merge`(state가 `"open"`인 PR마다 `ref` · `title`), 승인 창 칸마다 `blocked`(`name` · `minutes`). 모든 항목에 `project` · `thread` · `track`(없으면 None). 옛 질문 항목과 gh 열린 PR 항목은 없다
   - `done_today`: `{"decisions": 보이는 프로젝트 스레드 picked 중 오늘(로컬 자정 뒤) 수, "merges": 0}`(merges는 step 8이 채운다)
   - `inbox`: `{"ok": inbox["ok"], "url": inbox["url"]}`. Inbox 줄을 못 읽었으면 경고 `Inbox <n>줄 못 읽음`, ok 거짓이면 경고 `Inbox 없음`
   - `_bare_model`도 새 칸을 빈 값으로 갖는다
- 🔴 Inbox 자료 · `inbox.json`에 쓰지 않는다. 토큰을 board.json에 쓰지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_board_inbox_herdr.py`):
  - 빈 값·경계: `test_Inbox가_없으면_경고하고_답_대기는_없다`
  - 비정상 입력: `test_못_이은_스레드의_열린_질문은_깨움을_막지_않는다`
  - 실패 경로: `test_Inbox_줄이_깨졌으면_개수_경고와_함께_나머지를_쓴다`
  - 상태 전이: `test_트랙_스레드에_열린_질문이_있으면_깨우지_않고_닫히면_닫힌_시각부터_다시_센다` · `test_blocked_step_트랙은_깨우지_않고_풀리면_그때부터_다시_센다` · `test_Stopped_새_질문은_둘째_바퀴부터_결정_대기_알림_한_번이다`
  - 동시성: 해당 없음: 상태판 한 프로세스
  - 그 밖: `test_board_json에_새_칸이_있고_토큰은_없다`

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-panel-2026-12-06/ARCHITECTURE.md` 「경계 · 의존 방향」 · 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-panel/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · ADR 본문 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
