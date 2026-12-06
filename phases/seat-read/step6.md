# Step 6: review-fix

## 읽어야 할 파일

- docs/seat-read-2026-12-06/DESIGN-DOC.md 「10. 상세 설계」 render_panel 절(머리 「내 차례 N」)
- `herdr/seat/seat.py` — `Viewer.frame`의 board.json 없을 때 글 · `_panel_head`
- 테스트(검증 세션이 더함): `herdr/seat/test_panel_app.py`

## 의도

- 리뷰 1회차 지적 둘을 고친다.
  1. board.json이 없을 때 보는 칸 첫 줄이 옛 낱말 「Finn 차례」다. 기록이 있을 때 머리(「내 차례 N」)와 낱말을 맞춘다
  2. `_panel_head`는 step 3 뒤 부르는 곳이 없다(정의만 남음)

## 작업

1. `Viewer.frame`의 board.json 없을 때 줄을 `["내 차례", "상태판 기록 없음"]`으로 바꾼다
2. `_panel_head` 정의를 지운다
- 🔴 다른 곳은 바꾸지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_panel_app.py`):
  - 빈 값·경계: `test_board_json이_없으면_상태판_기록_없음이다`(「내 차례」가 있고 「Finn 차례」가 없다)
  - 비정상 입력: 해당 없음: 글 하나 바꿈
  - 실패 경로: 해당 없음
  - 상태 전이: 해당 없음
  - 동시성: 해당 없음

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 결과는 검증 세션이 `phases/seat-read/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
