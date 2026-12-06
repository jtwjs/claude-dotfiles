# Step 10: panel-app

## 읽어야 할 파일

- CLAUDE.md, docs/seat-panel-2026-12-06/{PRD,ARCHITECTURE,ADR}.md (ADR-003) — 설계서 「10. 상세 설계」 `cmd_view`, ARCHITECTURE 「불변 규칙」
- `herdr/seat/seat.py` — `Viewer` · `cmd_view` · `parse_keys` · `_VIEW_KEYS` · `_view_draw` · `_write_all` · `safe_term` · `clip_ansi` · step 9 `render_panel`
- 옛 테스트: `test_view_app.py` · `test_view_safety.py`(Finn 차례 탭 · 고르기 테스트를 새 동작으로)
- 새 테스트: `herdr/seat/test_panel_app.py`(pty, 가짜 `plannotator` 실행 파일이 받은 인자를 적는다)

## 의도

- 채우는 수용 조건: AC-3 · AC-28 · AC-29 — 오른쪽 칸 앱이 board.json으로 그리고 숫자 키로 스레드를 연다

## 작업

1. `Viewer`를 오른쪽 칸으로 바꾼다: `reload()`(board.json 수정 시각이 바뀌면 다시 읽음) · `frame(width, rows, now) -> List[str]`(`render_panel` 결과, 메시지가 있으면 맨 아래 줄, 줄마다 `clip_ansi(safe_term(…))`) · `key(k) -> bool`(끝내나). 고르기 · 자세히 · 「새」 표시는 지운다
2. 키: `1`~`9`(키 이름 `"1"`~`"9"`) · `q` · Ctrl-C. 다른 키(Tab · Enter · 화살표 · Esc)는 화면을 바꾸지 않는다
3. 숫자 키 n: 지난 `frame`의 row_threads[n-1]
   - 없거나 None → 메시지 `열 스레드 없음`
   - id가 `msg_[0-9A-Za-z]{6,64}`에 안 맞으면 → `열 스레드 없음`
   - `shutil.which("plannotator")`가 None → `plannotator 없음`
   - 아니면 `subprocess.Popen(["plannotator", "inbox", "--open", id], stdin/stdout/stderr=DEVNULL, start_new_session=True)`(셸 없음), 메시지 `스레드 여는 중`. OSError면 `plannotator 실행 실패`
4. `cmd_view`: 대체 화면 · 원시 모드 · 끝날 때 되돌리기 · SIGWINCH 다시 그리기는 지금 그대로
- 🔴 오른쪽 칸은 어떤 파일에도 쓰지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_panel_app.py`):
  - 빈 값·경계: `test_board_json이_없으면_상태판_기록_없음이다`
  - 비정상 입력: `test_스레드_없는_줄의_숫자_키는_안내_한_줄이다`
  - 실패 경로: `test_plannotator가_없으면_안내_한_줄이다`
  - 상태 전이: `test_숫자_키는_그_줄_스레드로_plannotator_inbox_open을_부른다` · `test_Tab_Enter_화살표는_화면을_바꾸지_않는다`
  - 동시성: `test_칸이_도는_동안_board_json이_바뀌면_다시_그린다`

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-panel-2026-12-06/ARCHITECTURE.md` 「경계 · 의존 방향」 · 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-panel/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · ADR 본문 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
