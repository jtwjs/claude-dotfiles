# Step 2: core-status

## 읽어야 할 파일

- CLAUDE.md, docs/herdr-seat-2026-12-04/{PRD,ARCHITECTURE,ADR}.md — 특히 ARCHITECTURE 「경계 · 의존 방향」 「상태 관리 규약」 「불변 규칙」, PRD 「결정」의 timeout-wake
- `.claude/references/implementation-patterns.md` 패턴 1(함수형 코어 · 가변 셸)
- 테스트: `herdr/seat/test_core_status.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-8 · AC-9 · AC-10 · AC-13의 판정 부분 — 상태판이 무엇을 알리고 언제 지휘를 깨우는지를 입출력 없는 코어로 만든다. 실제 herdr · 알림 · 파일 연결은 Step 5

## 작업

`herdr/seat/seat.py`(새 파일, 실행 권한)에 코어를 만든다. 이 step에서는 하위 명령 · herdr 호출 · 파일 쓰기를 만들지 않는다. 모듈을 import해도 아무 부작용이 없어야 한다(`if __name__ == "__main__":` 아래에서만 실행).

- 🔴 파이썬 3.9에서도 돈다: `from __future__ import annotations`, `match` 문 · 런타임 `X | Y` 타입 · 3.10+ 전용 표준 라이브러리 금지. 표준 라이브러리만 쓴다
- 상수: `TIMEOUT_STATES = ("idle", "done", "blocked", "unknown")` · `READY_STATES = ("idle", "done")`(지휘 「쉼」)
- `wake_line(entries) -> str`
  - entries: `[(name, state, minutes), ...]`. 이름 순으로 정렬해 `"[seat] timeout " + " ".join(f"{name}={state}/{minutes}m")`
  - 예: `wake_line([("b-impl","idle",22),("a-verify","blocked",16)])` → `"[seat] timeout a-verify=blocked/16m b-impl=idle/22m"`
- `class Board`
  - `__init__(self, conductor: str = "conductor", timeout_s: float = 900.0)`
  - `tick(self, agents: list, now: float) -> Tick`
    - `agents`: herdr `agent list` 응답의 `result.agents` 그대로(dict 목록, 가린 샘플 아래). `now`: epoch 초
    - 지휘(`name == conductor`)는 상태 구간 · 알림 · 시간 초과 판정에서 뺀다. 나머지 에이전트를 트랙으로 본다. 키는 `name`, 이름이 없으면(`None`) `pane_id`
    - `agent_status`가 없거나 다섯 상태 밖이면 `"unknown"`으로 본다
    - 상태 구간: 처음 본 칸, 또는 상태가 바뀐 칸은 `now`에서 새 구간이 시작된다
    - 알림 `("승인 대기", body)`: 새 구간이 blocked로 시작될 때 1번. body에 이름(없으면 pane_id)이 들어간다
    - 시간 초과: `now - 구간 시작 >= timeout_s`가 처음 참이 될 때 그 구간에 1번
      - 상태가 `TIMEOUT_STATES`면: 알림 `("시간 초과", body)`(body에 이름 · 상태) + 미룬 깨우기 목록에 더한다
      - 상태가 working이면: 알림 · 깨우기 없이 records에 `kind="logged"` 한 줄(entries에 그 하나, reason `"working"`)
    - 미룬 목록에서 상태 구간이 끝난 항목(상태가 바뀌었거나 칸이 사라짐)은 뺀다
    - 미룬 목록이 비어 있지 않으면 지휘 상태로 정한다
      - 지휘가 `READY_STATES`면 `prompt_line = wake_line(지금 남은 항목, minutes는 now 기준 구간 경과 분을 내림)`
      - 지휘가 working · blocked · unknown이면 records에 `kind="deferred"`, reason `"conductor <상태>"`
      - 지휘가 없으면 records에 `kind="skipped"`, reason `"no conductor"`. 항목은 남긴다
      - deferred · skipped는 직전에 쓴 결과와 (kind, 항목 이름 묶음, reason)이 같으면 다시 쓰지 않는다
    - `rows`: 트랙마다 `{"name", "pane_id", "status", "minutes", "timed_out"}`. minutes는 `now - 구간 시작`을 60으로 나눠 내림. 지휘는 넣지 않는다
    - `conductor_status`: 지휘 상태, 없으면 `None`
  - `prompt_result(self, ok: bool, reason: str, now: float) -> list`
    - 직전 tick의 `prompt_line` 결과를 받는다. `ok`면 `kind="delivered"` 한 줄을 돌려주고 넣은 항목을 미룬 목록에서 뺀다
    - `ok`가 아니면 `kind="failed"`(reason = herdr 오류 코드) 한 줄. 항목은 남긴다. 직전 결과와 같으면 빈 목록
- `Tick`: 필드 `notifications`(list of `(title, body)`) · `prompt_line`(str 또는 None) · `records`(list of dict) · `rows`(list of dict) · `conductor_status`
- 기록 dict 꼴(ARCHITECTURE 「파일 줄 꼴」 wake.jsonl): `{"at": <now를 로컬 시간대 ISO 8601로>, "kind": ..., "entries": [{"name", "state", "minutes"}], "reason": ...}`
- 함수 · 클래스는 시계 · 파일 · 프로세스를 부르지 않는다. 시각은 인자로만 받는다(ARCHITECTURE 「경계 · 의존 방향」)

가린 샘플 — herdr `agent list` 응답(이름 · 경로는 가짜)

```json
{"id":"cli:agent:list","result":{"type":"agent_list","agents":[
 {"agent":"claude","agent_status":"idle","name":"conductor","pane_id":"w1:p1","tab_id":"w1:t1","workspace_id":"w1","state_change_seq":3,"cwd":"/tmp/fake/seat"},
 {"agent":"claude","agent_status":"blocked","name":"demo-verify","pane_id":"w1:p4","tab_id":"w1:t2","workspace_id":"w1","state_change_seq":9,"cwd":"/tmp/fake/wt"},
 {"agent":"claude","agent_status":"working","pane_id":"w1:p7","tab_id":"w1:t3","workspace_id":"w1","state_change_seq":2,"cwd":"/tmp/fake/wt"}]}}
