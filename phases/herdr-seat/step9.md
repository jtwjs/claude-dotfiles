# Step 9: conductor-draft

## 읽어야 할 파일

- CLAUDE.md, docs/herdr-seat-2026-12-04/{PRD,ARCHITECTURE,ADR}.md — 특히 ADR-001 결정할 것 6 · 결정 「입력창 초안」, DESIGN-DOC 「9. 열린 질문」 10번 · 「8. 상황별 동작」
- `herdr/seat/seat.py` (`Board.prompt_result` · `BoardLoop.once` · `Herdr`)
- 테스트: `herdr/seat/test_input_line.py` · `herdr/seat/test_board_herdr.py`의 `test_지휘_입력창에_초안이_있으면_초안과_깨우는_줄이_섞이지_않는다` · `herdr/seat/test_support.py`(가짜 claude가 입력 칸을 그린다) (검증 세션이 먼저 커밋한다)

## 의도

- 결정(ADR-001 6, 사용자 2026-12-04 AI 추천 수용): 상태판은 지휘 칸에 깨우는 줄을 넣기 전에 지휘 칸 화면의 입력 줄을 읽는다. 글이 있으면 넣지 않고 미룬다(OS 알림 · 소리는 그대로). 입력 줄을 못 알아보면 넣지 않고 머리줄에 경고한다
- 왜: herdr는 입력창에 초안이 있어도 지휘를 idle로 보고, `agent prompt`는 초안 뒤에 붙여 Enter까지 보낸다(리뷰 실측). 사용자가 다 쓰지 않은 지시가 지휘에 제출되면 안 된다

## 작업

`herdr/seat/seat.py`를 고친다. 🔴 파이썬 3.9 호환, 표준 라이브러리만. 테스트 파일은 고치지 않는다.

1. `input_state(screen: str) -> str` (입출력 없음) — herdr `--format ansi` 화면 글을 받아 `"empty"` · `"draft"` · `"unknown"`
   - 입력 줄: ANSI 꾸밈을 뺀 글이(앞 공백 무시) `❯`로 시작하고, 그 위의 가장 가까운 빈 줄 아닌 줄이 가로줄(`─`만 3개 이상)인 줄. 그런 줄이 여럿이면 마지막 것. 없으면 `"unknown"`
   - 입력 칸: 입력 줄부터 그 아래 다음 가로줄 앞까지(가로줄이 없으면 화면 끝까지). 입력 줄은 `❯`와 바로 뒤 공백(보통 공백 · `\xa0`) 다음부터 본다
   - 입력 칸에서 흐린 글씨(SGR `2`로 켜고 `0` · `22`로 끄는 구간)를 뺀 보이는 글자에 공백(`\xa0` 포함) 밖의 글자가 하나라도 있으면 `"draft"`, 없으면 `"empty"`
   - 진짜 Claude Code 2.1 화면(검증 세션 실측): 빈 입력창 `❯\xa0\x1b[0m\x1b[2mTry "edit <filepath> to…"\x1b[0m`, 초안 `❯\xa0초안 글 abc`. 위아래에 가로줄
2. `Herdr.text(*args) -> str` — 결과가 JSON이 아닌 명령(`pane read` · `agent read`)용. 종료 0이면 stdout 그대로, 아니면 `HerdrError`. 시간 제한은 Step 8과 같다
3. `Board.prompt_deferred(reason, now) -> list` — 직전 tick의 `prompt_line` 항목을 미룬 깨우기로 남기고(넣은 것으로 치지 않음) `deferred` 기록을 `_write_once`로 쓴다(같은 이유가 이어지면 한 번만)
4. `BoardLoop.once` — `tick.prompt_line`이 있으면 넣기 전에 지휘 칸 화면을 읽는다: `self.h.text("agent", "read", <지휘 이름>, "--source", "visible", "--format", "ansi")`(또는 지휘 칸 id로 `pane read` — 테스트는 둘 다 받는다)
   - `"empty"` → 지금처럼 `agent prompt`
   - `"draft"` → 넣지 않는다. `prompt_deferred("conductor typing", now)`
   - `"unknown"` 또는 화면 읽기 실패(`HerdrError`) → 넣지 않는다. `prompt_deferred("conductor input unknown", now)`, 머리줄에 `지휘 입력 줄을 못 읽음` 경고
   - 시간 초과 알림 · 소리는 tick에서 이미 나므로 바꾸지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과(기존 테스트 포함 전체 — 가짜 claude가 입력 칸을 그려도 기존 깨우기 테스트가 그대로 통과해야 한다)
- 엣지 5축(`herdr/seat/test_input_line.py`, 통합 하나는 `test_board_herdr.py`):
  - 빈 값·경계: `test_흐린_안내_문구만_있으면_입력창이_비었다` · `test_안내_문구도_없으면_입력창이_비었다`
  - 비정상 입력: `test_입력_줄을_못_찾으면_모름이다` · `test_가로줄_아래가_아닌_화살표_줄은_입력_줄이_아니다`
  - 실패 경로: `test_지휘_입력_줄을_못_읽으면_넣지_않고_머리줄에_경고한다` · `test_화면_읽기가_실패해도_넣지_않는다`
  - 상태 전이: `test_지휘_입력창에_초안이_있으면_넣지_않고_미룬다` · `test_초안이_사라지면_다음_바퀴에_넣는다` · `test_지휘_입력창에_초안이_있으면_초안과_깨우는_줄이_섞이지_않는다`(통합)
  - 동시성: 해당 없음: 화면을 읽은 뒤 넣기 전 사이에 사람이 치기 시작하는 구간은 herdr가 막을 길이 없다(ADR-001 결과에 남은 위험으로 적는다)
  - 그 밖: `test_입력창에_글이_있으면_초안이다` · `test_여러_줄_초안의_둘째_줄에만_글이_있어도_초안이다` · `test_마지막_입력_줄을_본다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. 검증 세션이 실측한 진짜 Claude 화면 파일로 `input_state`를 돌려 본다 — 검증 세션 몫(haiku 승인 3회를 다 써서 진짜 claude는 다시 띄우지 않는다).
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/herdr-seat/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/` 의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정 · `~/.claude.json`)를 읽지 않는다. 손으로 돌려 볼 때도 `SEAT_*` 환경 변수를 임시 경로로 둔다.
- 🔴 사용자 herdr 기본 세션에 명령을 보내지 않는다. 진짜 claude를 띄우지 않는다(승인 횟수 끝).
- 입력창을 지우는 키(Ctrl-U 등)를 보내지 않는다 — 사용자 초안을 잃는다.
