# Step 4: up-right-split

## 읽어야 할 파일

- CLAUDE.md, docs/seat-read-2026-12-06/{PRD,ARCHITECTURE}.md — 설계서 `DESIGN-DOC.md` 「10. 상세 설계」 `cmd_up` 절
- `herdr/seat/seat.py` — `cmd_up` · `UP_VIEW_SPLIT` · `UP_CONDUCTOR_RATIO`
- 테스트(검증 세션이 고침): `herdr/seat/test_up_track_herdr.py`

## 의도

- 채우는 수용 조건: AC-25 — `seat up`이 사용자 배치(지휘 | 오른쪽 위 상태판 25 · 아래 보는 칸 75, 좌우 50:50)로 연다

## 작업

셸 `cmd_up`의 칸 나눔만 바꾼다.

1. 지휘 칸(root)을 `pane split <root> --direction right --ratio 0.5`로 나눈다. 새 칸이 상태판이다
2. 상태판 칸을 `pane split <상태판> --direction down --ratio 0.25`로 나눈다. 새 칸이 보는 칸이다. herdr `--ratio`는 나뉘는 쪽(위 · 왼쪽) 칸의 몫이다
3. 상태판 칸에 `board` 명령, 보는 칸에 `view` 명령을 지금처럼 돌린다. 마지막 출력 줄 「seat 준비: 지휘 <id> · 상태판 <id> · 보는 칸 <id>」은 그대로
4. 상수 이름 · 값을 위 배치에 맞춘다(예: 좌우 0.5 · 오른쪽 열 위 0.25). 주석도 새 배치로
- 🔴 지휘 시작 · 장부 쓰기 · 이미 있으면 2로 끝내기는 바꾸지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_up_track_herdr.py`):
  - 빈 값·경계: 해당 없음: 나눔 비율은 고정 값이다
  - 비정상 입력: 해당 없음: 입력이 없다
  - 실패 경로: `test_seat가_이미_있으면_칸을_더_만들지_않는다`(그대로)
  - 상태 전이: `test_seat_up은_지휘_왼쪽_오른쪽_위_상태판_아래_보는_칸이다`
  - 동시성: 해당 없음

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-read-2026-12-06/ARCHITECTURE.md` 「코드 지도」.
3. 결과는 검증 세션이 `phases/seat-read/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
