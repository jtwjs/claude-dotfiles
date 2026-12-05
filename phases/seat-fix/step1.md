# Step 1: quiet-timeout

> 시간 초과 깨움이 할 일 없는 칸을 깨우지 않게 한다. 진짜로 멈춘 트랙은 그대로 잡는다.

## 근거(2026-12-05 wake.jsonl)

- 시간 초과 깨움 6번: done 2 · blocked 1 · idle 2 · done 1. 상태판 「깨움 6(헛 6)」
- blocked 1번은 사용자 답(승인 창)을 기다리는 칸이었다. 승인 창은 지휘가 풀 수 없고, 사용자에게는 「승인 대기」 알림이 이미 나간다
- seat-view 구현 칸 idle · done은 검증 칸이 판정(working)하는 동안 기다린 것이다

## 작업

1. `Board.tick(..., track_of=None)` — 칸 이름 → 트랙 이름. 같은 트랙의 다른 칸이 working이면 idle · done · unknown 칸은 시간 초과로 깨우지 않는다(알림 · `_pending` 없음)
2. 그 다른 칸이 working을 그친 시각부터 다시 잰다(질문이 닫힌 시각 `restarts`와 같은 규칙). 이미 시간 초과를 세운 뒤 다른 칸이 일했으면 그 뒤로 다시 잰다
3. blocked 칸은 시간 초과로 깨우지 않는다. `TIMEOUT_STATES`에서 blocked를 뺀다. 15분 넘으면 working처럼 `logged`(reason `blocked`) 줄만 남긴다. 승인 대기 알림은 그대로
4. `BoardLoop._once`가 열린 장부 줄의 `track`으로 `track_of`를 넘긴다

## 잡는 것(놓치지 않는 것)

- 같은 트랙 칸이 모두 idle · done이면 지금처럼 15분에 깨운다
- 다른 칸이 working인 채로 끝나지 않는 경우: 그 칸의 working이 15분을 넘으면 기다림으로 세지 않는다. 기다리는 칸은 그때부터 다시 재서 working 30분에 깨운다(리뷰 지적으로 고침)

## 테스트

- `test_core_board_rules.py` 「같은_트랙_다른_칸이_일하는_동안」 · 「승인_창은_시간_초과로_깨우지_않는다」
- 바뀐 기대: `test_core_status.py`의 blocked 깨움 줄 두 곳, `test_core_board_rules.py` `test_답_대기여도_blocked_알림은_그대로_난다`
