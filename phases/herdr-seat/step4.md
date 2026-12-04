# Step 4: seat-up-track

## 읽어야 할 파일

- CLAUDE.md, docs/herdr-seat-2026-12-04/{PRD,ARCHITECTURE,ADR}.md — 특히 ARCHITECTURE 「코드 지도」의 명령 꼴 · 종료 코드 · 파일 줄 꼴 · 테스트용 환경 변수 · 「불변 규칙」, ADR-001 결정(신뢰 값 · 백업)
- `herdr/seat/seat.py` (Step 2 · 3 코어. 같은 파일에 셸과 하위 명령을 더한다)
- 테스트: `herdr/seat/test_up_track_herdr.py` · `herdr/seat/test_support.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-4 · AC-5 · AC-6 · AC-12 · AC-14 · AC-15 — `seat up`이 지휘 자리를 만들고, `seat track`이 신뢰 값을 미리 쓰고 트랙 칸을 띄운다

## 작업

`herdr/seat/seat.py`에 셸 함수와 하위 명령 `up` · `track`을 더한다(`board` 하위 명령의 루프는 Step 5. 이 step에서 `up`이 상태판 칸에 `board` 명령을 쳐 넣는 것까지는 한다). 🔴 파이썬 3.9 호환, 표준 라이브러리만.

공통

- `main(argv) -> int`와 `if __name__ == "__main__": sys.exit(main(sys.argv[1:]))`. 인자는 `argparse`, `--` 뒤는 claude 인자로 그대로 넘긴다
- herdr 부르기: `--session NAME`이 있으면 `herdr --session NAME <명령…>`, 없으면 `herdr <명령…>`. 성공은 stdout JSON의 `result`, 실패는 종료 코드 1 + JSON `{"error":{"code","message"}}`(stdout 또는 stderr). 둘 다 읽어 오류 코드를 꺼낸다
- 🔴 안전: `HERDR_ENV`가 `"1"`이 아니고 `--session`도 없으면 herdr를 한 번도 부르지 않고 이유를 stderr에 쓰고 종료 코드 2(ARCHITECTURE 「불변 규칙」 첫 줄 — 밖에서 사용자 기본 세션을 건드리지 않는다)
- 경로: 상태 폴더 `SEAT_STATE_DIR`(기본 `~/.local/state/herdr-seat`), 신뢰 파일 `SEAT_CLAUDE_JSON`(기본 `~/.claude.json`). 홈은 `os.path.expanduser`로 실행 때 계산한다(레포에 홈 절대 경로 금지)
- 장부 덧붙이기: `<상태 폴더>/tracks.jsonl`에 JSON 한 줄(`ensure_ascii=False`) + 줄바꿈. 폴더가 없으면 만든다
- 시각: 로컬 시간대 ISO 8601(`datetime.now().astimezone().isoformat(timespec="seconds")`)

`up [--session] [--cwd DIR] [--conductor conductor] [--timeout-min 15] [--interval 2] [-- 지휘 claude 인자]`

1. `workspace list`에 label `seat`가 있으면 종료 코드 2
2. `workspace create --label seat --cwd <cwd> --no-focus` → root 탭 · root 칸. root 탭 이름을 `지휘`로(`tab rename <tab_id> 지휘`)
3. `tab create --workspace <ws> --label 트랙 --cwd <cwd> --no-focus`, 같은 꼴로 `뒤`
4. root 칸을 오른쪽으로 나눠 상태판 칸을 만든다(`pane split <root> --direction right --cwd <cwd> --no-focus`)
5. 상태판 칸에 `pane run <상태판 칸> "<sys.executable> <이 파일 절대 경로> board --conductor <이름> --timeout-min <N> --interval <S>"`(각 값은 `shlex.quote`). 상태판 칸 안에서는 `HERDR_*` 환경으로 자기 세션을 보므로 `--session`을 넘기지 않는다
6. 새 uuid로 `agent start <conductor> --kind claude --pane <root> -- --session-id <uuid> <지휘 claude 인자…>`
7. 시작이 성공했거나 `agent_not_ready`면 장부에 지휘 시작 줄(`role: "conductor"`, `track: null`, `cwd`는 실제 경로)
8. 종료 코드: 성공 0 · `agent_not_ready` 3(칸을 남기고 어느 칸을 볼지 출력) · 그 밖 herdr 오류 1
- `up`은 신뢰 값을 쓰지 않는다

`track TRACK --role verify|impl [--session] [--cwd DIR] [--prompt TEXT] [-- 트랙 claude 인자]`

1. 이름 `<TRACK>-<role>`이 `[a-z][a-z0-9_-]{0,31}`에 맞지 않거나 role이 둘 밖이면 종료 코드 2(herdr 부르기 전)
2. `workspace list`에서 label `seat`, `tab list --workspace <ws>`에서 verify → `트랙` · impl → `뒤` 탭을 찾는다. 없으면 「seat up을 먼저」 출력, 종료 코드 2
3. `agent list`에 같은 `name`이 있으면 종료 코드 2
4. 신뢰 값(cwd 실제 경로 = `os.path.realpath`):
   - 신뢰 파일을 읽어 `set_trust`. `None`이면 쓰지 않는다
   - 쓸 것이 있으면: `<상태 폴더>/backup/claude.json.<YYYYmmdd-HHMMSS>`에 원본을 권한 600으로 복사 → 같은 폴더 임시 파일에 새 글을 쓰고 원본 권한을 그대로 준 뒤 `os.replace` → 다시 읽어 `trust_only_changed(원본, 다시 읽은 글, 폴더)` 확인 → `backups_to_delete(백업 이름들, TRUST_BACKUP_KEEP)`로 오래된 백업 지움
   - 파일이 없거나 깨졌거나(`ValueError`) 쓰기 · 확인이 실패하면 원본을 고치지 않고(깨진 파일은 아예 쓰지 않는다) 경고를 stderr에 쓰고 「신뢰 실패」로 표시한 채 다음으로 간다
5. 그 탭의 칸 목록(`pane list --workspace <ws>`에서 tab_id가 같은 것)의 마지막 칸을 나눈다: 칸 수가 홀수면 `--direction right`, 짝수면 `down`, `--cwd <cwd> --no-focus`
6. 새 uuid로 `agent start <이름> --kind claude --pane <새 칸> -- --session-id <uuid> <트랙 claude 인자…>`
   - `agent_not_ready`: 칸을 남기고 「<칸 id>에서 확인 필요」 출력. 프롬프트는 넣지 않았다고 출력
   - 그 밖의 오류: 이 명령이 만든 새 칸을 닫고(`pane close`) 종료 코드 1. 남이 만든 칸은 닫지 않는다
7. 시작이 성공했고 `--prompt`가 있으면 `agent prompt <이름> <TEXT>`(기다리지 않음)
8. 시작이 성공했거나 `agent_not_ready`면 장부에 시작 줄(`name, track, role, session_id, cwd(실제 경로), pane_id, started_at`)
9. 종료 코드: 신뢰 실패면 4(3보다 먼저) · `agent_not_ready`면 3 · 아니면 0

가린 샘플 — herdr 응답(이름 · 경로 · id는 가짜)

```json
{"id":"cli:workspace:create","result":{"type":"workspace_created","workspace":{"workspace_id":"w1","label":"seat"},"tab":{"tab_id":"w1:t1","label":"1"},"root_pane":{"pane_id":"w1:p1","tab_id":"w1:t1","workspace_id":"w1"}}}
{"id":"cli:tab:create","result":{"type":"tab_created","tab":{"tab_id":"w1:t2","label":"트랙"},"root_pane":{"pane_id":"w1:p3","tab_id":"w1:t2"}}}
{"id":"cli:pane:split","result":{"pane":{"pane_id":"w1:p4","tab_id":"w1:t2","workspace_id":"w1"}}}
{"id":"cli:workspace:list","result":{"type":"workspace_list","workspaces":[{"workspace_id":"w1","label":"seat"}]}}
{"id":"cli:tab:list","result":{"type":"tab_list","tabs":[{"tab_id":"w1:t1","label":"지휘"},{"tab_id":"w1:t2","label":"트랙"},{"tab_id":"w1:t3","label":"뒤"}]}}
{"id":"cli:pane:list","result":{"type":"pane_list","panes":[{"pane_id":"w1:p3","tab_id":"w1:t2"},{"pane_id":"w1:p4","tab_id":"w1:t2"}]}}
{"error":{"code":"agent_not_ready","message":"agent demo-verify is blocked during startup and is not ready for prompts"},"id":"cli:agent:start"}
```

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과(통합 테스트는 이름 붙인 헤드리스 herdr 세션과 가짜 claude를 `test_support.py`가 준비한다. herdr · cc가 없으면 건너뛴다)
- 엣지 5축(`herdr/seat/test_up_track_herdr.py`):
  - 빈 값·경계: `test_up은_탭_셋과_지휘_탭_칸_둘을_만든다` · `test_첫_트랙은_트랙_탭_칸을_하나_늘린다`
  - 비정상 입력: `test_형식에_안_맞는_이름은_칸을_만들지_않고_2다` · `test_role이_둘_밖이면_2다`
  - 실패 경로: `test_herdr_칸_밖에서_session_없이_부르면_herdr를_부르지_않고_2다` · `test_seat_없이_track을_부르면_2다` · `test_claude_json이_깨졌으면_파일을_그대로_두고_칸은_띄우고_4다`
  - 상태 전이: `test_이미_있는_이름이면_2다` · `test_seat가_이미_있으면_up은_2다` · `test_impl은_뒤_탭에_뜬다`
  - 동시성: 해당 없음: 한 세션에서 차례로 부른다(다른 Claude와의 `~/.claude.json` 경합은 다시 읽어 확인으로만 막고, 테스트로 재현하지 않는다)
  - 그 밖: `test_track은_신뢰_값_한_칸만_쓰고_백업을_남긴다` · `test_track은_장부에_시작_줄을_쓴다` · `test_up은_장부에_지휘_시작_줄을_쓴다` · `test_track은_session_id를_claude에_넘긴다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. ARCHITECTURE 「불변 규칙」(밖에서 기본 세션 안 건드림 · 신뢰 값 한 칸 · 장부 덧붙이기만)과 대조한다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/herdr-seat/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/` 의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정 · `~/.claude.json`)를 읽거나 쓰지 않는다. 손으로 돌려 볼 때도 `SEAT_CLAUDE_JSON` · `SEAT_STATE_DIR`를 임시 경로로 둔다.
- 🔴 사용자 herdr 기본 세션에 명령을 보내지 않는다. 손으로 돌려 볼 때는 `herdr --session <임시 이름> server`로 띄운 이름 붙인 세션에 `--session`으로만 보내고, 끝나면 `herdr session stop <이름>` · `herdr session delete <이름>`으로 치운다.
- 이 step만의 멈춤 조건: 진짜 `claude`가 떠야만 확인되는 일이 생기면 멈추고 검증 세션에 알린다(유료 실측은 검증 세션 몫).
