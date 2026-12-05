# Step 16: sidebar-step-row

> 앞 단계 PR 사람 확인 수정 step. 뒤 단계 PR에 들어간다. 번호는 뒤 단계 step(11~14) 번호를 그대로 두려고 16으로 붙였다.

## 읽어야 할 파일

- CLAUDE.md, docs/seat-view-2026-12-05/DESIGN-DOC.md — 「4. 고른 안」 사이드바 줄, 「5. 확인한 사실」 rows 줄
- `herdr/config.toml` — `[ui.sidebar.agents]`
- `herdr/seat/seat.py` — `phase_text` · `BoardLoop`의 `_report_meta` 부르는 곳
- 테스트: `herdr/seat/test_config.py` · `test_core_board_render.py` · `test_board_cleanup_herdr.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-7 · AC-8 보강 — 사이드바 칸마다 단계가 잘리지 않고 보인다
- 왜: 사람 확인(2026-12-05)에서 사이드바 첫 줄에 이름(`claude-dotfiles-seat-view-verify`)과 `$step`을 같이 두니, 기본 폭 26칸에서 단계가 「11...」로 잘렸다. 지휘가 이 맥 herdr 설정을 아래처럼 바꿨고 `herdr config check` · `reload-config`가 통과했다. 레포가 다르면 머지 뒤 `sync.sh`가 diff를 묻는다
- 왜(단계 글): 둘째 줄로 내려도 `▓▓▓▓░ 11/15 measure-viewer-tools`(32자)는 26칸에서 뒤가 잘렸다. 사용자가 「숫자는 다 보이지만 글자는 잘려서, 몇 분 지났는지만 이름 대신」으로 정했다(2026-12-05, 지휘 전달)

## 작업

1. `herdr/config.toml`의 `[ui.sidebar.agents]` 주석 줄과 rows 줄을 아래 두 줄로 바꾼다. 글자 하나까지 같게(이 맥 설정과 같아야 한다)

```
# 사이드바 칸 줄: 상태 기호 · 이름, 둘째 줄에 단계(이름이 길어 한 줄에 두면 잘린다), 셋째 줄에 기다리는 대상. $step · $waiting은 seat board가 칸 메타데이터로 보고한다
rows = [["state_icon", "agent"], ["$step"], ["$waiting"]]
```

- 🔴 다른 줄은 바꾸지 않는다

2. `seat.py`에 코어 함수 `sidebar_step(phase: str, minutes: int) -> str`을 더한다. 사이드바 `$step` 토큰 글이다
   - `phase`(= `phase_text` 결과)의 앞 두 낱말이 막대와 `완료/전체`면 `<막대> <완료/전체> <minutes>분`. step 이름은 뺀다. 예: `sidebar_step("▓▓▓▓░ 11/15 measure-viewer-tools", 3)` → `▓▓▓▓░ 11/15 3분`
   - 그 꼴이 아니면(`-` · `단계 ?`) `<minutes>분`만
   - 분은 상태판 트랙 줄과 같이 날 수 그대로 쓴다(`75분`, 시간으로 바꾸지 않음)
3. `BoardLoop`가 `_report_meta`에 넘기는 step 값을 `sidebar_step(phase, row["minutes"])`로 바꾼다. 몇 분째는 상태판 트랙 줄 「n분」과 같은 `row["minutes"]`(그 칸이 지금 상태가 된 뒤)다. 두 화면이 다른 숫자를 보이지 않게 한다
   - 상태판 트랙 줄 · `board.json`의 `phase`는 그대로다(단계 이름을 보인다)
   - 값이 1분마다 바뀌므로 보고도 1분마다 일어난다. 30초 다시 보고 규칙은 그대로다

## 결정

- 사이드바 단계 글 = 막대 · 숫자 · 몇 분째(사용자 결정 2026-12-05, 지휘 전달). 앞서 트랙이 정한 「이름은 herdr가 자르게 둔다」를 대신한다
- 몇 분째의 뜻 = 상태판 트랙 줄 「n분」과 같은 값(지휘 요청). 주체: 사용자 · 지휘

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과(herdr가 없으면 config check 테스트는 건너뜀)
- 엣지 5축:
  - 빈 값·경계: `test_이름이_빈_단계도_막대_숫자_뒤에_몇_분째다` · `test_사이드바_단계는_기본_폭_26칸_안이다` (`test_core_board_render.py`)
  - 비정상 입력: `test_단계가_없거나_못_읽으면_몇_분째만이다` (`test_core_board_render.py`)
  - 실패 경로: 해당 없음: 기존 `test_레포_herdr_설정이_config_check를_통과한다`가 본다
  - 상태 전이: `test_한_시간이_넘어도_상태판과_같은_분_수다` (`test_core_board_render.py`)
  - 동시성: 해당 없음: 같은 바퀴의 같은 값(`row["minutes"]`)을 두 곳이 쓴다
  - 그 밖: `test_사이드바_rows에_step과_waiting이_있다` (`test_config.py`, 기대 값을 새 rows로 바꿈) · `test_사이드바_단계는_이름_대신_몇_분째다` (`test_core_board_render.py`) · `test_칸마다_step과_waiting_토큰을_보고하고_blocked면_승인_창이다` (`test_board_cleanup_herdr.py`, step 토큰에 이름이 없고 끝 「n분」이 상태판 트랙 줄과 같음)

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. 검증 세션이 레포 `herdr/config.toml`과 이 맥 `~/.config/herdr/config.toml`을 읽기만 해서 diff가 비었는지 본다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)를 읽지 않는다. 이 맥 `~/.config/herdr`를 고치지 않는다.
- 🔴 사용자 herdr 기본 세션 · 실제 지휘 · 상태판 칸에 명령을 보내지 않는다.