```

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과
- 엣지 5축(`herdr/seat/test_core_status.py`, 클래스는 Given · 메서드는 조건과 결과):
  - 빈 값·경계: `test_칸이_없으면_알림도_깨우기도_없다` · `test_구간이_정확히_시간_초과_값이면_깨운다`
  - 비정상 입력: `test_이름_없는_칸은_pane_id로_따로_센다` · `test_모르는_상태는_unknown으로_본다`
  - 실패 경로: `test_넣기가_거부되면_failed를_한_번만_쓰고_항목을_남긴다` · `test_지휘가_없으면_skipped를_쓰고_항목을_남긴다`
  - 상태 전이: `test_blocked가_되면_알림을_한_번만_낸다` · `test_blocked를_나갔다_다시_오면_다시_알린다` · `test_같은_구간에서는_한_번만_깨운다` · `test_working_시간_초과는_기록만_남긴다` · `test_지휘가_working이면_미루고_쉬면_모아_넣는다` · `test_지휘가_done이어도_넣는다` · `test_미루는_사이_상태가_바뀐_항목은_뺀다` · `test_미룸은_같은_결과를_되풀이해_쓰지_않는다` · `test_넣은_뒤에는_목록이_빈다`
  - 동시성: `test_같은_때_두_트랙이_시간_초과면_한_줄에_이름순으로_넣는다`
  - 그 밖: `test_깨우는_줄은_머리말과_이름_상태_분_꼴이다` · `test_지휘는_트랙_줄과_알림에서_빠진다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. ARCHITECTURE 「경계 · 의존 방향」(코어는 입출력 없음)과 대조한다: `seat.py`를 import만 해서 파일 · 프로세스가 생기지 않는다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/herdr-seat/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/` 의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)를 읽지 않는다.
- herdr를 실행하지 않는다(이 step은 코어만). 특히 사용자 herdr 기본 세션에 명령을 보내지 않는다.
