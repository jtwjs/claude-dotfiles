# herdr 지휘 자리 ARCHITECTURE

> 설계서 `DESIGN-DOC.md` 최종본(388b96b)과 PRD를 따른다. 줄 끝 `(← 칸 이름)`은 설계서 출처, `(← 검증 세션)`은 설계서에 없고 이 문서에서 처음 정한 구현 사항이다.

## 개요

- 이 레포에 새 최상위 폴더 둘(`herdr/` · `ghostty/`)을 더한다. `sync.sh`가 받기만 해서 `~/.config/` 아래에 깐다 (← 4. 고른 안과 버린 안)
- `herdr/seat/seat.py` 파이썬 파일 하나가 하위 명령 셋(`up` · `track` · `board`)을 맡는다 (← 4. 고른 안과 버린 안)
- `seat.py`는 판정 · 계산 · 그리기를 하는 순수한 코어와, herdr · 파일 · osascript를 부르는 셸로 나눈다 (← 검증 세션)

## 계층 배치

```mermaid
flowchart TB
  subgraph REPO[레포]
    HC[herdr/config.toml ★]
    GC[ghostty/config.ghostty ★]
    subgraph SEAT[herdr/seat/seat.py ★]
      CLI[하위 명령<br/>up · track · board]
      SHELL[셸<br/>herdr CLI · 파일 · osascript]
      CORE[코어<br/>상태 구간 · 시간 초과 · 토큰 · 신뢰 값 · 그리기]
    end
    SYNC[sync.sh ★ 받기 단계]
  end
  CLI --> SHELL --> CORE
  SYNC -->|복사| HOME[~/.config/herdr · ~/.config/ghostty]
```

★ 이번에 생기거나 바뀌는 칸이다.

| 층 | 책임 | 출처 |
|---|---|---|
| 설정 | herdr: 첫 실행 알림 설정 창 끔 · 자체 알림 끔 · 소리 끔. Ghostty: 글꼴 두 줄 | 6. 목표와 비목표 |
| 하위 명령 | 인자를 읽고, herdr 칸 안인지 · `--session`이 있는지 확인하고, 셸 함수를 차례로 부른다 | 검증 세션 |
| 셸 | `herdr` CLI 호출과 JSON 읽기, 장부 · 깨운 기록 덧붙이기, `~/.claude.json` 신뢰 값 쓰기, osascript 알림 · afplay 소리 | 검증 세션 |
| 코어 | 입출력 없는 함수. 상태 구간 추적, 알림 · 시간 초과 · 미룸 판정, 깨우는 줄 만들기, 대화 기록 줄에서 누적 출력 세기, 신뢰 값 바꾼 JSON 만들기, 상태판 글 그리기 | 검증 세션 |
| 설치 | `sync.sh` 받기 단계에서 세 파일을 비교 · 백업 · 복사한다 | 4. 고른 안과 버린 안 |

## 데이터 흐름

```mermaid
flowchart LR
  TR[seat track] -->|신뢰 값 한 칸| CJ[(~/.claude.json)]
  TR -->|pane split · agent start --session-id| HD[herdr 서버]
  TR -->|시작 줄| TJ[(tracks.jsonl)]
  UP[seat up] -->|workspace · tab · split · agent start| HD
  UP -->|지휘 시작 줄| TJ
  BD[seat board 루프 2초] -->|agent list| HD
  BD -->|읽기 · 합계 줄| TJ
  BD -->|usage · timestamp · message.id| JS[(대화 기록 jsonl)]
  BD -->|blocked · 시간 초과| OS[osascript · afplay]
  BD -->|agent prompt 한 줄| HD
  BD -->|넣음 · 미룸 · 거부 · 기록만| WJ[(wake.jsonl)]
```

