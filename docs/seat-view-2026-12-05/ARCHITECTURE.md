# 지휘 탭 보는 자리(seat-view) ARCHITECTURE

> 설계서 `DESIGN-DOC.md` 최종본(f53f501)과 PRD를 따른다. 줄 끝 `(← 칸 이름)`은 설계서 출처, `(← 검증 세션)`은 설계서에 없고 이 문서에서 처음 정한 구현 사항이다(주체: 트랙, 하네스 레포 ADR-026).

## 개요

- 새 최상위 폴더는 없다. `herdr/seat/seat.py` 한 파일에 하위 명령 여섯(`ask` · `answer` · `withdraw` · `label` · `bar` · `view`)을 더하고, `board` · `up`을 고친다 (← 4. 고른 안과 버린 안)
- 상태판이 바깥(herdr · gh · git · 파일)을 읽는 곳 하나다. 판정 결과를 `board.json`에 쓰고, 보는 칸 · 탭 줄 명령은 그 파일을 읽는다 (← 4. 고른 안과 버린 안)
- 질문 파일은 지휘만 `seat.py` 명령으로 쓴다. 상태판 · 보는 칸은 읽기만 한다 (← 4. 고른 안과 버린 안)
- 보는 칸은 curses 없이 직접 그리는 터미널 앱이다. 글은 glow, SVG는 rsvg-convert, 그림은 Kitty 그래픽으로 낸다. 바깥 명령이 없으면 안내 한 줄로 떨어진다 (← 4. 고른 안과 버린 안)
- 지금 구조(코어 함수 · 셸 · 하위 명령)를 그대로 따른다. 판정 · 계산 · 그리기는 입출력 없는 코어 함수로 두고, 바깥 호출은 셸 쪽에 둔다 (← 검증 세션)

## 계층 배치

```mermaid
flowchart TB
  subgraph SEAT[herdr/seat/seat.py]
    CLI[하위 명령<br/>up★ · track · board★ · ask★ · answer★ · withdraw★ · label★ · bar★ · view★]
    SHELL[셸<br/>herdr · gh · git · ps · glow★ · rsvg-convert★ · 파일 · osascript]
    CORE[코어<br/>질문 파일★ · 단계★ · 지울 후보★ · 헛깨움★ · 상태판 그리기★ · 글 덩어리★ · ANSI 자르기★ · Kitty 신호★]
  end
  CFG[herdr/config.toml★<br/>사이드바 rows · 탭 줄 · symbols]
  SYNC[sync.sh★<br/>herdr 스킬 단계]
  CLI --> SHELL --> CORE
  CFG -. tab_bar_right .-> CLI
  SYNC -->|herdr --skill| SK[~/.claude/skills/herdr/SKILL.md]
```

★ 이번에 생기거나 바뀌는 칸이다.

| 층 | 책임 | 출처 |
|---|---|---|
| 설정 | 사이드바 에이전트 줄에 `$step` · `$waiting`, 탭 줄 오른쪽에 `seat.py bar`, 상태 기호 `symbols`. 자체 알림 · 소리 끔은 그대로 | 맥락 |
| 하위 명령 | 인자를 읽고 셸 함수를 차례로 부른다. 질문 명령 · `bar` · `view`는 herdr를 부르지 않는다 | 검증 세션 |
| 셸 | herdr CLI · gh · git · ps · glow · rsvg-convert 호출과 결과 읽기, 상태 폴더 파일 덧붙이기 · 바꿔 쓰기, osascript 알림, 터미널 원시 모드 · 키 읽기 · 화면 쓰기 | 검증 세션 |
| 코어 | 입출력 없는 함수. 질문 파일 읽기와 열린 질문 · 이름표, 질문 대기 시간 초과 예외, `index.json` 단계 읽기, 지울 후보 판정, 헛깨움 판정, 상태판 줄 그리기, 설계서를 글 덩어리 · 그림 줄로 나누기, ANSI를 지키며 자르기, Kitty 신호 만들기, 그림 경로가 worktree 안인지 | 검증 세션 |
| 설치 | `sync.sh` 받기 단계에서 `herdr --skill`로 스킬을 만든다. export는 `herdr` 스킬을 건너뛴다 | 4. 고른 안과 버린 안 |

## 데이터 흐름

