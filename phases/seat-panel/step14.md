# Step 14: review-fix-1

## 읽어야 할 파일

- CLAUDE.md, docs/seat-panel-2026-12-06/ARCHITECTURE.md 「불변 규칙」(바깥 글 거르기)
- `herdr/seat/seat.py` — `render_board`(트랙 줄 · ⏸ 줄) · `_plain` · `inbox_load` · `inbox_project` · `BoardLoop._once`의 결정 대기 알림(`_first_q` · `_seen_q`)
- 새 테스트: `herdr/seat/test_review_fix.py`

## 의도

- 리뷰 1회차(새 맥락 code-reviewer) 🟡 셋. 셋 다 검증 세션이 재현으로 확인함
  1. 왼쪽 상태판 「⏸ 사유」 · 트랙 줄 단계 글이 제어 신호를 거르지 않고 터미널에 나간다(불변 규칙 위반)
  2. 꼴이 틀린 Inbox 레코드 하나(author가 글 · 메시지 id가 목록 · 보낸 할 일 결과가 글)가 `inbox_load` 예외로 상태판 바퀴(깨움 · 알림 · board.json)를 통째로 멈춘다. 지휘 설정 밖 프로젝트여도 같다
  3. 첫 바퀴에 Inbox나 지휘 설정이 없으면, 처음 보인 바퀴에 이미 있던 Stopped 질문 알림이 한꺼번에 울린다

## 작업

1. `render_board`: 바깥 글(트랙 짧은 이름 · phase 글 · blocked 사유)을 `_plain`으로 거른다. 줄바꿈도 지워 한 줄이 된다
2. `inbox_load`: 프로젝트 폴더 하나를 읽다 예외가 나면 그 폴더를 건너뛰고 `bad`에 1을 더한다. 다른 폴더는 그대로 읽는다
3. 결정 대기 알림: `_first_q`(첫 바퀴는 채우기만)는 Inbox `ok`가 참이고 지휘 설정이 있는 바퀴에만 끝난다. 그 전 바퀴들은 채우지도 울리지도 않는다
- 🔴 파이썬 3.9 호환, 표준 라이브러리만

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_review_fix.py`):
  - 빈 값·경계: 해당 없음: 기존 테스트가 본다
  - 비정상 입력: `test_왼쪽_상태판의_사유와_단계_글도_제어_신호를_거른다`
  - 실패 경로: `test_꼴이_틀린_Inbox_레코드는_그_프로젝트만_건너뛴다`
  - 상태 전이: `test_Inbox가_첫_바퀴에_없었으면_보인_첫_바퀴는_알리지_않는다`
  - 동시성: 해당 없음

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트를 돌리지 않는다.
2. 결과는 검증 세션이 `phases/seat-panel/index.json`에 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다.