- 상태의 정본은 herdr다. 상태판은 2초마다 `herdr agent list`를 읽고, 읽은 시각을 자기 시계로 붙인다(herdr 응답에 시각이 없다) (← 맥락)
- 장부와 깨운 기록은 `~/.local/state/herdr-seat/` 아래 JSON Lines 파일이고 덧붙이기만 한다 (← 4. 고른 안과 버린 안)
- 대화 기록에서는 응답 줄의 `usage.output_tokens` · `timestamp` · `message.id`만 읽는다. 대화 내용은 읽지 않는다 (← 4. 고른 안과 버린 안)

## 경계 · 의존 방향

- 하위 명령 → 셸 → 코어 한 방향이다. 코어는 셸을 모른다 (← 검증 세션)
- 코어 함수는 시각 · `agent list` 결과 · 파일 내용을 인자로 받고 값을 돌려준다. 시계 · 파일 · 프로세스를 직접 부르지 않는다 (← 검증 세션)
- `sync.sh`는 `seat.py`를 실행하지 않고 파일만 복사한다 (← 검증 세션)
- 하네스 지휘 스킬은 이 레포 코드를 부르지 않는다. 둘 사이 계약은 깨우는 줄 머리말 `[seat] timeout` 하나다 (← 4. 고른 안과 버린 안)

## 상태 관리 규약

| 상태 | 어디에 | 언제 바뀌나 | 출처 |
|---|---|---|---|
| 칸 · 에이전트 이름 · 상태 | herdr 서버(정본) | herdr가 화면 판정이나 보고로 | 맥락 |
| 칸별 상태 구간(상태 · 시작 시각 · 알림 냄 · 시간 초과 냄) | 상태판 메모리 | 읽을 때마다. 상태판을 다시 켜면 0부터 | 5. 트레이드오프 |
| 미룬 깨우기 목록 | 상태판 메모리 | 시간 초과 때 더하고, 넣거나 그 트랙 상태가 바뀌면 뺀다 | 8. 상황별 동작 |
| 대화 기록 읽은 자리 · 응답 id 집합 · 합계 | 상태판 메모리(파일 크기 · 수정 시각이 바뀔 때만 이어 읽기) | 읽을 때마다 | 검증 세션 |
| 장부 | `tracks.jsonl` | 띄울 때 시작 줄, 닫힐 때 합계 줄 | 4. 고른 안과 버린 안 |
| 깨운 기록 | `wake.jsonl` | 시간 초과 판정마다 결과가 바뀔 때 한 줄 | 4. 고른 안과 버린 안 |
| 신뢰 값 백업 | `~/.local/state/herdr-seat/backup/claude.json.<시각>`, 권한 600 | 신뢰 값을 실제로 쓰기 직전. 최근 5개만 남기고 6번째부터 가장 오래된 것을 지운다 | 9. 열린 질문과 누가 정하나 |

## 불변 규칙

- herdr 칸 밖(`HERDR_ENV`가 1이 아님)에서 `--session` 없이 부르면 herdr에 아무것도 보내지 않고 종료 코드 2로 끝난다. 밖에서 기본 세션을 건드리지 않게 하려는 것이다 (← 8. 상황별 동작)
- `sync.sh`는 `~/.config/herdr/config.toml` · `~/.config/herdr/seat/seat.py` · `~/.config/ghostty/config.ghostty` 세 파일만 쓴다. `~/.config/herdr`를 통째로 지우거나 덮지 않는다(소켓 · 로그 · 세션 파일이 있다) (← 6. 목표와 비목표)
- `~/.claude.json`에는 띄울 폴더 실제 경로의 신뢰 값 한 칸만 쓴다. 쓰기 전 백업 → 같은 폴더 임시 파일에 쓰고 이름 바꾸기 → 다시 읽어 그 한 칸 말고는 같은지 확인. 이미 `true`면 쓰지 않는다. 깨진 JSON이면 쓰지 않는다. 다른 전역 파일은 쓰지 않는다 (← 4. 고른 안과 버린 안)
- 장부 · 깨운 기록은 덧붙이기만 한다. 줄을 고치거나 지우지 않는다 (← 4. 고른 안과 버린 안)
- 깨우는 줄은 `[seat] timeout `으로 시작하고, 그 뒤는 `<이름>=<상태>/<분>m`을 빈칸으로 잇는다 (← 4. 고른 안과 버린 안)
- osascript에는 제목 · 본문을 스크립트 글에 끼워 넣지 않고 인자(`on run argv`)로 넘긴다 (← 검증 세션)
- 레포 파일에 홈 절대 경로를 쓰지 않는다. 경로는 `~` · `$HOME` · 실행 시각 계산으로 쓴다 (← 우리 칸)
- 테스트는 실제 `~/.claude.json` · `~/.local/state/herdr-seat` · `~/.claude/projects` · OS 알림을 쓰지 않는다. 환경 변수로 바꾼 임시 경로만 쓴다 (← 검증 세션)

