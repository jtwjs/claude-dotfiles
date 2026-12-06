# Step 7: review-fix-2

## 읽어야 할 파일

- docs/seat-read-2026-12-06/DESIGN-DOC.md 「10. 상세 설계」 render_board 4 · board_frame · render_panel 첫 줄(리뷰 1회차로 고친 문장)
- `herdr/seat/seat.py` — `board_frame` · `render_board`(name_w) · `render_panel`(where_w · row_threads · 5. 높이)
- 테스트(검증 세션이 더함): `herdr/seat/test_core_board_render.py` · `herdr/seat/test_panel_render.py`

## 의도

새 맥락 리뷰(1회차 깊은 리뷰)가 찾고 검증 세션이 다시 돌려 확인한 셋을 고친다.

1. W1 — 상태판 글 줄 수가 칸 높이 이상이면 맨 아래 줄이 바퀴마다 지워진다(시험 herdr 칸 안쪽 5줄에서 4줄만 남음 실측). 끝의 `ESC[<n+1>;1H ESC[J` 때문이다
2. W2 — 첫 열(상태판 트랙 이름 · 보는 칸 어디) 너비에 상한이 없어, 너비 40에 긴 이름 하나면 모든 줄의 상태 · 머문 시간 · 기다린 시간 · 숫자 키가 잘려 사라진다
3. 칸이 낮아 잘린 줄의 스레드도 `row_threads`에 남아, 화면에 없는 숫자 키가 스레드를 연다

## 작업

1. `board_frame`: 자른 뒤 줄 수 n이 rows보다 적을 때만 `ESC[<n+1>;1H ESC[J`를 붙인다(빈 글이면 n=0이라 지금처럼 `ESC[1;1H ESC[J`)
2. `render_board`: `name_w = min(가장 긴 이름(최소 4) + 2, max(6, width - _BOARD_ROLE_W - _BOARD_STATE_W - _BOARD_STAY_W - 3))`. 이름은 `_pad`가 `…`로 자른다(승인 창 빨강 입히기의 `lead`도 같은 자른 이름을 쓴다)
3. `render_panel`: `tail_max` = 항목마다 `display_width(기다린 시간) + 2`의 최댓값(항목 없으면 2). `where_w = min(가장 긴 어디(최소 4) + 2, max(6, width - 2 - _PANEL_KIND_W - tail_max - 8))`. 어디는 `_pad`로 자른다
4. `render_panel` 5. 높이: 숫자 키 줄이 있을 때 돌려주는 `row_threads`는 남은 body(안내 줄 앞)에 첫 줄이 든 항목의 스레드만이다. 남은 것이 없으면 안내 줄도 쓰지 않고 `lines[:rows]`를 돌려준다
- 🔴 다른 곳은 바꾸지 않는다. board.json · Viewer · 숫자 키 여는 규칙 그대로

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축:
  - 빈 값·경계: `test_상태판_화면_글은_화면_지우기_없이_줄마다_쓰고_칸_높이에서_자른다`(줄 수 = 칸 높이 · 넘침) · `test_칸이_낮아_잘린_줄의_숫자_키는_돌려주지_않는다`
  - 비정상 입력: `test_긴_트랙_이름이_있어도_너비_40에서_상태와_머문_시간이_보인다` · `test_긴_어디_이름이_있어도_너비_40에서_줄_끝은_기다린_시간과_숫자_키다`
  - 실패 경로: 해당 없음: 입출력 없음
  - 상태 전이: 해당 없음
  - 동시성: 해당 없음

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 결과는 검증 세션이 `phases/seat-read/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
