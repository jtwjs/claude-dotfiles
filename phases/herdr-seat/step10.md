# Step 10: review-fix-2

## 읽어야 할 파일

- CLAUDE.md, docs/herdr-seat-2026-12-04/{PRD,ARCHITECTURE,ADR}.md — 특히 DESIGN-DOC 「8. 상황별 동작」의 입력창 초안 줄
- `herdr/seat/seat.py` (`output_tokens` · `_Transcript` · `_read_lines` · `BoardLoop._once` · `BoardLoop._header`)
- 테스트: `herdr/seat/test_guards.py`의 `Given_토큰_세기_한_벌` · `Given_장부나_agent_목록이_깨졌을_때`, `herdr/seat/test_input_line.py`의 `test_초안으로_미루면_머리줄에_보인다` (검증 세션이 먼저 커밋한다)

## 의도

- 리뷰 2회차(새 맥락 code-reviewer, 2026-12-04) 지적 가운데 색 코드와 상관없는 넷을 고친다. 입력창 판정의 색 코드 읽기(🟡1)는 진짜 화면 실측 여부를 사용자가 정한 뒤 따로 한다(이 step에서 `input_state`는 고치지 않는다)
- 왜:
  - 토큰 세기가 두 벌이다. 운영 경로(`_Transcript`)는 `output_tokens`를 부르지 않는데 규칙 테스트는 `output_tokens`에 붙어 있어, 운영 규칙이 바뀌어도 테스트가 못 잡는다(리뷰 변이 테스트로 확인함)
  - 장부(`tracks.jsonl`)에 UTF-8이 잘린 줄이 하나 있으면 매 바퀴 `UnicodeDecodeError`라 알림 · 깨우기가 영영 멈춘다(리뷰 재현)
  - `agent list`에 꼴이 다른 항목이 한 바퀴 섞이면 `tick` 중간에 예외가 나는데, 그 전에 구간의 「알렸음」 표시가 찍혀 그 blocked 구간의 알림이 영영 안 난다(리뷰 재현)
  - 초안 때문에 미룰 때 머리줄에 아무것도 안 보여, 판정이 틀려 계속 미뤄도 사람이 모른다

## 작업

`herdr/seat/seat.py`를 고친다. 🔴 파이썬 3.9 호환, 표준 라이브러리만. 테스트 파일은 고치지 않는다.

1. 토큰 세기를 한 벌로 — 대화 기록 한 줄을 해석하는 규칙(assistant 줄 · `usage.output_tokens`가 bool이 아닌 int · 응답 id · 시각)을 함수 하나로 두고 `output_tokens(lines, day_start)`와 `_Transcript`가 같이 쓴다
   - 응답 id가 문자열이 아니면(없음 · 정수 등) id 없는 응답으로 보고 줄마다 센다(지금 `_Transcript` 규칙). 같은 문자열 id는 가장 큰 값 하나
   - `output_tokens`는 지금처럼 `(합계, 마지막 응답 시각)`을 돌려준다
2. `_read_lines`는 UTF-8로 못 읽는 바이트를 대체 글자로 바꿔 읽는다(그 줄은 JSON이 아니게 되어 건너뛰어진다). 장부의 다른 줄은 그대로 쓴다
3. `BoardLoop._once` — `agent list`의 `agents`가 목록이 아니거나 객체(dict)가 아닌 항목이 하나라도 있으면 그 바퀴는 `Board.tick`을 부르지 않는다(구간 상태 · 장부 닫기 모두 그대로). 머리줄은 지금처럼 `상태판 오류(…)`로 보인다
4. 초안 때문에 미룰 때(`input_state`가 `"draft"`) 머리줄에 `지휘 입력 중 · 깨우기 미룸`을 띄운다. 입력창이 비어 넣고 나면 사라진다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과(기존 테스트 포함 전체)
- 엣지 5축(`herdr/seat/test_guards.py`, 머리줄 하나는 `test_input_line.py`):
  - 빈 값·경계: `test_id_없는_응답은_각각_센다` · `test_출력_토큰이_bool이면_건너뛴다`
  - 비정상 입력: `test_문자열이_아닌_응답_id는_id_없는_응답으로_센다` · `test_장부에_utf8이_잘린_줄이_있어도_승인_대기_알림이_난다`
  - 실패 경로: `test_agent_목록에_꼴이_다른_항목이_섞인_바퀴는_구간을_바꾸지_않는다`
  - 상태 전이: `test_초안으로_미루면_머리줄에_보인다`
  - 동시성: 해당 없음: 이 step은 한 프로세스 안의 해석 · 표시만 바꾼다
  - 그 밖: `test_상태판의_트랙_출력은_output_tokens와_같은_규칙으로_센다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. 리뷰 재현 스크립트(검증 세션 몫)를 다시 돌린다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/herdr-seat/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- `input_state`(색 코드 읽기)는 이 step에서 고치지 않는다 — 사용자 결정 대기.
- 쌓기만 하는 기록(`docs/` 의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정 · `~/.claude.json`)를 읽지 않는다. 손으로 돌려 볼 때도 `SEAT_*` 환경 변수를 임시 경로로 둔다.
- 🔴 사용자 herdr 기본 세션에 명령을 보내지 않는다. 진짜 claude를 띄우지 않는다.
