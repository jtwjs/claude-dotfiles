# Step 2: drop-question-file

## 읽어야 할 파일

- CLAUDE.md, docs/seat-panel-2026-12-06/{PRD,ARCHITECTURE,ADR}.md (ADR-003)
- `herdr/seat/seat.py` — `LABEL_RE` · `questions_state` · `open_questions` · `next_label` · `validate_ask` · `new_alerts` · `BoardLoop._questions` · `BoardLoop._once`(질문 · 알림 부분) · `cmd_ask` · `_open_ask` · `cmd_answer` · `cmd_withdraw` · `cmd_label` · `_questions_path` · `_questions` · `LOCAL_CMDS` · `_parser` · `Viewer`(`q_path` · `questions` · `_detail`)
- 옛 테스트: `test_questions.py`(지움) · `test_board_questions_herdr.py`(지움, 상태판 board.json 테스트는 `test_board_herdr.py`에 옮김) · `test_core_board_rules.py`(`new_alerts` 테스트 뺌) · `test_view_app.py`(질문 자세히 테스트 뺌)
- 새 테스트: `herdr/seat/test_question_drop.py` · `herdr/seat/test_question_drop_herdr.py`(상태판 바퀴, 이름 붙인 herdr 세션)

## 의도

- 채우는 수용 조건: AC-35 · AC-36 — 질문 창고는 Inbox 하나다(ADR-003 결정할 것 3). 질문 파일은 사용자 기록이라 지우지 않고 읽지만 않는다

## 작업

1. 지운다: `LABEL_RE` · `questions_state` · `open_questions` · `next_label` · `validate_ask` · `new_alerts` · `cmd_ask` · `_open_ask` · `cmd_answer` · `cmd_withdraw` · `cmd_label` · `_questions_path` · `_questions` · `BoardLoop._questions` · `BoardLoop._seen` · `_first`, 파서의 `ask` · `answer` · `withdraw` · `label`, `LOCAL_CMDS`의 네 항목
2. `BoardLoop._once`: 질문 파일을 읽지 않는다. 이 step에서는 `tick(..., waiting=set(), restarts={})`로 넘기고(답 대기는 step 7이 Inbox로 채운다), 「결정 대기」 알림을 내지 않는다. `finn`에는 질문 항목을 넣지 않는다(승인 · PR은 그대로)
3. `Viewer`: 질문 파일을 읽지 않는다. 자세히에서 질문 항목은 `board.json`의 글만 보인다
- 🔴 질문 파일(`<상태 폴더>/questions.jsonl`)을 지우거나 바꾸는 코드를 쓰지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_question_drop.py` · 상태 전이는 `test_question_drop_herdr.py`):
  - 빈 값·경계: `test_질문_명령_넷은_인자_오류다`
  - 비정상 입력: `test_질문_명령을_불러도_질문_파일이_생기지_않는다`
  - 실패 경로: 해당 없음: 지우기만 하는 step
  - 상태 전이: `test_열린_질문이_있어도_상태판은_답_대기로_보지_않고_파일을_그대로_둔다`
  - 동시성: 해당 없음: 지우기만 하는 step

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-panel-2026-12-06/ARCHITECTURE.md` 「경계 · 의존 방향」 · 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-panel/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · ADR 본문 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
