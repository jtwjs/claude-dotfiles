# Step 6: board-loop-questions

> 앞 단계 PR. 상태판 루프가 질문 파일 · gh 열린 PR · 단계 · 검사 수를 읽어 새 상태판을 그리고 `board.json`을 쓴다. 탭 줄 명령 `bar`도 여기서 만든다. 칸 메타데이터 · cleanup 깨움 · 헛깨움은 step 7.

## 읽어야 할 파일

- CLAUDE.md, docs/seat-view-2026-12-05/{PRD,ARCHITECTURE,ADR}.md — ARCHITECTURE 「데이터 흐름」 「상태 관리 규약」 「요청 하나 따라가기」, ADR-002 「결정」 질문 대기 예외 · `board.json`, 설계서 「10. 상세 설계」 상태판 한 바퀴 순서 · `board.json`
- `herdr/seat/seat.py` — `BoardLoop`(`_once` · `_notify` · `_render` · `_header`) · `cmd_board` · `cmd_up`(상태판 명령 만들기) · Step 1 질문 코어 · Step 2 `render_board` · `phase_text` · Step 3 `Board.tick(waiting, restarts)` · `new_alerts` · Step 5 `conductor_conf` · `gh_scan` · `verify_count`
- 테스트: `herdr/seat/test_board_questions_herdr.py` · `herdr/seat/test_bar.py` · `herdr/seat/test_board_herdr.py`(옛 머리 줄 기대를 새 꼴로 고침) · `herdr/seat/test_support.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-3 · AC-9 · AC-22 · AC-26 — 지휘가 쓴 질문이 다음 바퀴에 Finn 차례 · 탭 줄 수 · 알림 · 시간 초과 예외로 이어진다

## 작업

🔴 파이썬 3.9 호환, 표준 라이브러리만.

1. `board` · `up`에 `--gh-interval`(초, 소수, 기본 300)을 더하고 `up`은 상태판 명령에 그대로 넘긴다
2. `BoardLoop._once` 한 바퀴(설계서 「10. 상세 설계」 순서 중 1 · 2 · 3 · 4 · 5(열린 PR만) · 6 · 7 · 10(메타데이터 빼고))
   - 질문 파일(`<상태 폴더>/questions.jsonl`)을 읽어 `questions_state` → 열린 질문
   - 열린 질문의 `track`과 장부 시작 줄의 `track`이 같은 칸 이름들 = `waiting`. 닫힌 질문의 닫힌 시각 중 트랙마다 가장 늦은 것을 그 트랙 칸 이름들에 = `restarts`
   - `board.tick(agents, now, tracks=…, waiting=…, restarts=…)`
   - `new_alerts`로 고른 질문마다 `_notify("결정 대기", "<이름표> <트랙>: <제목>")`. 첫 바퀴는 `first=True`
   - `conductor_conf()`가 있고 마지막 gh 조회 뒤 `--gh-interval`이 지났으면 `gh_scan`(이전 결과를 넘김). 결과는 메모리에 둔다
   - 트랙마다 장부 `cwd`의 `phases/*/index.json`을 (수정 시각, 글)로 읽어 `phase_text`
   - `verify_count(conf)`
   - 모형을 만든다(설계서 「10. 상세 설계」 `board.json` 꼴 + `repo_prefixes`(지휘 설정 레포 폴더 이름) + 트랙 항목에 `name`(칸 이름) · `worktree`(장부 `cwd`, 홈은 `~`)). `wakes.today`는 `wake.jsonl`에서 오늘(로컬 자정 뒤) `kind == "delivered"`이고 `wake` 키가 없는 줄 수, `idle` · `unknown`은 0(step 7이 채운다)
   - 질문 파일 못 읽는 줄이 있으면 `warnings`에 `질문 파일 n줄 못 읽음`
   - `<상태 폴더>/board.json`에 쓴다: 같은 폴더 임시 파일에 쓰고 `os.replace`
   - 화면은 `render_board(model, width)`. 옛 `render` · `_render` · `_header`는 쓰지 않게 되면 지운다
   - 🔴 지금 동작(장부 닫기 · 깨우는 줄 넣기 · 미룸 · 입력 줄 읽기 · 토큰)은 그대로다
3. 하위 명령 `bar` (herdr를 부르지 않는다 — `main`의 herdr 칸 밖 검사보다 먼저 처리)
   - `<상태 폴더>/board.json`을 읽어 `Finn <finn 수> · 깨움 <wakes.today> · <HH:MM(at)>` 한 줄. 쓴 시각이 10초보다 오래됐으면 끝에 ` · 상태판 <n>분 전`
   - 파일이 없거나 못 읽으면 `seat -`. 늘 종료 0

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과(통합은 herdr · cc가 없으면 건너뜀)
- 엣지 5축:
  - 빈 값·경계: `test_board_json이_없으면_bar가_seat_대시를_낸다` · `test_Finn_차례가_없으면_없음_한_줄이다`
  - 비정상 입력: `test_깨진_board_json이면_bar가_seat_대시를_낸다` · `test_질문_파일에_못_읽는_줄이_있으면_머리_줄에_개수가_있다`
  - 실패 경로: `test_오래된_board_json이면_bar에_상태판_몇_분_전이_붙는다`
  - 상태 전이: `test_열린_질문의_트랙은_시간_초과로_깨우지_않고_답하면_다시_센다` · `test_트랙을_멈추는_새_질문만_알림이_한_번_난다` · `test_상태판을_다시_켜도_이미_있던_질문으로_울리지_않는다`
  - 동시성: 해당 없음: 상태판 하나가 바꿔 쓰고, 읽는 쪽은 `os.replace`로 반쯤 쓴 파일을 보지 않는다
  - 그 밖: `test_blocked_질문_PR이_Finn_차례에_한_줄씩_있다` · `test_bar는_herdr를_부르지_않고_Finn_깨움_한_줄을_낸다` · `test_상태판이_board_json을_쓴다`
- 테스트 파일: 「빈 값 · 비정상 · 실패」의 `bar` 셋은 `test_bar.py`, 나머지는 `test_board_questions_herdr.py`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. ARCHITECTURE 「요청 하나 따라가기」 3~6 · 9와 대조한다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정 · `conductor.json`)를 읽지 않는다. 손으로 돌려 볼 때도 `SEAT_*` · `CLAUDE_VERIFY_PS`를 임시 경로로 둔다.
- 🔴 사용자 herdr 기본 세션 · 실제 지휘 · 상태판 칸에 명령을 보내지 않는다. 진짜 `gh`로 GitHub를 부르지 않는다. 손으로 돌릴 때 OS 알림을 띄우지 않으려면 `SEAT_NOTIFY_LOG`를 둔다.
- 상태판은 질문 파일에 쓰지 않는다.
