# Step 2: board-alt-screen

## 읽어야 할 파일

- CLAUDE.md, docs/seat-read-2026-12-06/{PRD,ARCHITECTURE}.md — 설계서 `DESIGN-DOC.md` 「10. 상세 설계」 `cmd_board` 절
- `herdr/seat/seat.py` — `cmd_board` · `board_frame`(step 1) · `cmd_view`의 대체 화면 켜기 · 되돌리기(`finally`) · `_write_all`
- 테스트(검증 세션이 더함): `herdr/seat/test_board_herdr.py`

## 의도

- 채우는 수용 조건: AC-9 — 상태판이 바퀴마다 지난 기록에 같은 묶음을 쌓지 않게 대체 화면에서 그린다
- `tdd: false` — 이유: 지금 코드로는 반복을 재현하지 못한다(시험 세션에서 칸을 4줄로 낮춰도 1벌). 실패하는 테스트를 만들 수 없어, 검증 세션이 회귀 지킴이 테스트(`test_상태판이_여러_바퀴_돌아도_지난_기록에_머리_줄이_한_번이다`)를 먼저 커밋하고 그 커밋을 넘긴다

## 작업

셸 `cmd_board`만 바꾼다.

1. 루프 전에 `ESC[?1049h ESC[?25l`(대체 화면 · 커서 숨김)을 쓴다
2. 바퀴마다 `board_frame(loop.once(time.time(), width), rows)`를 `_write_all`로 stdout fd에 쓴다. width는 지금처럼 칸 폭 - 1(최소 20), rows는 `shutil.get_terminal_size`의 줄 수(최소 3). `ESC[H ESC[2J`는 더 쓰지 않는다
3. Ctrl-C · 예외로 끝날 때(`finally`) `ESC[0m ESC[?25h ESC[?1049l`을 쓴다. 쓰다 실패(OSError)해도 조용히 끝낸다
- 🔴 상태판 바퀴(`BoardLoop.once`)와 간격은 바꾸지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 회귀 지킴이(`herdr/seat/test_board_herdr.py`, 구현 전에도 통과한다):
  - 빈 값·경계: 해당 없음: 트랙 없는 seat로 도는 아래 테스트 하나가 경계(트랙 0)를 겸한다
  - 비정상 입력: 해당 없음: 입력을 받지 않는다
  - 실패 경로: 해당 없음: 쓰기 실패는 칸이 닫힐 때뿐이라 시험 세션에서 재현하지 않는다
  - 상태 전이: `test_상태판이_여러_바퀴_돌아도_지난_기록에_머리_줄이_한_번이다`
  - 동시성: 해당 없음

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-read-2026-12-06/ARCHITECTURE.md` 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-read/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