```mermaid
flowchart LR
  C[지휘<br/>seat.py ask · answer · withdraw] -->|덧붙이기| QF[(questions.jsonl)]
  BD[상태판 2초] -->|agent list · report-metadata · prompt| HD[herdr]
  BD -->|5분: pr list| GH[gh]
  BD -->|worktree list · status| GIT[git]
  BD -->|읽기| QF
  BD -->|읽기| PH[(트랙 worktree<br/>phases index.json)]
  BD -->|tool_use · 응답 끝| TS[(지휘 대화 기록)]
  BD -->|바꿔 쓰기| BJ[(board.json)]
  BD -->|넣음 · 미룸 · cleanup| WJ[(wake.jsonl)]
  BAR[seat.py bar 5초] -->|읽기| BJ
  VW[seat.py view] -->|읽기| BJ
  VW -->|읽기| QF
  VW -->|설계서 · 그림| DOC[(트랙 worktree 설계서)]
  VW -->|글 덩어리| GL[glow]
  VW -->|SVG| RS[rsvg-convert]
  RS --> CA[(상태 폴더 그림 캐시)]
```

- 질문 파일 · `board.json` · 그림 캐시는 상태 폴더(`~/.local/state/herdr-seat`, `SEAT_STATE_DIR`) 아래에 둔다 (← 4. 고른 안과 버린 안)
- `board.json`은 같은 폴더 임시 파일에 쓰고 이름을 바꾼다. 읽는 쪽은 반쯤 쓴 파일을 보지 않는다 (← 검증 세션)
- `board.json`에 쓴 시각을 넣는다. 읽는 쪽은 10초보다 오래됐으면 「상태판 n분 전」을 보인다 (← 4. 고른 안과 버린 안)
- 지휘 대화 기록에서는 지금처럼 응답 줄을 이어 읽고, `tool_use`의 `name` · Bash `input.command`와 응답 끝(`stop_reason`)만 더 본다. 대화 글은 읽지 않는다 (← 4. 고른 안과 버린 안)

## 경계 · 의존 방향

- 하위 명령 → 셸 → 코어 한 방향이다. 코어는 셸 · 바깥 명령 · 파일을 모른다(시각 · 내용은 인자로 받는다) (← 검증 세션)
- 보는 칸 · 탭 줄은 상태판을 부르지 않고 파일만 읽는다. 상태판도 보는 칸을 모른다 (← 4. 고른 안과 버린 안)
- 보는 칸이 바깥 명령(glow · rsvg-convert · git)을 부를 때 상태판 판정을 다시 하지 않는다. 판정은 `board.json` 것을 쓴다 (← 4. 고른 안과 버린 안)
- 질문 파일을 쓰는 함수는 질문 명령 셋만 부른다. 상태판 · 보는 칸 코드에서는 부르지 않는다 (← 우리 칸)

## 상태 관리 규약

| 파일 | 누가 쓰나 | 꼴 | 출처 |
|---|---|---|---|
| `questions.jsonl` | 지휘(`ask` · `answer` · `withdraw`) | JSON Lines, 덧붙이기만. 줄 종류 `ask` · `answer` · `withdraw` | 4. 고른 안과 버린 안 |
| `board.json` | 상태판 | JSON 하나, 바퀴마다 바꿔 쓰기 | 4. 고른 안과 버린 안 |
| `wake.jsonl` | 상태판 | 지금 꼴 + 새 종류 `cleanup`(경로 · 레포) | 4. 고른 안과 버린 안 |
| `tracks.jsonl` | `up` · `track` · 상태판 | 지금 그대로 | 맥락 |
| `img/<해시>.png` | 보는 칸 | rsvg-convert 결과. 이름은 SVG 내용 해시 | 4. 고른 안과 버린 안 |

- 열린 질문 = 질문 줄은 있고 같은 이름표의 답 · 물림 줄이 없는 것 (← 4. 고른 안과 버린 안)
- 질문이 닫힌 시각 = 그 이름표 답 · 물림 줄의 시각. 그 트랙의 시간 초과 구간 시작은 「구간 시작과 닫힌 시각 중 늦은 쪽」이다 (← 8. 상황별 동작)
- 상태판이 본 이름표 집합 · 깨운 worktree 집합 · 마지막 gh 결과는 상태판 메모리에 둔다. 깨운 worktree는 켤 때 `wake.jsonl`의 `cleanup` 넣음 줄로 다시 채운다(다시 켜도 같은 경로로 두 번 깨우지 않는다) (← 8. 상황별 동작)
- 다시 켜진 상태판은 첫 바퀴에 본 열린 질문을 모두 「본 것」으로 넣고 울리지 않는다 (← 8. 상황별 동작)
- glow 출력 캐시는 보는 칸 메모리에 (글 덩어리 해시 · 너비)로 둔다. 파일로 남기지 않는다 (← 4. 고른 안과 버린 안)

