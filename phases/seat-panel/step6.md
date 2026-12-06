# Step 6: board-left

## 읽어야 할 파일

- CLAUDE.md, docs/seat-panel-2026-12-06/{PRD,ARCHITECTURE,ADR}.md (ADR-003) — 설계서 「3. 전체 구조」 왼쪽 아래 상태판 그림
- `herdr/seat/seat.py` — `render_board`
- 옛 테스트: `test_core_board_render.py`(Finn 차례 테스트를 새 동작으로 고침)
- 새 테스트: `herdr/seat/test_board_left.py`

## 의도

- 채우는 수용 조건: AC-4 · AC-5 — Finn 차례는 오른쪽 칸으로 가고, 트랙끼리 기다림은 트랙 줄 아래 보인다

## 작업

1. `render_board(model, width)`에서 Finn 차례 줄(머리 · 항목 · gh 실패 줄)을 모두 지운다. `model["finn"]` · `model["gh"]`는 읽지 않는다
2. 트랙 줄은 지금 꼴 그대로다. 같은 `track` 값을 가진 줄들 중 마지막 줄 바로 아래에, 그 트랙 항목 `blocked`(문자열 목록, 없으면 빈 것)의 사유마다 `   ⏸ <사유>` 한 줄(앞 공백 셋). 같은 트랙 줄들의 `blocked`가 다르면 줄마다 처음 나온 사유만 한 번씩
3. 머리 줄 · 정리 줄은 그대로. 경고(`warnings`)는 지금처럼 머리 줄에 붙는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_board_left.py`):
  - 빈 값·경계: `test_왼쪽_상태판에_Finn_차례_줄이_없다`
  - 비정상 입력: `test_blocked_칸이_없거나_비면_기다림_줄이_없다`
  - 실패 경로: 해당 없음: 순수 그리기
  - 상태 전이: `test_트랙_묶음_마지막_줄_아래에_기다림_줄이_사유마다_있다`
  - 동시성: 해당 없음: 순수 그리기

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-panel-2026-12-06/ARCHITECTURE.md` 「경계 · 의존 방향」 · 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-panel/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · ADR 본문 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
