# claude-dotfiles

내 맥의 Claude Code 환경(`~/.claude`)을 다른 맥에서도 그대로 쓰기 위한 동기화 레포. 명령은 `./sync.sh` 하나다.

> ⚠️ 이 파일은 **이 레포에서 일할 때** 읽는 프로젝트 지침이다. 모든 프로젝트에 적용되는 전역 지침은 `claude/CLAUDE.md`(sync.sh가 `~/.claude/CLAUDE.md`로 복사)다. 둘을 섞지 않는다.

## 🔴 CRITICAL — 어기면 사고

- **비밀값 · 회사 식별자를 레포에 넣지 않는다.** 회사 정보는 비공개 레포 `claude-env-private`가 맡는다. sync.sh가 키 모양을 보면 멈춘다(`sync.sh:192-193`)
- **홈 절대 경로를 쓰지 않는다.** `__HOME__` 자리표시로 저장한다
- **`.gitignore`는 허용 목록이다.** 새 최상위 파일 · 폴더는 `!/<이름>`을 더해야 커밋된다
- **훅 끄기 금지** (`HUSKY=0` · `core.hooksPath` 바꾸기 등). `--no-verify`는 deny가 막는다
- **PR은 `claude-harness:pr-write` 스킬로 만든다.** `gh pr create`를 직접 부르지 않는다

## 검증

- lint: bash 문법(`bash -n`) · 파이썬 파싱 · JSON(`jq empty`) 검사
- test: `herdr/seat` 테스트(`unittest`). 통합 테스트(`*_herdr.py`)는 기대는 코드가 바뀔 때만 돌고(`--all`이면 전부), herdr · cc가 없으면 건너뛴다

> 정본은 [.claude/harness.json](.claude/harness.json)의 `verify`다. 여기와 어긋나면 `harness-doctor` 검사 1이 잡는다.

## 구조

- 진입점: `sync.sh` (export → 변경 검사 → pull → import)
- `claude/` → `~/.claude/` · `agents/` → `~/.agents/` · `ccstatusline/` → `~/.config/ccstatusline/`
- 레포에 넣는 범위 · 이유는 [README.md](README.md)

## 결정 기록

아키텍처 결정은 `docs/{feature-YYYY-MM-DD}/ADR.md`에 남긴다.

## 규칙·참고

- `.claude/rules/` — **자동 로드.** `paths:`에 걸리는 파일을 만질 때 들어온다
- `.claude/references/` — **자동 로드 안 됨.** rules의 ⏬ 트리거로만 연다
- `.claude/README.md` — 어떤 상황에 무엇을 부르는지
