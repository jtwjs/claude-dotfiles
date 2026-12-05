# Step 16: sidebar-step-row

> 앞 단계 PR 사람 확인 수정 step. 뒤 단계 PR에 들어간다. 번호는 뒤 단계 step(11~14) 번호를 그대로 두려고 16으로 붙였다.

## 읽어야 할 파일

- CLAUDE.md, docs/seat-view-2026-12-05/DESIGN-DOC.md — 「4. 고른 안」 사이드바 줄, 「5. 확인한 사실」 rows 줄
- `herdr/config.toml` — `[ui.sidebar.agents]`
- 테스트: `herdr/seat/test_config.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-7 · AC-8 보강 — 사이드바 칸마다 단계가 보인다
- 왜: 사람 확인(2026-12-05)에서 사이드바 첫 줄에 이름(`claude-dotfiles-seat-view-verify`)과 `$step`을 같이 두니, 기본 폭 26칸에서 단계가 「11...」로 잘렸다. 지휘가 이 맥 herdr 설정을 아래처럼 바꿨고 `herdr config check` · `reload-config`가 통과했다. 레포가 다르면 머지 뒤 `sync.sh`가 diff를 묻는다

## 작업

1. `herdr/config.toml`의 `[ui.sidebar.agents]` 주석 줄과 rows 줄을 아래 두 줄로 바꾼다. 글자 하나까지 같게(이 맥 설정과 같아야 한다)

```
# 사이드바 칸 줄: 상태 기호 · 이름, 둘째 줄에 단계(이름이 길어 한 줄에 두면 잘린다), 셋째 줄에 기다리는 대상. $step · $waiting은 seat board가 칸 메타데이터로 보고한다
rows = [["state_icon", "agent"], ["$step"], ["$waiting"]]
```

- 🔴 다른 줄은 바꾸지 않는다. `seat.py`의 단계 글(막대 · 숫자 · 이름)도 그대로다(아래 트랙 결정)

## 트랙 결정 (주체: 트랙, ADR-026)

- 결정: 사이드바 단계 글은 그대로 두고, 26칸을 넘는 뒤쪽(step 이름)은 herdr가 잘라 보이게 둔다
- 대안: 사이드바 단계에서 막대를 빼 이름을 더 보이기 · 이름을 줄임표로 직접 줄이기(둘 다 `seat.py` 고침)
- 고른 이유: 사람 확인에서 걸린 것(숫자가 안 보임)은 줄 나눔으로 풀린다. step 이름 전체는 상태판 트랙 줄에 있다. 고칠 곳이 설정 두 줄로 끝난다
- 감수한 대가: 긴 step 이름은 사이드바에서 뒤가 잘려 보인다(예: `▓▓▓▓░ 11/15 measure-viewer-tools` 32자)

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과(herdr가 없으면 config check 테스트는 건너뜀)
- 엣지 5축:
  - 빈 값·경계: 해당 없음: 설정 값 하나라 경계가 없다
  - 비정상 입력: 해당 없음: 입력이 없다
  - 실패 경로: 해당 없음: 기존 `test_레포_herdr_설정이_config_check를_통과한다`가 본다
  - 상태 전이: 해당 없음: 상태가 없다
  - 동시성: 해당 없음: 동시에 도는 것이 없다
  - 그 밖: `test_사이드바_rows에_step과_waiting이_있다` (`test_config.py`, 기대 값을 새 rows로 바꿈)

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. 검증 세션이 레포 `herdr/config.toml`과 이 맥 `~/.config/herdr/config.toml`을 읽기만 해서 diff가 비었는지 본다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)를 읽지 않는다. 이 맥 `~/.config/herdr`를 고치지 않는다.
- 🔴 사용자 herdr 기본 세션 · 실제 지휘 · 상태판 칸에 명령을 보내지 않는다.