## 코드 지도

| 파일 | 이번에 하는 일 | 출처 |
|---|---|---|
| `herdr/config.toml` (새) | `onboarding = false` · `[ui.toast] delivery = "off"` · `[ui.sound] enabled = false` | 6. 목표와 비목표 |
| `ghostty/config.ghostty` (새) | 지금 `~/.config/ghostty/config.ghostty` 내용(글꼴 두 줄 + 주석) + 레포가 정본이라는 머리 주석 | 6. 목표와 비목표 |
| `herdr/seat/seat.py` (새) | 하위 명령 `up` · `track` · `board`, 셸, 코어. 실행 권한 | 4. 고른 안과 버린 안 |
| `herdr/seat/test_config.py` (새) | 설정 파일 내용 테스트 | 검증 세션 |
| `herdr/seat/test_core_status.py` · `test_core_data.py` (새) | 코어 단위 테스트(표준 `unittest`) | 검증 세션 |
| `herdr/seat/test_up_track_herdr.py` · `test_board_herdr.py` (새) | 이름 붙인 헤드리스 herdr 세션에서 도는 통합 테스트 | 검증 세션 |
| `herdr/seat/test_support.py` (새) | 통합 테스트 준비(세션 띄우기 · 가짜 claude 빌드). 이름이 `test_`로 시작해 테스트 무변경 판정이 지킨다 | 검증 세션 |
| `sync.sh` | 받기 단계에 세 파일 비교(다르면 diff 앞부분 + 확인 목록) · 백업 · 복사 · `seat.py` 실행 권한 | 4. 고른 안과 버린 안 |
| `.gitignore` | `!/herdr/` · `!/ghostty/` · `!/docs/` · `!/phases/` | 우리 칸 |
| `README.md` | 「무엇이 들었나」 표에 세 줄, 「어떻게 도나」에 「herdr · Ghostty는 레포에서 고친다」 한 줄 | 6. 목표와 비목표 |
| `.claude/harness.json` | lint에 `herdr/seat/*.py` 파싱, test에 `python3 -m unittest discover -s herdr/seat -p "test_*.py"` | 4. 고른 안과 버린 안 |
| `CLAUDE.md` | 「검증」 절에 test 한 줄(harness.json과 맞춤) | 9. 열린 질문과 누가 정하나 |

`seat.py` 명령 꼴

```
seat.py up    [--session NAME] [--cwd DIR] [--conductor NAME] [--timeout-min N] [--interval S] [-- <지휘 claude 인자>]
seat.py track TRACK --role verify|impl [--session NAME] [--cwd DIR] [--prompt TEXT] [-- <트랙 claude 인자>]
seat.py board [--session NAME] [--conductor NAME] [--timeout-min N] [--interval S]
```

