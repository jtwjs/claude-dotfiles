# Step 1: question-file

> 앞 단계 PR(step 1~10). 이 step은 질문 파일과 지휘가 쓰는 명령만 만든다. 상태판은 아직 질문 파일을 읽지 않는다(step 6).

## 읽어야 할 파일

- CLAUDE.md, docs/seat-view-2026-12-05/{PRD,ARCHITECTURE,ADR}.md — 특히 ADR-002 「결정」 질문 파일, ARCHITECTURE 「상태 관리 규약」 「불변 규칙」 「ADR 문턱을 못 넘은 기술 결정」의 질문 쓰기 인자, 설계서 「10. 상세 설계」 질문 파일 줄 · 질문 명령 표
- `herdr/seat/seat.py` — `_state_dir` · `_append_jsonl` · `_now_iso` · `_json_lines` · `_parser` · `main`(herdr 칸 밖 막기)
- 테스트: `herdr/seat/test_questions.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-13 · AC-14 — 지휘가 질문을 쓰고 답 · 물림을 적는 길이 명령 하나라 형식이 지켜지고 이름표가 겹치지 않는다

## 작업

`herdr/seat/seat.py`에 코어 함수와 하위 명령 넷을 더한다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.

코어(입출력 없음)

- `questions_state(lines: list[str]) -> dict` — 질문 파일 줄들을 읽는다. 돌려주는 dict:
  - `asks`: 이름표 → ask 줄 dict (파일 순서 유지)
  - `closed`: 이름표 → 닫은 줄 dict(`answer` 또는 `withdraw`, 처음 것)
  - `bad`: JSON이 아니거나 `type` · `label`이 없는 줄 수(반쯤 쓴 끝 줄 포함)
- `open_questions(state) -> list[dict]` — `asks` 중 `closed`에 없는 것, 파일 순서
- `next_label(state) -> str` — ask 줄 이름표 `F<n>` 중 가장 큰 n + 1. 없으면 `F1`. 닫힌 질문 번호도 센다(다시 쓰지 않는다)
- `validate_ask(fields: dict) -> Optional[str]` — 틀리면 이유 글, 맞으면 None. 틀림: 빈 track · repo · title · question · 선택지 2개 미만 · 선택지 키 겹침 · 추천이 선택지 키에 없음

하위 명령(herdr를 부르지 않는다 — `main`의 「herdr 칸 밖이면 2」 검사보다 먼저 처리한다)

- `ask --track T --repo R --title … --question … --option KEY TEXT [EFFECT] (2번 이상) --recommend KEY --reason … [--doc PATH] [--blocks]`
  - 형식이 틀리면 이유를 stderr에 쓰고 종료 2, 파일에 쓰지 않는다
  - 맞으면 `<상태 폴더>/questions.jsonl`에 한 줄 덧붙이고 이름표를 stdout에 한 줄로 쓴다, 종료 0
  - 줄 꼴: `{"type":"ask","label":"F3","at":<_now_iso>,"track","repo","title","question","options":[{"key","text","effect"?}],"recommend","reason","doc"?,"blocks":bool}`. `doc`은 받은 경로에서 홈을 `~`로 바꿔 적는다
- `answer LABEL KEY [--reason …] [--by 사용자|AI 추천 수용]` (기본 `--by 사용자`)
  - 모르는 이름표 · 이미 닫힌 질문 · 선택지에 없는 키면 stderr에 이유, 종료 1, 쓰지 않는다
  - 맞으면 `{"type":"answer","label","at","choice","reason","by"}` 한 줄
- `withdraw LABEL [--reason …]` — 모르는 이름표 · 닫힌 질문이면 종료 1. 맞으면 `{"type":"withdraw","label","at","reason"}`
- `label LABEL` — 그 질문을 JSON 한 줄로 stdout: `{"label","track","repo","title","doc","options","recommend","blocks","open"}`. 모르는 이름표면 종료 1
- 상태 폴더는 지금처럼 `SEAT_STATE_DIR`(없으면 `~/.local/state/herdr-seat`). 폴더가 없으면 만든다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과
- 엣지 5축(`herdr/seat/test_questions.py`):
  - 빈 값·경계: `test_질문_파일이_없으면_열린_질문이_0이고_첫_이름표는_F1이다` · `test_닫힌_질문_번호도_다시_쓰지_않는다`
  - 비정상 입력: `test_형식이_틀린_질문_쓰기는_종료_2이고_파일이_그대로다` · `test_못_읽는_줄은_건너뛰고_개수를_센다`
  - 실패 경로: `test_닫힌_질문이나_없는_선택지에_답하면_종료_1이고_파일이_그대로다` · `test_모르는_이름표를_풀면_종료_1이다`
  - 상태 전이: `test_질문_둘을_쓰고_하나에_답하면_열린_질문은_하나다` · `test_물린_질문은_닫힌다`
  - 동시성: 해당 없음: 질문 파일은 지휘 하나가 차례로 쓴다(ARCHITECTURE 불변 규칙)
  - 그 밖: `test_이름표_풀기는_트랙_설계서_경로_선택지를_JSON으로_낸다` · `test_herdr_칸_밖에서도_질문_명령은_돈다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. ARCHITECTURE 「불변 규칙」(질문 명령은 형식 먼저 · 틀리면 안 씀 · 이름표 다시 안 씀)과 대조한다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)를 읽지 않는다. 손으로 돌려 볼 때도 `SEAT_STATE_DIR`를 임시 경로로 둔다.
