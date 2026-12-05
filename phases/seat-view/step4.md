# Step 4: seat-up-layout

> 앞 단계 PR. `seat up`의 칸 배치만 바꾼다. 보는 칸 자리는 빈 셸이다(뒤 단계 step 11에서 `view`를 띄운다).

## 읽어야 할 파일

- CLAUDE.md, docs/seat-view-2026-12-05/{PRD,ARCHITECTURE,ADR}.md — PRD 「결정」 seat-layout, 설계서 「맥락」 herdr 0.9.5에서 확인한 사실(`pane split --ratio r`이면 원래 칸이 r)
- `herdr/seat/seat.py` — `cmd_up`
- 테스트: `herdr/seat/test_up_track_herdr.py` · `herdr/seat/test_support.py` (검증 세션이 먼저 커밋한다. 지휘 탭 칸 수 기대를 둘에서 셋으로 바꾼다)

## 의도

- 채우는 수용 조건: AC-1 — 지휘 자리를 띄울 때마다 지휘 40 : 오른쪽 60, 오른쪽 위 상태판 25 : 아래 보는 칸 75가 된다

## 작업

`cmd_up`만 고친다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.

1. 지휘 칸(루트)을 오른쪽으로 나눌 때 `--ratio 0.4`를 준다 → 루트(지휘)가 40%, 새 칸(오른쪽)이 60%
2. 오른쪽 칸을 아래로 나눈다: `pane split <오른쪽 칸> --direction down --ratio 0.25 --cwd <cwd> --no-focus` → 원래 칸(위, 상태판)이 25%, 새 칸(아래, 보는 칸)이 75%
3. 상태판 명령은 지금처럼 위 칸에서 돈다. 아래 칸에는 아무 명령도 넣지 않는다(셸 그대로)
4. 끝 줄: `seat 준비: 지휘 <id> · 상태판 <id> · 보는 칸 <id>`
- 비율 값 0.4 · 0.25는 상수로 두고 출처(PRD seat-layout)를 주석 한 줄로 단다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과(이름 붙인 헤드리스 세션, herdr · cc가 없으면 건너뜀)
- 엣지 5축(`herdr/seat/test_up_track_herdr.py`):
  - 빈 값·경계: `test_seat_up은_지휘_탭에_칸_셋을_40_60_25_75로_만든다`
  - 비정상 입력: 해당 없음: 새 인자가 없다
  - 실패 경로: 해당 없음: 나누기 실패는 지금처럼 herdr 오류로 종료 1(바뀌지 않음)
  - 상태 전이: `test_seat가_이미_있으면_칸을_더_만들지_않는다` (지금 테스트를 셋 기준으로)
  - 동시성: 해당 없음: `up`은 한 번 부른다
- 판정: `pane layout`의 너비 · 높이로 지휘 칸 너비가 전체의 40%(±1칸), 위 · 아래 칸 높이가 25 : 75(±1줄)

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. 이름 붙인 세션에서 `pane layout` 숫자를 summary에 남긴다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)를 읽지 않는다.
- 🔴 사용자 herdr 기본 세션 · 실제 지휘 · 상태판 칸에 명령을 보내지 않는다. 손으로 돌려 볼 때는 이름 붙인 세션에만 보내고 끝나면 치운다.
