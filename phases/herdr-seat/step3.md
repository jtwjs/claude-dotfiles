# Step 3: core-data

## 읽어야 할 파일

- CLAUDE.md, docs/herdr-seat-2026-12-04/{PRD,ARCHITECTURE,ADR}.md — 특히 ADR-001 결정(신뢰 값 · 신뢰 값 백업 · 장부), ARCHITECTURE 「파일 줄 꼴」 「불변 규칙」, PRD 「결정」의 token-display
- `herdr/seat/seat.py` (Step 2가 만든 코어. 이어서 같은 파일에 더한다)
- 테스트: `herdr/seat/test_core_data.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-7(그리기) · AC-11 · AC-14 · AC-15 · AC-16의 계산 부분 — 토큰 세기 · 장부 합계 줄 · 신뢰 값 바꾼 JSON · 백업 고르기 · 상태판 글을 입출력 없는 함수로 만든다. 파일 · herdr 연결은 Step 4 · 5

## 작업

`herdr/seat/seat.py`에 아래 함수를 더한다. 모두 입출력 없음(시각 · 글은 인자로). 🔴 파이썬 3.9 호환, 표준 라이브러리만.

- `project_dir(cwd: str) -> str` — 영숫자가 아닌 글자를 모두 `-`로 바꾼다. `"/tmp/a.b/c"` → `"-tmp-a-b-c"`
- `output_tokens(lines, day_start=None) -> tuple` — `(total, last_ts)`
  - `lines`: 대화 기록 jsonl 줄(문자열) 반복자. JSON이 아닌 줄 · 필드가 없는 줄은 건너뛴다
  - `type == "assistant"`이고 `message.usage.output_tokens`가 있는 줄만 센다. 같은 `message.id`는 한 번만(그 id의 가장 큰 값). id가 없으면 줄마다 따로
  - `day_start`가 있으면 `timestamp`(UTC ISO, 끝 `Z`)가 그 시각 이상인 응답만 더한다
  - `last_ts`: 센 응답 중 가장 늦은 `timestamp`의 epoch 초, 없으면 `None`
- `local_midnight(now: float) -> float` — `now`가 속한 로컬 날짜의 0시 epoch 초
- `fmt_tokens(n) -> str` — `None` → `"?"` · 1000 미만 → `"999"` · 100만 미만 → 천 단위 내림 `"48k"` · 그 이상 → 소수 한 자리 `"1.3M"`
- `fmt_elapsed(seconds) -> str` — `None` → `"-"` · 3600 미만 → `"48분"` · 그 이상 → `"1시간 12분"`(분은 내림)
- `open_tracks(ledger_lines) -> list` — 장부 줄에서 `kind == "start"`이고 `role`이 `verify` · `impl`이며, 같은 `session_id`의 `kind == "close"` 줄이 없는 시작 줄(dict) 목록. 깨진 줄은 건너뛴다
- `close_record(start: dict, total: int, last_ts, now: float) -> dict` — `{"kind":"close","name","session_id","output_tokens":total,"elapsed_s","closed_at"}`. `elapsed_s` = (`last_ts` 또는 `now`) − `started_at`의 epoch 초, 정수 내림, 0 미만이면 0. `closed_at`은 `now`의 로컬 ISO 8601
- `set_trust(text: str, folder: str) -> str | None`
  - `text`: `~/.claude.json` 전체 글. JSON 객체가 아니거나 `projects`가 객체가 아니면 `ValueError`
  - `projects[folder].hasTrustDialogAccepted`가 이미 `true`면 `None`(쓸 것 없음)
  - 아니면 그 한 칸만 `true`로 바꾼 글을 돌려준다. `projects[folder]`가 없으면 `{"hasTrustDialogAccepted": true}`로 만든다. 다른 키 · 키 순서는 그대로. 원본 글이 2칸 들여쓰기면 2칸, 원본 끝에 줄바꿈이 없으면 없이. 한글 등은 이스케이프하지 않는다(`ensure_ascii=False`)
- `trust_only_changed(old_text: str, new_text: str, folder: str) -> bool` — 두 글을 JSON으로 읽어 `projects[folder].hasTrustDialogAccepted` 한 칸(없던 항목이면 그 항목) 말고 모두 같고, 새 글의 그 값이 `true`면 참
- `backups_to_delete(names: list, keep: int) -> list` — 백업 파일 이름 `claude.json.<YYYYmmdd-HHMMSS>` 목록에서, 시각 순으로 가장 최근 `keep`개를 남기고 지울 이름(오래된 것부터). 꼴이 다른 이름은 건드리지 않는다. 보관 개수는 ADR-001 「결정할 것」 5번(상수 `TRUST_BACKUP_KEEP`로 둔다)
- `display_width(s: str) -> int` — 동아시아 넓은 글자(`unicodedata.east_asian_width`가 W · F)는 2칸, 나머지 1칸
- `render(header: str, rows: list, width: int = 80) -> str`
  - rows: `{"track", "role", "status", "minutes", "timed_out", "elapsed", "tokens"}`. role은 `"verify"` · `"impl"` · `None`, elapsed는 초 또는 None, tokens는 정수 또는 None
  - 첫 줄 header, 둘째 줄 머리(`트랙 · 칸 · 상태 · 몇 분째 · 걸린 시간 · 출력`), 그 뒤 줄마다 한 칸. 칸 이름은 verify → `검증`, impl → `구현`, 그 밖 `-`. 몇 분째는 `"N분"`, `timed_out`이면 뒤에 `⏰`. blocked면 줄 끝에 `← 승인 창`
  - 모든 줄의 `display_width`가 `width` 이하다. 넘치는 트랙 이름은 잘라 맞춘다
  - 위 꼴 밖의 정확한 칸 배치는 자유(사람이 읽기 쉬운지는 👤가 본다)

가린 샘플 — 대화 기록 줄(값 · id는 가짜. 응답 하나가 여러 줄로 같은 usage를 되풀이한다)

```json
{"type":"user","message":{"role":"user","content":"…"},"timestamp":"2026-12-04T11:40:00.000Z","sessionId":"00000000-0000-0000-0000-000000000001"}
{"type":"assistant","message":{"id":"msg_A","usage":{"input_tokens":2,"cache_read_input_tokens":100,"cache_creation_input_tokens":10,"output_tokens":120}},"timestamp":"2026-12-04T11:40:13.801Z","sessionId":"00000000-0000-0000-0000-000000000001"}
{"type":"assistant","message":{"id":"msg_A","usage":{"input_tokens":2,"cache_read_input_tokens":100,"cache_creation_input_tokens":10,"output_tokens":120}},"timestamp":"2026-12-04T11:40:14.100Z","sessionId":"00000000-0000-0000-0000-000000000001"}
```

가린 샘플 — `~/.claude.json`(2칸 들여쓰기, 끝 줄바꿈 없음, 값은 가짜)

```json
{
  "numStartups": 3,
  "projects": {
    "/tmp/fake/one": {
      "allowedTools": [],
      "hasTrustDialogAccepted": true,
      "lastCost": 0.1
    }
  },
  "userID": "xxxx"
}
```

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과
- 엣지 5축(`herdr/seat/test_core_data.py`):
  - 빈 값·경계: `test_대화_기록이_비면_0과_None이다` · `test_천과_백만_경계에서_토큰_꼴이_바뀐다` · `test_자정_직전_응답은_오늘에서_빠진다`
  - 비정상 입력: `test_깨진_줄은_건너뛴다` · `test_claude_json이_깨졌으면_ValueError다` · `test_projects가_객체가_아니면_ValueError다`
  - 실패 경로: `test_다른_키가_바뀌면_trust_only_changed가_거짓이다`
  - 상태 전이: `test_같은_응답_id는_한_번만_센다` · `test_이미_신뢰면_쓸_것이_없다` · `test_합계_줄이_있는_트랙은_열린_트랙이_아니다`
  - 동시성: 해당 없음: 순수 함수라 공유 상태가 없다(파일 경합은 Step 4가 다시 읽기로 본다)
  - 그 밖: `test_신뢰_값_한_칸만_바뀌고_꼴이_그대로다` · `test_없던_폴더는_신뢰_항목을_새로_만든다` · `test_백업은_최근_보관_개수만_남기고_오래된_것부터_지운다` · `test_꼴이_다른_백업_이름은_건드리지_않는다` · `test_합계_줄의_걸린_시간은_마지막_응답까지다` · `test_상태판_글은_열_줄이어도_80칸을_넘지_않는다` · `test_blocked_줄에_승인_창_표시가_붙는다` · `test_project_dir은_영숫자_밖을_대시로_바꾼다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. ARCHITECTURE 「경계 · 의존 방향」 · 「불변 규칙」(신뢰 값 한 칸만 · 대화 내용 안 읽음)과 대조한다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/herdr-seat/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/` 의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정 · `~/.claude.json`)를 읽지 않는다. 실제 데이터 꼴은 위 가린 샘플만 쓴다.
- herdr를 실행하지 않는다.