- 기본값: `--conductor conductor` · `--timeout-min 15` · `--interval 2` · `--cwd` 부른 곳. `up`은 `--conductor` · `--timeout-min` · `--interval`을 상태판에 그대로 넘긴다 (← 검증 세션)
- 워크스페이스 이름은 `seat`, 탭 이름은 `지휘` · `트랙` · `뒤`다. `up`은 `seat` 워크스페이스가 이미 있으면 종료 코드 2 (← 검증 세션)
- `track`의 에이전트 이름은 `<TRACK>-<role>`이고 `[a-z][a-z0-9_-]{0,31}`에 맞아야 한다. 같은 이름이 살아 있으면 종료 코드 2 (← 8. 상황별 동작)
- `track`은 늘 그 탭의 마지막 칸을 나눠 새 칸을 만든다(칸 수가 홀수면 오른쪽, 짝수면 아래). 탭을 만들 때 생긴 빈 셸 칸은 그대로 둔다 — 그 칸을 다시 쓰려면 폴더를 옮겨야 해서다 (← 검증 세션)
- `track`과 `up`은 `--session-id <새 uuid>`를 claude 인자 앞에 붙이고, 장부에 시작 줄을 쓴다. `--prompt`가 있으면 칸이 준비된 뒤 `agent prompt`로 넣는다 (← 4. 고른 안과 버린 안)
- `up`은 지휘 폴더의 신뢰 값을 미리 쓰지 않는다. 승인된 예외는 `track` 하나다 (← 검증 세션)

종료 코드

| 코드 | 뜻 | 출처 |
|---|---|---|
| 0 | 성공 | 검증 세션 |
| 1 | herdr 명령 실패 등 예상 밖 오류. `track`이 만든 칸은 닫는다(남이 만든 칸은 안 닫는다) | 검증 세션 |
| 2 | 거부: 형식 · 중복 이름 · 탭 없음 · `seat` 이미 있음 · herdr 칸 밖 `--session` 없음. 아무것도 바꾸지 않는다 | 8. 상황별 동작 |
| 3 | 칸은 떴지만 시작 중 막힘(`agent_not_ready`). 칸을 남기고 어느 칸을 볼지 출력 | 8. 상황별 동작 |
| 4 | 신뢰 값 쓰기 실패. 칸은 띄운다(막히면 blocked 경로). 3보다 먼저 이 코드를 낸다 | 4. 고른 안과 버린 안 |

파일 줄 꼴(JSON Lines, 시각은 로컬 시간대가 붙은 ISO 8601)

```
tracks.jsonl
{"kind":"start","name":"herdr-verify","track":"herdr","role":"verify","session_id":"<uuid>","cwd":"<절대 경로>","pane_id":"w1:p3","started_at":"2026-12-04T21:00:00+09:00"}
{"kind":"start","name":"conductor","track":null,"role":"conductor","session_id":"<uuid>","cwd":"<절대 경로>","pane_id":"w1:p1","started_at":"…"}
{"kind":"close","name":"herdr-verify","session_id":"<uuid>","output_tokens":48213,"elapsed_s":4320,"closed_at":"…"}

wake.jsonl
{"at":"…","kind":"delivered|deferred|failed|logged|skipped","entries":[{"name":"herdr-verify","state":"blocked","minutes":16}],"reason":"…"}
```

- `kind` 뜻: delivered 넣음 · deferred 미룸(지휘 working · blocked, 또는 reason `conductor typing` 입력창에 초안 · `conductor input unknown` 입력 줄을 못 읽음) · failed 거부(`agent prompt` 오류 코드를 reason에) · logged 기록만(working 시간 초과) · skipped 지휘 칸 없음 (← 8. 상황별 동작)
- 같은 항목의 결과가 그대로면 다시 쓰지 않는다(2초마다 같은 미룸을 쓰지 않게) (← 검증 세션)
- 닫힘: 장부에 시작 줄이 있고 합계 줄이 없는 트랙(role verify · impl)의 이름이 `agent list`에 없으면 합계 줄을 쓴다. `elapsed_s`는 시작 시각부터 대화 기록 마지막 응답 시각까지(응답이 없으면 지금까지) (← 8. 상황별 동작)

테스트용 환경 변수(테스트만 쓴다)

