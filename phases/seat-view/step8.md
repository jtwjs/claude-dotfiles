# Step 8: herdr-config

> 앞 단계 PR. herdr 설정 파일만 고친다.

## 읽어야 할 파일

- CLAUDE.md, docs/seat-view-2026-12-05/{PRD,ARCHITECTURE,ADR}.md — 설계서 「맥락」 herdr 0.9.5에서 확인한 사실(rows · tab_bar_right 키 · status_indicators), 「10. 상세 설계」 herdr 설정
- `herdr/config.toml`
- `herdr --default-config`의 `[ui]` · `[ui.sidebar.agents]` · `tab_bar_right` 주석(설치된 herdr 기준)
- 테스트: `herdr/seat/test_config.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-8 — 사이드바가 칸마다 단계 · 기다리는 대상을, 탭 줄이 쌓인 수를 보이고, 승인 대기와 끝남을 기호로 가른다

## 작업

`herdr/config.toml`에 더한다. 지금 줄(onboarding · toast off · sound off)과 머리 주석은 그대로 둔다.

- `[ui]`: `status_indicators = "symbols"` · `tab_bar_right = [{ type = "command", command = "…seat.py bar", interval_seconds = 5, timeout_seconds = 2 }]`
  - command 글: 홈 절대 경로를 쓰지 않는다. herdr가 command를 셸로 돌리는지 `--default-config` 주석 · 시험 세션으로 확인하고, 셸로 돈다는 근거가 없으면 `/bin/sh -c 'python3 "$HOME/.config/herdr/seat/seat.py" bar'` 꼴로 쓴다. 고른 꼴과 근거를 summary 한 줄에 남긴다
- `[ui.sidebar.agents]`: `rows = [["state_icon", "agent", "$step"], ["$waiting"]]`
- `[theme]`: `name = "terminal"` — herdr 화면색이 Ghostty 색(Catppuccin Mocha)을 따른다 (2026-12-05 사용자, AI 추천 수용)
- `[ui]`: `show_agent_labels_on_pane_borders = true` — 칸 테두리에 에이전트 이름을 보인다(같은 날 같은 결정). `[ui]` 표 아래 키다(`herdr --default-config`)
- 각 줄 위에 한 줄 주석(무엇을 위해 · 값을 누가 채우나: 상태판의 칸 메타데이터)

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과(herdr가 없으면 config check 테스트는 건너뜀)
- 엣지 5축(`herdr/seat/test_config.py`):
  - 빈 값·경계: 해당 없음: 설정 파일 하나
  - 비정상 입력: 해당 없음: 값 검사는 herdr config check가 한다
  - 실패 경로: `test_레포_herdr_설정이_config_check를_통과한다`
  - 상태 전이: 해당 없음
  - 동시성: 해당 없음
  - 그 밖: `test_상태_기호는_symbols다` · `test_사이드바_rows에_step과_waiting이_있다` · `test_탭_줄_오른쪽에_seat_bar_command_항목이_있다` · `test_자체_알림과_소리는_여전히_꺼져_있다` · `test_herdr_설정에_홈_절대_경로가_없다` · `test_테마는_terminal이다` · `test_칸_테두리에_에이전트_이름을_보인다`
- config check는 `XDG_CONFIG_HOME=<임시>`로 레포 설정을 `<임시>/herdr/config.toml`에 두고 `herdr config check`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. 고른 command 꼴과 근거가 summary에 있는지 본다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래를 읽지 않는다. `~/.config/herdr`의 실제 설정을 고치거나 `herdr server reload-config`를 부르지 않는다(사용자 기본 세션).