## 불변 규칙

- 질문 파일은 지휘의 질문 명령만 쓴다. 상태판 · 보는 칸 · 탭 줄은 질문 파일 · 설계서 · 트랙 worktree에 쓰지 않는다 (← 우리 칸)
- 질문 명령은 형식을 먼저 검사하고, 틀리면 파일에 아무것도 쓰지 않는다(질문 쓰기 틀림 = 종료 2, 답 · 물림 틀림 = 종료 1) (← 8. 상황별 동작)
- 이름표 `F<n>`의 n은 질문 파일에 있던 가장 큰 번호 + 1이다. 번호를 다시 쓰지 않는다 (← 4. 고른 안과 버린 안)
- 스크립트는 worktree · 칸 · 파일을 지우지 않는다. 지울 후보는 보이고 깨우기만 한다 (← 우리 칸)
- 주 worktree(`git worktree list` 첫 줄)와 지휘 자리 폴더(`conductor.json`의 `seat`)는 늘 지울 후보에서 뺀다 (← 8. 상황별 동작)
- 끝나지 않았거나 깨진 `phases/*/index.json`이 있는 worktree는 지울 후보가 아니다. 깨우기 직전에 git 상태 · HEAD를 다시 보고, 바뀌었으면 넣지 않는다 (← 8. 상황별 동작, step 15)
- gh가 실패한 바퀴에는 지울 후보를 새로 늘리지 않는다 (← 4. 고른 안과 버린 안)
- 깨우는 줄 머리말 `[seat] timeout `(ADR-001)은 그대로다. 새 머리말은 `[seat] cleanup ` 하나다. 같은 미룸 규칙(지휘 쉼 · 입력 줄 빔일 때만 넣음)을 따른다 (← 4. 고른 안과 버린 안)
- 보는 칸은 그림 경로가 설계서가 있는 worktree 안일 때만 파일을 연다. 절대 경로 · URL · `..`로 밖에 나감 · 링크가 밖을 가리킴은 열지 않는다 (← 8. 상황별 동작)
- 바깥 명령에 넘기는 값은 인자 목록으로 넘긴다(셸 문자열로 잇지 않는다). osascript는 지금처럼 `on run argv` (← 검증 세션)
- 보는 칸이 끝날 때(정상 · 예외 · Ctrl-C) 터미널 모드 · 대체 화면 · 커서를 되돌린다 (← 검증 세션)
- 보는 칸은 바깥 글(설계서 · glow 출력 · 질문 파일)의 터미널 신호 중 색(SGR) · 링크(OSC 8)만 낸다. 그림 캐시는 다 쓴 뒤에만 캐시 이름으로 둔다 (← 뒤 PR 리뷰 1회차)
- 레포 파일에 홈 절대 경로를 쓰지 않는다. 깨우는 줄의 경로는 홈을 `~`로 바꾼다 (← 우리 칸)
- 테스트는 실제 상태 폴더 · `~/.claude` · OS 알림 · 사용자 기본 herdr 세션을 쓰지 않는다. 환경 변수로 바꾼 임시 경로와 이름 붙인 세션만 쓴다 (← 검증 세션)

## 코드 지도