| 변수 | 바꾸는 것 | 기본 | 출처 |
|---|---|---|---|
| `SEAT_STATE_DIR` | 장부 · 깨운 기록 · 백업 폴더 | `~/.local/state/herdr-seat` | 검증 세션 |
| `SEAT_CLAUDE_JSON` | 신뢰 값 파일 | `~/.claude.json` | 검증 세션 |
| `SEAT_CLAUDE_PROJECTS` | 대화 기록 폴더 | `~/.claude/projects` | 검증 세션 |
| `SEAT_NOTIFY_LOG` | 있으면 OS 알림 대신 이 파일에 한 줄씩 쓴다 | 없음(osascript + afplay) | 검증 세션 |

## 요청 하나 따라가기

트랙 `herdr`의 검증 칸이 질문 창을 띄웠다가 15분을 넘는 경우다.

1. 지휘가 `seat.py track herdr --role verify --cwd <worktree> --prompt "<지시문 파일을 읽고 따르라>" -- --model … --effort …`를 부른다 (← 3. 전체 구조)
2. `track`이 이름을 확인하고, `<worktree>` 실제 경로의 신뢰 값을 백업 뒤 쓰고 다시 읽어 확인한다 (← 4. 고른 안과 버린 안)
3. `track`이 「트랙」 탭에 칸을 만들고 `agent start herdr-verify --kind claude --pane <id> -- --session-id <uuid> --model …`를 부른다. 준비되면 프롬프트를 넣고 장부에 시작 줄을 쓴다 (← 3. 전체 구조)
4. 상태판이 2초 뒤 `agent list`에서 `herdr-verify`를 보고 줄을 그린다. 토큰은 `<대화 기록 폴더>/<cwd를 바꾼 이름>/<uuid>.jsonl`에서 센다 (← 4. 고른 안과 버린 안)
5. 트랙이 질문 창을 띄운다 → herdr가 blocked로 본다 → 상태판이 새 blocked 구간을 보고 OS 알림 + 소리를 1번 낸다 (← 8. 상황별 동작)
6. blocked 구간이 15분을 넘는다 → 시간 초과. OS 알림 + 소리를 낸다. 지휘 칸이 idle이면 먼저 `agent read conductor --source visible --format ansi`로 입력 줄을 읽고, 비었을 때만 `agent prompt conductor "[seat] timeout herdr-verify=blocked/15m"`를 넣는다. 깨운 기록에 delivered 한 줄. 초안이 있으면 넣지 않고 deferred(`conductor typing`) (← 8. 상황별 동작 · ADR-001 결정 6)
   - 알림 · 깨우기 대상은 장부에 열린 트랙뿐이다. 장부에 없는 칸은 줄에만 보인다 (← 8. 상황별 동작)
7. 지휘 칸이 working이었다면 deferred 한 줄을 쓰고 기다린다 → 지휘가 idle이 되면 그때 넣고 delivered 한 줄 (← 8. 상황별 동작)
8. 트랙이 끝나 지휘가 칸을 닫는다 → 상태판이 이름이 사라진 것을 보고 장부에 합계 줄을 쓴다 (← 8. 상황별 동작)

## 테스트 전략

