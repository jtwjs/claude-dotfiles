# Step 5: seat-board

## 읽어야 할 파일

- CLAUDE.md, docs/herdr-seat-2026-12-04/{PRD,ARCHITECTURE,ADR}.md — 특히 ARCHITECTURE 「데이터 흐름」 「상태 관리 규약」 「요청 하나 따라가기」 「파일 줄 꼴」 「테스트용 환경 변수」, PRD 「결정」의 timeout-wake · token-display
- `herdr/seat/seat.py` (Step 2 · 3 코어 · Step 4 셸)
- 테스트: `herdr/seat/test_board_herdr.py` · `herdr/seat/test_support.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-1(실행 부분) · AC-7 · AC-8 · AC-9 · AC-10 · AC-11 · AC-13 · AC-16 — 상태판 루프가 herdr를 읽고, 알리고, 지휘를 깨우고, 장부 합계를 쓰고, 화면을 그린다

## 작업

`herdr/seat/seat.py`에 하위 명령 `board [--session] [--conductor conductor] [--timeout-min 15] [--interval 2]`을 더한다. 판정은 Step 2 `Board`, 계산 · 그리기는 Step 3 함수를 쓴다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.

루프 한 바퀴(`interval`초마다, Ctrl+C로 끝남)

1. `now = time.time()`. `agent list`를 부른다. 실패하면 머리줄에 `herdr 연결 안 됨`을 넣어 그리고 다음 바퀴로(알리지 않는다)
2. `tick = board.tick(agents, now)`
3. 알림: `tick.notifications`마다 OS 알림 + 소리
   - `SEAT_NOTIFY_LOG`가 있으면 osascript · afplay 대신 그 파일에 `{"at","title","body"}` JSON 한 줄을 덧붙인다(테스트용)
   - 없으면 `osascript -e 'on run argv' -e 'display notification (item 2 of argv) with title (item 1 of argv)' -e 'end run' <title> <body>`와 `afplay /System/Library/Sounds/Glass.aiff`를 기다리지 않고 띄운다. 🔴 제목 · 본문을 스크립트 글에 끼워 넣지 않고 인자로 넘긴다
   - osascript가 실패해도 루프는 계속 돈다. 머리줄에 경고를 넣는다
4. `tick.prompt_line`이 있으면 `agent prompt <conductor> <line>`(기다리지 않음) → 결과로 `board.prompt_result(ok, 오류 코드, now)`
5. `tick.records` + `prompt_result` 기록을 `<상태 폴더>/wake.jsonl`에 덧붙인다
6. 장부 합계: `open_tracks(tracks.jsonl 줄)` 중 이름이 지금 `agent list`에 없는 트랙마다, 그 대화 기록으로 `output_tokens`를 세고 `close_record`를 `tracks.jsonl`에 덧붙인다. 상태판을 다시 켜도 같은 세션의 합계 줄이 두 번 생기지 않는다(`open_tracks`가 합계 줄 있는 것을 뺀다)
7. 토큰: 트랙 줄은 장부 시작 줄의 `session_id` · `cwd`로 `<SEAT_CLAUDE_PROJECTS 또는 ~/.claude/projects>/<project_dir(cwd)>/<session_id>.jsonl`의 `output_tokens`. 지휘는 장부의 가장 최근 지휘 시작 줄 세션으로 `output_tokens(…, day_start=local_midnight(now))`. 파일이 없으면 `None`(「?」). 파일 크기 · 수정 시각이 그대로면 다시 읽지 않는다
8. 걸린 시간: 트랙 줄은 `now − started_at`, 장부에 없으면 `None`(「-」)
9. 그리기: 화면을 지우고(`\x1b[H\x1b[2J`) `render(header, rows)`를 쓴다. header는 `seat 상태판 · <HH:MM:SS> · 시간 초과 <N>분 · 지휘 <이름> <상태 또는 없음> · 오늘 출력 <fmt_tokens>` + 경고가 있으면 덧붙임

- `--timeout-min`은 소수를 받는다(테스트는 0.05처럼 짧게). `Board(conductor, timeout_s=timeout_min*60)`
- `--interval`도 소수를 받는다(테스트는 0.5). `up`도 두 값을 소수로 받아 상태판 칸에 그대로 넘긴다(Step 4에서 이미 float)
- 상태판 칸은 `up`이 띄운 것을 테스트가 그대로 쓴다. 그 칸의 `SEAT_*` 환경은 세션 서버에서 물려받는다
- 상태 폴더 · 대화 기록 폴더는 `SEAT_STATE_DIR` · `SEAT_CLAUDE_PROJECTS`(ARCHITECTURE 「테스트용 환경 변수」)

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과(이름 붙인 헤드리스 세션 · 가짜 claude, herdr · cc가 없으면 건너뜀)
- 엣지 5축(`herdr/seat/test_board_herdr.py`):
  - 빈 값·경계: `test_트랙이_없어도_상태판이_머리줄을_그린다` · `test_레포_설정으로_띄운_세션은_herdr_알림이_꺼져_있다`
  - 비정상 입력: `test_대화_기록이_없으면_토큰_칸이_물음표다`
  - 실패 경로: `test_지휘가_working이면_미루고_쉬면_넣는다`
  - 상태 전이: `test_트랙_상태가_바뀌면_3초_안에_상태판에_보인다` · `test_blocked면_알림이_한_번만_난다` · `test_idle_시간_초과면_지휘_칸에_한_줄이_들어간다` · `test_working_시간_초과는_기록만_남는다` · `test_닫힌_트랙은_합계_줄이_한_번만_붙는다_상태판을_다시_켜도`
  - 동시성: 해당 없음: 상태판 하나가 차례로 쓴다(상태판 둘을 동시에 띄우는 일은 범위 밖)
  - 그 밖: `test_트랙_줄에_세션_누적_출력이_머리줄에_지휘_오늘_출력이_보인다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. ARCHITECTURE 「요청 하나 따라가기」 1~8과 대조한다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/herdr-seat/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/` 의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정 · `~/.claude.json`)를 읽지 않는다. 손으로 돌려 볼 때도 `SEAT_*` 환경 변수를 임시 경로로 둔다.
- 🔴 사용자 herdr 기본 세션에 명령을 보내지 않는다. 손으로 돌려 볼 때는 이름 붙인 세션에만 보내고 끝나면 치운다. 손으로 돌릴 때 OS 알림을 띄우지 않으려면 `SEAT_NOTIFY_LOG`를 둔다.
