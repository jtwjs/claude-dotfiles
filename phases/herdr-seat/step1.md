# Step 1: config-files

## 읽어야 할 파일

- CLAUDE.md, docs/herdr-seat-2026-12-04/{PRD,ARCHITECTURE,ADR}.md
- `.gitignore` (허용 목록 방식)
- 테스트: `herdr/seat/test_config.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-1(설정 파일 부분) · AC-2 — herdr 자체 알림 · 소리를 끄고, Ghostty 글꼴 두 줄을 레포로 옮긴다. AC-1의 실행 부분(이름 붙인 세션의 `notification show`)은 Step 5 통합 테스트가 본다

## 작업

- `herdr/config.toml`(새 파일)을 만든다. 들어갈 것:
  - 맨 위 주석: 정본은 이 레포의 `herdr/config.toml`이고 `sync.sh`가 받기만 해서 `~/.config/herdr/config.toml`에 깐다, 맥에서 고치면 다음 sync 때 diff로 묻는다
  - 최상위 `onboarding = false`
  - `[ui.toast]` 아래 `delivery = "off"` (주석: 승인 창 · 시간 초과 알림은 seat board가 낸다)
  - `[ui.sound]` 아래 `enabled = false` (주석: 끝남은 알리지 않는다)
  - 그 밖의 키는 넣지 않는다(기본값 그대로)
- `ghostty/config.ghostty`(새 파일)를 만든다. 아래 내용 그대로 두고, 맨 위에 「정본은 이 레포의 `ghostty/config.ghostty`, `sync.sh`가 받기만 해서 깐다」 주석 한 줄을 더한다. 키 바인딩은 더하지 않는다:
  ```
  # Ghostty 설정 — 2026-11-24 iTerm2에서 전환하며 iTerm2 기본 프로필 글꼴을 옮김
  # 고친 뒤 cmd+shift+, 로 다시 읽기. 전체 기본값: ghostty +show-config --default --docs

  # p10k 프롬프트 아이콘용 Nerd Font (iTerm2와 같은 글꼴 · 크기)
  font-family = "MesloLGS NF"
  font-size = 13
  ```
- `.gitignore`는 검증 세션이 이미 `!/herdr/` · `!/ghostty/` · `!/docs/` · `!/phases/`를 더했다. 고치지 않는다
- 🔴 레포 CLAUDE.md CRITICAL 인용: 「비밀값 · 회사 식별자를 레포에 넣지 않는다」 · 「홈 절대 경로를 쓰지 않는다」 · 「`.gitignore`는 허용 목록이다」

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test`(`python3 -m unittest discover -s herdr/seat -p "test_*.py"`) 통과
- 엣지 5축(`herdr/seat/test_config.py`의 테스트 이름):
  - 빈 값·경계: `test_herdr_설정에_onboarding_false가_최상위에_있다`
  - 비정상 입력: 해당 없음: 입력을 받지 않는 정적 파일이다
  - 실패 경로: 해당 없음: 정적 파일이라 실패 경로가 없다(실행 확인은 Step 5)
  - 상태 전이: `test_herdr_설정은_자체_알림과_소리를_끈다`
  - 동시성: 해당 없음: 정적 파일
  - 그 밖: `test_ghostty_설정에_지금_글꼴_두_줄이_그대로_있다` · `test_설정_파일에_홈_절대_경로가_없다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. ARCHITECTURE 「코드 지도」의 두 설정 파일 줄과 대조한다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/herdr-seat/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/` 의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)를 읽지 않는다. `~/.config/herdr` · `~/.config/ghostty`도 쓰지 않는다(설치는 Step 6의 `sync.sh`).
