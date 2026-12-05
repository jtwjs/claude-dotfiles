# Step 11: layout-half

## 읽어야 할 파일

- CLAUDE.md, docs/seat-panel-2026-12-06/{PRD,ARCHITECTURE,ADR}.md (ADR-003) — 설계서 「3. 전체 구조」 지휘 탭 배치
- `herdr/seat/seat.py` — `UP_CONDUCTOR_RATIO` · `UP_BOARD_RATIO` · `cmd_up`
- 옛 테스트: `test_up_track_herdr.py`(배치 단언) · `test_core_data.py`(비율 상수)
- 바뀐 테스트: `herdr/seat/test_up_track_herdr.py`(배치 테스트를 새 배치로) · `test_board_herdr.py` `board_pane` · `test_panel_app.py` `view_pane`(칸 높이로 가른다)

## 의도

- 채우는 수용 조건: AC-34 — 지휘 탭을 왼쪽(지휘 · 상태판) | 오른쪽 칸 반반으로

## 작업

1. 상수: `UP_VIEW_SPLIT = 0.5`(뿌리 칸이 왼쪽 0.5를 갖는다) · `UP_CONDUCTOR_RATIO = 0.75`(왼쪽 열에서 지휘 칸이 위 0.75). 옛 `UP_BOARD_RATIO`는 지운다
2. `cmd_up`: 뿌리 칸을 `--direction right --ratio 0.5`로 나눠 새 칸을 보는 칸으로, 다시 뿌리 칸을 `--direction down --ratio 0.75`로 나눠 새 칸을 상태판으로. 상태판 · 보는 칸 명령 · 지휘 시작 · 출력 줄은 그대로

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_up_track_herdr.py`):
  - 빈 값·경계: 해당 없음: 비율은 상수
  - 비정상 입력: 해당 없음: 입력 없음
  - 실패 경로: 해당 없음: 실패 처리는 그대로
  - 상태 전이: `test_seat_up은_왼쪽_지휘_위_상태판_아래_오른쪽_보는_칸으로_반반이다`
  - 동시성: 해당 없음

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-panel-2026-12-06/ARCHITECTURE.md` 「경계 · 의존 방향」 · 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-panel/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · ADR 본문 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
