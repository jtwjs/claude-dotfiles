# Step 4: inbox-read

## 읽어야 할 파일

- CLAUDE.md, docs/seat-panel-2026-12-06/{PRD,ARCHITECTURE,ADR}.md (ADR-003) — 설계서 「맥락」 Inbox 자료 · 질문 상태 규칙, 「10. 상세 설계」 `inbox_project` · `inbox_load`
- `herdr/seat/seat.py` — `_utc_epoch` · `_json_lines` · `_read_lines`(꼴을 따른다)
- 새 테스트: `herdr/seat/test_inbox_read.py`

## 의도

- 채우는 수용 조건: AC-9 · AC-10 · AC-11 · AC-12 — Finn 차례와 답 대기의 재료를 Inbox 자료 파일에서 읽기만으로 얻는다(ADR-003 결정할 것 2)

## 작업

가린 샘플(plannotator 0.29.18 꼴, 값은 가짜). 파일마다 한 줄 = `{"v":1,"seq":<int>,"at":"<ISO Z>","kind":"<message|question|thread_pull|project>","id":"<id>","record":{…}}`. 같은 `record.id`가 여러 줄이면 seq가 가장 큰 줄이 지금 값이다.

```json
project.json:   {"v":1,"seq":1,"at":"2026-12-06T00:00:00.000Z","kind":"project","id":"prj_A","record":{"id":"prj_A","key":"k","name":"demo","root":"/tmp/x/demo","created_at":"…"}}
messages.jsonl: {"v":1,"seq":2,"at":"…","kind":"message","id":"msg_T1","record":{"id":"msg_T1","project_id":"prj_A","thread_id":"msg_T1","reply_to":null,"author":{"kind":"agent","host":"claude-code","session":"s","name":"Claude Code"},"subject":"제목","body":"…","created_at":"2026-12-06T00:00:01.000Z","resolved_at":null,"thread_name":"alpha · 주제","attachments":[{"id":"att_1","path":"/tmp/x/demo-alpha/docs/f/DESIGN-DOC.md","named_path":null,"name":"DESIGN-DOC.md","kind":"markdown","sent_sha256":"…","size":1,"sent_at":"…","sent_mtime":"…"}]}}
                (사람 메시지는 "author":{"kind":"person"} · 뿌리 메시지는 id == thread_id)
questions.jsonl:{"v":1,"seq":3,"at":"…","kind":"question","id":"msg_T1:q1","record":{"id":"msg_T1:q1","project_id":"prj_A","message_id":"msg_T1","key":"q1","position":0,"kind":"single","prompt":"무엇을 고르나","parsed":{},"stopped":null,"holds_up":[],"asked_by_agent_id":"a","answer":null,"revision":0,"sent_revision":0,"picked_by":null,"picked_at":null,"sent_reply_id":null}}
                (닫힘 칸: "superseded_by":{…} · "answered_in_reply":{…} · "set_aside":{"at":"…"} · 할 일은 "kind":"action" + "action_result":{"by":"agent"|"person"})
pulls.jsonl:    {"v":1,"seq":4,"at":"…","kind":"thread_pull","id":"msg_T1:o/r#7","record":{"id":"msg_T1:o/r#7","project_id":"prj_A","thread_id":"msg_T1","pull":"o/r#7","url":"https://github.com/o/r/pull/7","added_by":{},"added_at":"…","state":"open","title":"제목","base":"main","head":"feature/alpha","read_at":null}}
```

1. 코어 `inbox_question_state(record: dict, archived: bool) -> str` — plannotator 규칙 그대로, 이 순서:
   `superseded_by` → `"superseded"` · `answered_in_reply` → `"answered_in_reply"` · `kind == "action"`이고 `action_result.by == "agent"` → `"closed"` · `archived` 또는 `set_aside` → `"closed"` · `kind == "action"`: `action_result` 없으면 `"open"`, 있으면 (`revision > 0` 이고 `sent_revision == revision`)이면 `"sent"` 아니면 `"picked"` · `answer`가 None → `"open"` · (`revision > 0` 이고 `sent_revision == revision`) → `"sent"` · 그 밖 `"picked"`. 사람 몫 = `"open"` · `"picked"`