| 파일 | 이번에 하는 일 | 출처 |
|---|---|---|
| `herdr/seat/seat.py` (고침) | `up`: 칸 비율(40 : 60, 25 : 75)과 보는 칸 자리. `board`: 질문 파일 · 단계 · gh · worktree · 검사 수 · 헛깨움을 읽어 새 상태판(머리 줄 · Finn 차례 · 트랙 줄 · 정리 줄)을 그리고 `board.json`을 쓰고, 칸 메타데이터를 보고하고, 질문 대기 예외 · 새 질문 알림 · cleanup 깨움을 한다. 새 하위 명령 `ask` · `answer` · `withdraw` · `label` · `bar` · `view` | 6. 목표와 비목표 |
| `herdr/config.toml` (고침) | `[ui] status_indicators = "symbols"` · `tab_bar_right`의 command 항목(`seat.py bar`, 5초) · `[ui.sidebar.agents] rows`(`$step` · `$waiting`) | 맥락 |
| `sync.sh` (고침) | `MY_SKILL_SKIP`에 `herdr`. 받기 단계 끝에 herdr 스킬 만들기(표시 줄로 감싼 함수 하나) | 4. 고른 안과 버린 안 |
| `README.md` (고침, 뒤 단계) | 받기 안내에 `brew install glow` · `brew install librsvg` 두 줄 | 6. 목표와 비목표 |
| `herdr/seat/test_*.py` (새 · 고침) | step마다 테스트 파일. 지금 상태판 그리기를 보는 테스트(`test_core_data.py` · `test_board_herdr.py`)는 새 상태판 꼴로 고친다(검증 세션이 테스트 커밋에서) | 검증 세션 |
| `herdr/seat/test_support.py` (고침) | 가짜 바깥 명령(gh · glow · rsvg-convert · ps) 만들기, 임시 git 레포 · worktree 만들기, pty로 보는 칸 띄우기 | 검증 세션 |
| `phases/seat-view/` (새) | step 파일 · `index.json` | 4. 고른 안과 버린 안 |

## 요청 하나 따라가기

트랙 `claude-dotfiles-seat-view`의 검증 세션이 정할 것 하나를 보고하고, 사용자가 답하는 경우다.

1. 검증 세션이 지휘에 설계서 경로와 「정할 것 1」을 보낸다 (← 3. 전체 구조)
2. 지휘가 `seat.py ask --track claude-dotfiles-seat-view --repo claude-dotfiles --title … --question … --option A … --option B … --recommend A --reason … --doc <설계서> --blocks`를 부른다 (← 4. 고른 안과 버린 안)
3. `ask`가 형식을 검사하고, 질문 파일의 가장 큰 번호 + 1로 `F3`을 매겨 질문 줄 하나를 덧붙이고 `F3`을 낸다 (← 4. 고른 안과 버린 안)
4. 상태판 다음 바퀴가 질문 파일을 읽어 열린 질문에 `F3`을 본다. 처음 본 이름표이고 트랙을 멈추는 질문이라 OS 알림 + 소리를 한 번 낸다 (← 8. 상황별 동작)
5. 같은 바퀴에 그 트랙 칸(`-verify` · `-impl`)은 시간 초과 판정에서 빠지고, 트랙 줄 단계 자리 · 사이드바 `waiting`에 「답 대기」가 간다. `board.json`의 Finn 차례에 `F3`이 들어간다 (← 8. 상황별 동작)
6. 탭 줄 명령이 5초 안에 `board.json`을 읽어 「Finn n」을 늘린다 (← 4. 고른 안과 버린 안)
7. 사용자가 보는 칸 「Finn 차례」 탭에서 `F3`을 골라 선택지 · 추천 · 이유를 보고, Enter로 「설계서」 탭에서 그 설계서를 본다. 글 덩어리는 glow로, 그림 줄은 Enter로 Kitty 그림을 띄운다 (← 3. 전체 구조)
8. 사용자가 지휘 채팅에 「F3 A」를 친다. 지휘가 `seat.py answer F3 A --reason … --by 사용자`를 부르고, 결정을 트랙에 보낸다 (← 3. 전체 구조)
9. 상태판 다음 바퀴에 `F3`이 닫히고, 그 트랙의 시간 초과는 답 줄 시각부터 다시 센다 (← 8. 상황별 동작)

## 테스트 전략

