# Step 6: sync-install

## 읽어야 할 파일

- CLAUDE.md, docs/herdr-seat-2026-12-04/{PRD,ARCHITECTURE,ADR}.md — 특히 ADR-001 결정(동기화: 받기만), ARCHITECTURE 「불변 규칙」 둘째 줄 · 「배포와 롤백」
- `sync.sh` 전체(특히 5. import 단계: `STATUS_SCRIPTS` 비교 · `.pending/changed` · [y/N] · 백업 `BK` · 복사)
- `README.md` 「무엇이 들었나」 「어떻게 도나」
- `.claude/rules/non-obvious-patterns.md` 「[동기화]」 줄

## 의도

- 채우는 수용 조건: AC-3 — `sync.sh`가 herdr · Ghostty 설정과 `seat.py`를 `~/.config/` 아래에 깐다(받기만). 실제 확인은 머지 뒤 이 맥에서 사람이 돌리는 `./sync.sh`

## 작업

`sync.sh`

- 맨 위 변수 자리에 `CONFIG_FILES="herdr/config.toml herdr/seat/seat.py ghostty/config.ghostty"`와 주석(레포 → `~/.config` 받기만, 레포가 정본. export하지 않는다)
- 5. import 단계, `STATUS_SCRIPTS` 비교 루프 바로 뒤에: 파일마다 `cmp -s "$REPO/$f" "$HOME/.config/$f"`가 다르면 `── $f 변경 ──`을 출력하고, `~/.config` 쪽 파일이 있으면 `diff -u` 앞 40줄을 보이고, `$f`를 `$P/changed`에 덧붙인다(기존 [y/N] 확인이 그대로 묻는다)
- 백업 루프(`BK`)에 `$HOME/.config/$f` 셋을 더한다(있을 때만). 세 파일 이름이 서로 달라 백업 폴더에서 겹치지 않는다
- 복사: 파일마다 `mkdir -p "$(dirname "$HOME/.config/$f")"` 뒤 `cp`. `seat.py`는 `chmod +x`
- 🔴 `~/.config/herdr`를 `rm -rf` 하거나 통째로 덮지 않는다(소켓 · 로그 · 세션 파일이 있다). 위 세 파일만 쓴다
- export 단계(2.)는 고치지 않는다. 비밀값 검사는 레포 전체를 이미 훑는다
- `set -euo pipefail` 아래에서 `diff`가 1로 끝나도 멈추지 않게 한다(`|| true` 또는 `if`)

`README.md`

- 「무엇이 들었나」 표에 세 줄: herdr 설정(`herdr/config.toml` → `~/.config/herdr/config.toml`) · Ghostty 설정(`ghostty/config.ghostty` → `~/.config/ghostty/config.ghostty`) · 지휘 자리 스크립트(`herdr/seat/seat.py` → `~/.config/herdr/seat/seat.py`, `up` · `track` · `board`)
- 「어떻게 도나」에 한 줄: herdr · Ghostty 설정과 `seat.py`는 레포가 정본이라 레포에서 고치고 `./sync.sh`로 받는다(맥에서 고치면 다음 sync 때 diff로 묻는다). `claude/` · `agents/`와 방향이 반대다

- 🔴 레포 CLAUDE.md CRITICAL 인용: 「홈 절대 경로를 쓰지 않는다. `__HOME__` 자리표시로 저장한다」 — `sync.sh`에서는 `$HOME`을 쓴다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과(`bash -n sync.sh` 포함)
- `verify.test` 통과(기존 테스트가 깨지지 않는다)
- `tdd: false` 이유: `sync.sh` 받기 단계는 `/dev/tty`로 [y/N]을 묻고 실제 홈의 `~/.claude` · `~/.config`를 다뤄, 자동 테스트로 돌리면 실제 홈을 건드리거나 확인 단계에서 멈춘다. 확인은 lint와 머지 뒤 이 맥 실제 실행(AC-3)으로 한다
- 엣지 5축: 해당 없음(`tdd: false`)

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. diff를 읽어 ARCHITECTURE 「불변 규칙」 둘째 줄(세 파일만 쓴다)과 대조한다. `rm -rf` · 디렉터리 통째 복사가 새로 생기지 않았는지 본다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/herdr-seat/index.json`에 적는다(구현 세션은 적지 않는다).
4. (지휘 조건, 2026-12-04) 머지 뒤 실제 홈에 `./sync.sh`를 돌리기 전에 검증 세션이 지휘에 한 줄 알린다. 돌린 뒤 보고에 덮어쓰기 전 백업 경로와, `~/.config/ghostty/config.ghostty`에 지금 글꼴 두 줄이 그대로 있는지를 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/` 의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래를 읽지 않는다.
- 🔴 `./sync.sh`를 실행하지 않는다(export가 이 맥 `~/.claude`로 레포를 덮고, import가 전역 설정을 바꾼다). 실행은 머지 뒤 사람이 한다.