2. 코어 `inbox_project(project_text, message_lines, question_lines, pull_lines) -> Tuple[Optional[dict], List[dict], int]`
   - project = `{"name": record.name, "root": record.root}`. 글이 깨졌으면 None(스레드는 그래도 낸다)
   - 보관: 뿌리 메시지(id == thread_id)의 줄들을 seq 순으로 보아 `resolved_at`이 None에서 값으로 바뀐 마지막 줄의 seq를 보관 seq로 둔다(마지막 줄이 None이면 보관 아님). 질문의 메시지 첫 줄 seq < 보관 seq면 archived
   - thread = `{"id", "name", "last_at", "open", "closed_at", "picked", "doc", "pulls", "paths"}`
     - name: 뿌리 메시지 지금 값의 `thread_name`, 없으면 `subject`, 없으면 `""`
     - last_at: 스레드 메시지 `created_at`(epoch) 최대
     - open: 사람 몫 질문마다 `{"id", "prompt", "since", "stopped"}` — since = 그 질문 id 첫 줄 `at`(epoch), stopped = `bool(record.stopped)`. since 순
     - closed_at: 사람 몫이 아닌 질문의 닫힌 시각 최대(보관으로 닫혔으면 보관 줄 `at`, 아니면 그 질문 마지막 줄 `at`). 없으면 None
     - picked: 사람 몫이 아닌 질문 중 `picked_at`이 있는 것의 epoch 목록
     - doc: 에이전트 메시지 중 마크다운 첨부(`kind == "markdown"`)가 있고 그 뒤(`created_at`)에 사람 메시지가 없는 가장 늦은 메시지의 첫 마크다운 첨부 → `{"name": 첨부 name, "open": 그 메시지의 사람 몫 질문 수}`. 없으면 None
     - pulls: `[{"ref": pull, "title", "state", "head"}]`(지금 값)
     - paths: 스레드 모든 메시지 첨부 `path`
   - bad = JSON이 아니거나 dict가 아니거나 `record` · `record.id`가 없는 줄 수. 메시지를 모르는 질문 · PR은 버린다
3. 셸 `_inbox_dir() -> str`: 환경 변수 `SEAT_INBOX_DIR` 또는 `~/.plannotator/inbox`
4. 셸 `inbox_load(root: str, cache: dict) -> dict`: `{"ok": bool, "url": Optional[str], "projects": [{"dir": 폴더 이름, "project", "threads"}], "bad": int}`
   - `<root>/projects`가 없으면 `{"ok": False, "url": None, "projects": [], "bad": 0}`
   - 폴더마다 네 파일(`project.json` · `messages.jsonl` · `questions.jsonl` · `pulls.jsonl`, 없으면 빈 것)의 (수정 시각 ns, 크기)가 `cache[폴더]`와 같으면 지난 결과를 쓴다
   - url: `<root>/inbox.json`의 `url`이 문자열이면 그 값, 아니면 None. 🔴 다른 칸(토큰 등)은 돌려주지 않는다
   - 🔴 Inbox 폴더에 아무것도 쓰지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_inbox_read.py`):
  - 빈 값·경계: `test_Inbox_폴더가_없으면_ok_거짓이다`
  - 비정상 입력: `test_깨진_줄은_세고_다른_줄은_읽는다`
  - 실패 경로: `test_닫힘_규칙마다_사람_몫이_아니다`
  - 상태 전이: `test_같은_id는_seq가_가장_큰_줄이고_보관_뒤_새_질문만_사람_몫이다`
  - 동시성: `test_파일이_안_바뀌면_다시_읽지_않고_바뀌면_다시_읽는다`

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-panel-2026-12-06/ARCHITECTURE.md` 「경계 · 의존 방향」 · 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-panel/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · ADR 본문 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