- 코어 단위: 표준 `unittest`, 시각 · 파일 내용 · 바깥 명령 결과는 인자로 고정한다. 질문 파일 읽기 · 이름표 · 열린 질문, 질문 대기 예외와 닫힌 시각, 단계 읽기 · phase 고르기, 지울 후보 판정 다섯 갈래, 헛깨움 판정, 상태판 40칸, 글 덩어리 나누기, ANSI 자르기, Kitty 신호 꼴, 그림 경로 판정 (← 테스트 계획)
- 명령 단위: `seat.py ask` · `answer` · `withdraw` · `label` · `bar`를 `SEAT_STATE_DIR` 임시 폴더로 subprocess로 부른다. herdr가 없어도 돈다 (← 검증 세션)
- 통합: 지금처럼 이름 붙인 헤드리스 herdr 세션과 가짜 claude로 `seat up` 칸 비율 · 상태판 바퀴(칸 메타데이터 · 새 질문 알림 · cleanup 깨움 · 질문 대기 예외)를 본다. 가짜 `gh` · `ps`는 임시 폴더 실행 파일로 PATH 맨 앞에 둔다. herdr · cc가 없으면 건너뛴다 (← 검증 세션)
- 머지된 worktree: 임시 폴더에 진짜 git 레포 · worktree 다섯을 만들고, 가짜 `gh`가 각 브랜치의 PR 상태 · `headRefOid`를 낸다. 테스트 끝에 모든 worktree 폴더가 남아 있는지 본다 (← 테스트 계획)
- 보는 칸: 표준 `pty`로 `seat.py view`를 띄워 키를 보내고 출력 바이트를 읽는다. 가짜 `glow`는 받은 인자 · stdin을 기록하고 정해진 ANSI 줄을 낸다. 가짜 `rsvg-convert`는 호출을 기록하고 작은 PNG를 쓴다 (← 테스트 계획)
- `sync.sh` 스킬 단계: 표시 줄 사이 함수만 떼어 bash로 돌린다(가짜 HOME · 가짜 `herdr`). `MY_SKILL_SKIP`에 `herdr`가 있는지 본다 (← 테스트 계획)
- 실제 화면(사람이 볼 것 넷)은 머지 전 이름 붙인 세션 화면 · 머지 뒤 사용자 화면으로 본다. glow · rsvg-convert 실측은 사람이 설치를 승인한 뒤 그 step에서 한다 (← 우리 칸)

## 배포와 롤백

- 앞 단계 PR 머지 → 이 맥에서 사용자가 `./sync.sh` → 받기 단계가 `config.toml` · `seat.py` diff를 보이고 [y/N] → 백업 뒤 복사, herdr 스킬 만들기 (← 4. 고른 안과 버린 안)
- 적용: 상태판 칸은 지금 상태판을 끄고 다시 띄워야 새 코드를 읽는다. 칸 비율은 다음 `seat up`부터다. 트랙 탭은 다음 `seat track`부터다(지금 열린 「트랙」 탭의 칸은 옮기지 않는다). herdr 설정은 사람이 `herdr server reload-config` 또는 서버 재시작 (← 검증 세션)
- 뒤 단계 PR 머지 → `brew install glow` · `brew install librsvg`(사람, 선택) → `./sync.sh` → 다음 `seat up`부터 보는 칸 (← 6. 목표와 비목표)
- 롤백: `~/.claude/backups/dotfiles-<시각>/`의 옛 `config.toml` · `seat.py`를 제자리로 복사하거나 되돌린 커밋을 머지하고 `./sync.sh`. 질문 파일 · `board.json` · 그림 캐시는 상태 폴더에 남고 옛 코드는 읽지 않는다. herdr 스킬은 `~/.claude/skills/herdr/`를 지우면 된다 (← 검증 세션)

## ADR 문턱을 못 넘은 기술 결정

