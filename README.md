# claude-dotfiles

> ⚠️ 이 레포는 보관됐다(2026-12). 내용은 [jtwjs/claude-harness](https://github.com/jtwjs/claude-harness)의 [`dotfiles/`](https://github.com/jtwjs/claude-harness/tree/main/dotfiles)로 옮겨 갔다(출발 커밋 646a65b). 새 변경은 그쪽에 한다. 이 레포는 옛 히스토리로만 둔다.

내 맥의 Claude Code 환경을 다른 맥에서도 그대로 쓰기 위한 레포다. 명령은 `./sync.sh` 하나다.

## 세 레포의 관계

```
새 맥       claude-dotfiles  ./sync.sh  →  ~/.claude 설정 + 플러그인 자동 설치(claude-harness 포함)
새 프로젝트  /project-new  →  stack-kits 코드 뼈대(degit)  →  /harness-init
기존 레포    /harness-init
```

| 레포 | 맡는 것 | 어디에 남나 | |
|---|---|---|---|
| [claude-dotfiles](https://github.com/jtwjs/claude-dotfiles) | 내 맥의 Claude Code 환경: 전역 CLAUDE.md, 응답 말투(output style), 상태줄, 플러그인 목록, 개인 스킬 | `~/.claude/` | 📍 지금 여기 |
| [claude-harness](https://github.com/jtwjs/claude-harness) | 레포에서 AI와 일하는 방식(작업 절차): 스킬, 에이전트, 훅, 템플릿, 스크립트 | 플러그인 + 각 레포의 `.claude/`·`_brain/` | |
| [stack-kits](https://github.com/jtwjs/stack-kits) | 새 프로젝트의 코드 뼈대: kotlin-spring, nextjs, fullstack | 새 레포의 코드 | |

경계: 작업 절차(SDD 단계처럼 순서가 있는 것)는 claude-harness, 그 밖의 개인 설정(말투·상태줄·래퍼)은 이 레포. 이 레포의 파일이 하네스 스크립트를 부르는 경우(상태줄 트랙 요약, `daily-hub`)는 설치된 하네스 경로(`~/.claude/plugins/marketplaces/jtwjs-plugins/`)를 쓴다.

## 빠른 시작

새 맥에서 Claude Code를 설치하고 한 번 로그인한 뒤([설치 방법](https://code.claude.com/docs/en/setup)) 실행한다. 상태줄 3줄째와 `daily-hub`는 `python3`가 필요하다(Xcode 명령줄 도구의 `/usr/bin/python3`로 충분).

```bash
brew install jq oven-sh/bun/bun
brew install herdr     # 지휘 자리 seat.py · herdr 연동 SessionStart 훅
brew install gh        # seat.py · 하네스(인증은 아래 체크리스트의 gh auth login)
brew install --cask ghostty         # ghostty/config.ghostty를 받는 터미널
# Node(npx) 필요: MCP 서버 context7이 npx로 뜬다(설치 방법은 자유, brew · nvm 등)
brew install --cask font-d2coding   # Ghostty 한글 글꼴(ghostty/config.ghostty)
bun add -g ccstatusline@2.2.19
curl -fsSL https://plannotator.ai/install.sh -o /tmp/pn-install.sh && bash /tmp/pn-install.sh --minimal --verify-attestation   # plannotator 바이너리만(훅·설정은 플러그인이 맡는다)
git clone https://github.com/jtwjs/claude-dotfiles.git ~/repos/claude-dotfiles
cd ~/repos/claude-dotfiles && ./sync.sh --first
```

## 무엇이 들었나

| 옮기는 것 | 레포 위치 |
|---|---|
| 상태줄 4줄: ① 모델·컨텍스트·5시간·주간 사용량 ② worktree·브랜치·변경·세션 이름 ③ SDD 진행·마지막 요청(지휘 자리면 트랙 요약) ④ 하네스 스킬 권고 | `ccstatusline/settings.json`, `claude/statusline-*` |
| 하루 마감 페이지 래퍼 `daily-hub`(하네스 `scripts/daily-hub` 호출, 연 날 기록)와 설정(vault 학습 폴더) | `claude/bin/daily-hub`, `claude/daily-hub.json` |
| 모델·effort, Opus 5.5 자동 압축 400k(2026-10-31), 전체 화면 TUI, 알림 토글, 미리 허용한 명령, 알림음 훅 | `claude/settings.json` |
| 플러그인 4개 켬: claude-harness, karpathy-skills, claude-md-management, plannotator (understand-anything은 등록만, 꺼 둠) | `claude/settings.json` |
| 전역 `CLAUDE.md` | `claude/CLAUDE.md` |
| output style (`finn-brief` 등) | `claude/output-styles/` |
| `npx skills`로 받은 스킬: find-skills 등 | `agents/skills/` |
| MCP 서버 context7 | `claude/mcp-servers.json` |
| herdr 설정(자체 알림 · 소리 끔) → `~/.config/herdr/config.toml` | `herdr/config.toml` |
| Ghostty 설정(글꼴) → `~/.config/ghostty/config.ghostty` | `ghostty/config.ghostty` |
| 지휘 자리 스크립트 `up` · `track` · `board` → `~/.config/herdr/seat/seat.py` | harness-studio 레포 `seat/seat.py`(그 레포 `./install.sh`로 깐다) |
| 셸 alias 7개 → `~/.config/zsh/aliases.zsh`. `~/.zshrc`에 부르는 줄이 없으면 받기 때 끝에 한 줄 더한다(아래 「셸 alias」) | `zsh/aliases.zsh` |
| herdr 연동 SessionStart 훅 줄(herdr가 Claude 세션을 칸에 잇는다). 훅이 부르는 `~/.claude/hooks/herdr-agent-state.sh`는 herdr가 관리하는 파일이라 옮기지 않고, 새 맥에서 `herdr integration install claude`로 깐다 | `claude/settings.json` |

옮기지 않는 것: autoMode 규칙(회사 정보 포함), aside-browser 스킬(Aside 앱 관리), 로그인·대화 기록·캐시, claude.ai 커넥터와 동기화 스킬(계정에 따라온다), 아래 키 3개.

자동화 잡·launchd·상태 파일·메모리·아티팩트 원본은 회사 식별자가 섞여서 비공개 레포 `jtwjs/claude-env-private`가 맡는다(`bootstrap.sh`).

## 새 맥 · 새 Claude 계정 체크리스트

```
1. Claude Code 설치 → claude 로그인(구독 계정. launchd의 claude -p 도 이 로그인으로 돈다)
2. 위 빠른 시작 → ./sync.sh --first
   회사 식별자 목록 ~/.config/claude-dotfiles/company-patterns 를 만든다(없으면 sync.sh가 회사 식별자 검사를 건너뛴다)
   herdr를 쓰면 → herdr integration install claude (settings 의 SessionStart 훅이 부르는 스크립트를 깐다)
   지휘 자리를 쓰면 → harness-studio clone → ./install.sh (seat.py를 깐다)
3. gh auth login(개인 jtwjs + 새 회사 계정) → claude-env-private clone → ./bootstrap.sh (새 회사는 portable 만 · 같은 회사 기기 교체는 --company <이름>)
4. claude.ai 커넥터 다시 연결: Slack · Atlassian · GitBook · Claude Docs · Chrome 확장
5. 확인: claude -p 로 Slack 자기 DM 1건 → 오면 루틴·자동화 잡이 돈다
6. 새 계정이면 아티팩트를 claude-env-private/artifacts 에서 다시 올린다(URL이 바뀜 → map.tsv)
7. vault·작업 레포 clone(repos.tsv), 레포별 .env 는 env-keys.md 키 이름 보고 비밀번호 관리자에서 채운다
```

확인 생략 키 3개 `skipDangerousModePermissionPrompt`, `skipAutoPermissionPrompt`, `remoteControlAtStartup`는 필요하면 새 맥의 `~/.claude/settings.json`에 직접 넣는다.

## 어떻게 도나

```
./sync.sh
  이 맥 → 레포로 내보낸다. 변경이 생겼나?
    예     → 멈춘다. git diff 확인 → commit·push → 다시 ./sync.sh
    아니오 → git pull → 이 맥에 적용 → Claude Code 재시작
```

herdr · Ghostty 설정, 셸 alias는 레포가 정본이라 레포에서 고치고 `./sync.sh`로 받는다(맥에서 고치면 다음 sync 때 diff로 묻는다). `claude/` · `agents/`와 방향이 반대다. `seat.py`는 harness-studio 레포가 정본이고 그 레포 `install.sh`로 깐다.

`--first`는 내보내기를 건너뛰고 받기만 한다. `--yes`는 실행되는 설정 확인(y/N)을 묻지 않고 적용한다(자동 받기가 쓴다). 둘은 같이 쓸 수 있다. 같은 레포에서 `sync.sh`가 이미 돌고 있으면 둘째는 바로 끝난다(종료 75). 재시작 후 플러그인이 안 보이면 `/reload-plugins`, 설정 출처는 `/status`로 본다.

모델 선택이나 슬래시 명령(effort · autocompact 등)으로 바꾼 값은 `settings.json`의 `modelSettings`에 직접 써질 수 있어(추정) 내가 고치지 않은 변경이 diff에 섞일 수 있다. 모르는 변경이 보이면 커밋 전에 확인한다.

## 자동 받기

dotfiles PR이 main에 머지되면 이 맥이 스스로 받는다. launchd `local.claude-dotfiles.sync`가 15분마다(그리고 로그인 때) `launchd/sync-auto.sh`를 부른다.

```
sync-auto.sh
  git fetch origin main  (실패하면 기록만, 알리지 않는다: 오프라인일 때 알림이 쌓이지 않게)
  원격 main이 이 맥보다 앞섰나?
    아니오 → 아무것도 하지 않는다
    예     → 레포가 main이고 커밋 안 된 변경이 없나? 아니면 알린다
             ./sync.sh --yes  (확인 y/N만 건너뛴다. 비밀값 검사 · 내보내기 멈춤은 그대로)
             실패(내보내기 멈춤 · pull 실패 · 비밀값 검사 등) → 맥 알림 + 기록
```

- 기록은 `~/Library/Logs/claude-dotfiles-sync.log`다. 같은 실패가 이어지면 알림은 한 번만 뜨고, 받기에 성공하면 다시 알린다.
- 레포 작업 트리에 커밋 안 된 변경이 있으면 받지 않고 알린다. export가 그 수정을 덮어 지우기 때문이다.
- 자동 받기는 커밋 · push를 하지 않는다. 「내보내기 멈춤」이나 「커밋 안 된 변경」 알림이 오면(내보내기 멈춤 뒤 다음 주기부터는 뒤의 글로 바뀐다) 레포의 변경을 확인해 손으로 commit · push한다. 그 뒤 다음 주기에 다시 받는다.
- 손으로 `./sync.sh`를 돌리면 지금처럼 확인을 묻는다.

켜기(레포 폴더에서 한 번):

```bash
sed "s|__REPO__|$PWD|" launchd/local.claude-dotfiles.sync.plist > ~/Library/LaunchAgents/local.claude-dotfiles.sync.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/local.claude-dotfiles.sync.plist
```

끄기: `launchctl bootout gui/$(id -u)/local.claude-dotfiles.sync` 뒤 plist 파일을 지운다. 이 launchd는 회사 식별자가 없어 이 레포에 둔다(다른 자동화 잡은 `claude-env-private`).

## 셸 alias

자주 치는 명령을 줄인다. git alias는 두지 않는다(oh-my-zsh git 플러그인이 준다). 고칠 때는 `zsh/aliases.zsh`를 고치고 `./sync.sh`로 받는다.

| alias | 원래 명령 | 하는 일 |
|---|---|---|
| `c` | `claude` | Claude Code 새 세션을 연다 |
| `cr` | `claude --resume` | 지난 세션 목록에서 골라 이어서 연다 |
| `cc` | `claude -c` | 이 폴더의 가장 최근 세션을 바로 이어서 연다 |
| `sv` | `python3 ~/.config/herdr/seat/seat.py view` | herdr 지휘 자리 진행판을 한 번 본다 |
| `sb` | `python3 ~/.config/herdr/seat/seat.py board --conductor conductor --timeout-min 15 --interval 2` | 지휘 세션용 진행판을 띄운다. 2초마다 갱신하고 15분 조용하면 알린다. 맨 위 칸은 지휘 진행판 「지금 하는 묶음」의 전체 진행이다 |
| `nu` | `nvm use` | 폴더의 `.nvmrc`에 적힌 Node 버전으로 바꾼다 |
| `pf` | `pnpm --filter` | 모노레포에서 패키지 하나만 골라 pnpm 명령을 돌린다 |

`cc`는 대화형 셸에서 시스템 C 컴파일러 `cc`를 가린다. 스크립트 · Makefile은 alias를 읽지 않아 영향이 없다. 셸에서 컴파일러를 부를 때는 `command cc`로 친다.

## 원칙·안전장치

- 비밀값(API 키·토큰 모양)이나 회사 식별자가 보이면 `sync.sh`가 멈춘다. 회사 식별자 목록은 공개 레포에 두지 않고 `~/.config/claude-dotfiles/company-patterns`(한 줄에 정규식 하나, 빈 줄 · 주석 줄 · 줄 앞뒤 공백 · CRLF · BOM 없이)에 둔다. 파일이 비었거나 빈 줄 · 줄 앞뒤 공백 · CR · BOM이 있으면 멈추고, 파일을 읽을 수 없거나 정규식 문법이 틀리면(대부분의 문법 오류) grep 오류로 멈춘다. 이 파일이 없으면 회사 식별자 검사만 건너뛴다.
- `.gitignore` 허용 목록에 있는 것만 올라간다.
- 훅·권한·플러그인·상태줄·MCP가 바뀌면 diff를 보여 주고 [y/N] 확인 뒤에만 적용한다. 자동 받기(`--yes`)만 이 확인을 건너뛴다. 머지된 PR의 실행 설정이 사람 눈 없이 깔리는 대가를 받아들였다(`docs/sync-auto-2026-12-18/ADR.md`).
- 적용 전 원래 파일을 `~/.claude/backups/dotfiles-날짜/`에 백업한다.
- 홈 경로는 `__HOME__`으로 저장해 사용자 이름이 다른 맥에서도 맞는다.

## 관리자용

- 첫 적용 뒤 Claude Code가 설정 형식을 바꿔(예: `opus` → `opus[1m]`) 다음 `./sync.sh`가 멈출 수 있다. 버릴 거면 `git checkout -- .`, 맞으면 commit·push 한다.
- 상태줄 스크립트를 추가하면 `sync.sh`의 `STATUS_SCRIPTS`에, 그 밖의 단일 파일은 `EXTRA_FILES`에 넣는다. 안 넣으면 export도 import도 안 된다.
- 하네스 스크립트를 부르는 파일은 하네스를 release한 뒤에야 새 맥에서 돈다(설치 경로를 읽기 때문). 하네스가 없으면 그 조각만 비고 오류는 내지 않는다.
- 테스트는 `python3 -m unittest discover -s tests`(`verify.test`)로 돈다. sync.sh 테스트 5개다.