- 단위(`test_seat.py`): 코어 함수를 표준 `unittest`로. 시각은 인자로 고정한다. 상태 구간 · 알림 1번 · 시간 초과 상태별 규칙 · 미룸과 모아 넣기 · 깨우는 줄 꼴 · 응답 id 중복 빼기 · 로컬 자정 · 신뢰 값 한 칸만 바꾸기와 깨진 JSON · 닫힘 합계 줄 1번 · 화면 80칸 (← 테스트 계획)
- 통합(`test_seat_herdr.py`): 이름 붙인 헤드리스 세션(`herdr --session <임시 이름> server`)을 테스트마다 띄우고 끝나면 멈추고 지운다. 세션 설정은 레포 `herdr/config.toml`에 `[terminal] default_shell = "/bin/sh"` · `shell_mode = "non_login"`을 더한 임시 파일(`HERDR_CONFIG_PATH`)이다 — 로그인 셸이 PATH를 바꿔 진짜 claude가 뜨는 일을 막는다 (← 검증 세션)
- 가짜 claude: 테스트가 임시 폴더에 C 파일을 `cc`로 빌드해 이름 `claude` 바이너리를 만들고 PATH 맨 앞에 둔다. 켜지면 자기 칸을 idle로 보고하고, 받은 줄을 파일에 적는다. herdr가 앞쪽 프로세스 이름으로 에이전트를 알아보기 때문에 이름이 `claude`여야 한다 (← 맥락)
- 상태 바꾸기: 테스트가 `herdr pane report-agent <칸> --source test --agent claude --state <상태>`로 가짜 칸 상태를 바꾼다 (← 검증 세션)
- 통합 테스트는 `herdr` 또는 `cc`가 없으면 건너뛴다(이유를 출력한다) (← 검증 세션)
- `sync.sh`는 `bash -n`과 머지 뒤 이 맥 실제 실행(AC-3)으로 확인한다. 받기 단계가 `/dev/tty` 확인을 묻고 실제 홈을 다뤄 자동 테스트로 돌리지 않는다 (← 검증 세션)
- 끝까지 시연은 진짜 Claude(haiku) 칸 하나와 가짜 지휘 칸으로 이름 붙인 세션에서 한다(PRD AC-7 · AC-8 · AC-9의 실제 화면 증거) (← 6. 목표와 비목표)

## 배포와 롤백

- 배포: PR 머지 → 이 맥에서 `./sync.sh` → export(변경 없음) → pull → 받기 단계가 세 파일 diff를 보이고 [y/N]을 묻는다 → 사람이 y → `~/.claude/backups/dotfiles-<시각>/`에 옛 파일 백업 → 복사 (← 4. 고른 안과 버린 안)
- 적용: Ghostty는 cmd+shift+,로 다시 읽는다. herdr는 다음에 서버를 켤 때 읽는다. 바로 읽히려면 사람이 `herdr server reload-config`를 한다(기본 세션에 보내는 명령이라 트랙은 하지 않는다) (← 우리 칸)
- 롤백: 백업 폴더의 세 파일을 제자리로 복사한다. 또는 레포에서 되돌린 커밋을 머지하고 `./sync.sh`를 다시 돌린다 (← 검증 세션)
- 장부 · 깨운 기록 · 신뢰 값 백업은 상태 폴더에 남는다. 지우려면 `~/.local/state/herdr-seat/`를 사람이 지운다 (← 검증 세션)

## ADR 문턱을 못 넘은 기술 결정

- 상태판은 2초마다 `agent list`를 읽는다(구독 안 씀). 되돌리기 싸다. 주체: 트랙(하네스 레포 ADR-026) (← 4. 고른 안과 버린 안)
- 파이썬 파일 하나에 하위 명령 셋. 주체: 트랙(하네스 레포 ADR-026) (← 4. 고른 안과 버린 안)
- herdr 소리 끔. 주체: 사용자 결정에서 따라옴 (← 4. 고른 안과 버린 안)
- verify에 새 파이썬 파싱 · `unittest`. 주체: 지휘(2026-12-04) (← 4. 고른 안과 버린 안)
- 종료 코드 0~4 · 테스트용 환경 변수 · 칸 나누기 규칙 · `up`은 신뢰 값을 안 씀. 주체: 트랙(하네스 레포 ADR-026) (← 검증 세션)
- 지휘가 「쉼」이면 넣는다: herdr 상태 idle 또는 done. done은 턴이 끝났는데 사람이 아직 안 본 상태라, idle만 보면 사람이 지휘 탭을 안 볼 때 영영 넣지 못한다. working · blocked · unknown이면 미룬다. 주체: 트랙(하네스 레포 ADR-026) (← 검증 세션)
- 파이썬 3.9에서도 돈다(새 맥의 Xcode 명령줄 도구 파이썬). 주체: 트랙 (← 검증 세션)