- 보는 칸도 `seat.py` 한 파일의 하위 명령 `view`로 둔다. 따로 파일을 두면 `sync.sh` `CONFIG_FILES`(이 트랙 몫 밖)를 고쳐야 한다. 주체: 트랙(하네스 레포 ADR-026) (← 검증 세션)
- herdr 스킬 만들기는 `sync.sh` 안 함수 하나(표시 줄로 감쌈)다. 테스트가 그 함수만 떼어 돈다. 새 스크립트 파일은 lint 대상(`.claude/harness.json`, 이 트랙 몫 밖)에 안 들어가서 두지 않는다. 주체: 트랙 (← 검증 세션)
- 질문 쓰기 인자: `--track` · `--repo` · `--title` · `--question` · `--option <키> <글> [<고르면 생기는 일>]`(2개 이상) · `--recommend <키>` · `--reason` · `--doc <설계서>`(선택) · `--blocks`(트랙을 멈춤). 답 적기: `answer <이름표> <키> [--reason …] [--by 사용자|AI 추천 수용]`. 물리기: `withdraw <이름표> [--reason …]`. 이름표 풀기: `label <이름표>` → JSON. 주체: 트랙 (← 검증 세션)
- 머지 대기 PR = 지휘 설정 레포의 열린 PR 중 초안이 아닌 것. 주체: 트랙 (← 검증 세션)
- gh 호출: 레포마다 `gh pr list --state open`, 주 worktree가 아닌 worktree 브랜치마다 `gh pr list --head <브랜치> --state merged --limit 1`. 5분마다, 한 호출 10초 제한 (← 9. 열린 질문과 누가 정하나)
- 칸 메타데이터: `pane report-metadata <칸> --source seat --token step=… --token waiting=… --ttl-ms 60000`. 값이 바뀌었거나 30초가 지났을 때만 다시 보고한다. 상태판이 멈추면 1분 뒤 사이드바 값이 사라진다. 주체: 트랙 (← 검증 세션)
- 트랙 줄 이름: 장부 `track`에서 지휘 설정 레포 이름 접두사(`<레포>-`)를 떼고 역할(검증 · 구현)을 붙인다. 주체: 트랙 (← 검증 세션)
- 헛깨움 창: 넣은 시각부터 지휘 대화 기록에서 처음 나오는 응답 끝(`stop_reason`이 `end_turn`)까지. 그 안의 `tool_use`가 SendMessage이거나 Bash 명령이 `seat.py ask` · `seat.py track` · `herdr pane close`를 담으면 할 일 있던 깨움이다. 응답 끝이 아직 없으면 판정 못 함으로 센다. 주체: 트랙 (← 검증 세션)
- 깨우는 줄이 둘 다 있으면(timeout · cleanup) 한 번 쉼에 하나만 넣는다. timeout이 먼저다. 주체: 트랙 (← 검증 세션)
- 보는 칸 키: Tab 탭 바꿈 · ↑↓(j k) 고르기 · 줄 넘기기 · Enter 펼침 · 근거 · 그림 · n p 다음 · 앞 그림 줄로 · ← → 열린 트랙 설계서 바꿈 · Esc 그림 닫기와 돌아가기 · q 끝. 「새」 표시 = 보는 칸이 켜진 뒤 들어왔고 아직 펼치지 않은 질문. 주체: 트랙 (← 검증 세션)
- 설계서 탭이 여는 문서: 질문에서 Enter면 그 질문의 `doc`, 아니면 열린 트랙 worktree의 `docs/*/DESIGN-DOC.md` 중 가장 늦게 고친 것. 주체: 트랙 (← 검증 세션)
- Kitty 그림 크기: PNG 머리(IHDR)의 가로세로와 칸 픽셀 크기(`TIOCGWINSZ`, 없으면 글자 칸 1 : 2로 가정)로 비율을 지켜 칸 안에 맞는 `c=` · `r=`를 계산한다. 4096바이트씩 나눠 보낸다(`m=1` … `m=0`). rsvg-convert는 가로 1600픽셀, 10초 제한. 주체: 트랙 (← 검증 세션)
- 트랙 탭 이름은 트랙 이름 그대로다(접두사를 떼지 않는다). 탭 순서는 지휘 · 뒤 · 연 순서다. herdr에 탭 옮기기 명령이 없다(2026-12-05 `herdr tab --help`). 탭의 마지막 칸을 닫으면 탭도 사라진다(시험 세션 실측). 주체: 트랙 (← 검증 세션)
- 트랙 탭이 없는데 구현을 열면 칸 · 탭을 만들지 않고 2로 멈춘다. 대안: 새 탭을 만들고 왼쪽을 빈 셸로 둔다. 고른 이유: sdd 나눔 모드에서 구현은 늘 검증이 연다. 그리고 「왼쪽 검증」 자리를 빈 셸로 남기지 않는다. 감수한 대가: 검증 없이 구현만 열려면 검증을 먼저 띄워야 한다. 주체: 트랙(하네스 레포 ADR-026) (← 검증 세션)
- 탭이 이미 있는데 검증을 다시 열면 지금 나누기 규칙(홀수면 오른쪽 · 짝수면 아래)을 따르고 자리를 맞추지 않는다. 대안: `pane swap`으로 왼쪽에 옮기기. 고른 이유: 검증을 다시 여는 일은 드물다(범위 규칙 1). 감수한 대가: 다시 연 검증은 오른쪽에 설 수 있다. 주체: 트랙(하네스 레포 ADR-026) (← 검증 세션)
- 코어 트랙 · phase 하나 PR 둘은 설계서 「트랙이 정한 것」 그대로 (← 4. 고른 안과 버린 안)
