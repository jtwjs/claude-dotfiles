# seat-panel ARCHITECTURE

> 설계서 `DESIGN-DOC.md` 최종본에서 뽑았다. 줄 끝 `(← 칸 이름)`은 설계서 출처다. 바탕 구조는 ADR-002(지휘 탭 보는 자리) 때 그대로이고, 이 문서는 바뀌는 칸만 쓴다.

## 개요

- `herdr/seat/seat.py` 한 파일 안에서 코어(입출력 없음)와 셸(파일 · 프로세스 · herdr)을 나눈다. 상태판이 바깥을 읽어 모으고 `board.json`에 쓰며, 오른쪽 칸과 탭 줄은 `board.json`만 읽는다 (← 10. 상세 설계)
- 이번에 바뀌는 칸: Inbox 읽기(새) · 트랙과 스레드 잇기(새) · 단계 읽기(고침) · 상태판 그리기(고침) · 오른쪽 칸(다시 씀) · gh 조회(고침) · 지휘 탭 배치(고침). 빠지는 칸: 설계서 · 그림 · glow · 질문 파일 (← 10. 상세 설계)

## 계층 배치

```mermaid
flowchart TB
  subgraph CORE[코어 - 입출력 없음]
    IP[inbox_project ★새]
    LT[link_threads ★새]
    PB[phase_blocked ★새 · phase_text]
    RL[recent_lines ★새 · count_newer ★새]
    RB[render_board ✎고침]
    RP[render_panel ★새]
    TK[Board.tick 그대로]
  end
  subgraph SHELL[셸]
    IL[inbox_load ★새]
    BL[BoardLoop ✎고침]
    GS[gh_scan ✎고침]
    VW[cmd_view ✎다시 씀]
    UP[cmd_up ✎고침]
  end
  BL --> IL --> IP
  BL --> LT
  BL --> PB
  BL --> TK
  BL --> RB
  BL --> GS --> RL
  VW --> RP
```

- 코어: 시계 · 파일 · 프로세스를 부르지 않는다. 시각과 읽은 글은 인자로만 받는다(이 파일 머리 규칙). 테스트는 코어를 바로 부른다 (← 10. 상세 설계)
- 셸: 파일 · git · gh · herdr · plannotator를 부른다. 실패는 경고 한 줄과 「?」로 떨어지고 바퀴는 돈다 (← 8. 상황별 동작)

## 데이터 흐름

```mermaid
flowchart LR
  IB[(Inbox 자료)] -->|읽기만 · 수정 시각 캐시| IL[inbox_load]
  WT[트랙 worktree git] --> BL[BoardLoop._once]
  IL --> BL
  LG[(장부 · 깨움 기록)] --> BL
  GH[gh_scan 뒤 5분] --> BL
  BL -->|답 대기 · restarts| TK[Board.tick]
  BL -->|board.json ✎꼴 바뀜| BJ[(board.json)]
  BL --> RB[왼쪽 상태판]
  BJ --> VW[오른쪽 칸] -->|숫자 키| PL[plannotator inbox --open]
  BJ --> BAR[탭 줄 bar]
```

## 경계 · 의존 방향

- 오른쪽 칸 · 탭 줄은 `board.json`만 읽는다. Inbox · gh · git을 직접 부르지 않는다. 예외 하나: 숫자 키는 오른쪽 칸이 `plannotator inbox --open`을 부른다(사람이 누른 키) (← 4. 고른 안과 버린 안)
- 코어 함수는 셸 함수를 부르지 않는다 (← 10. 상세 설계)
- Inbox 자료 · `inbox.json`에 쓰지 않는다. `inbox.json`은 `url`만 읽는다 (← 11. 공통 관심사)

## 상태 관리 규약

- `board.json`은 상태판이 바퀴마다 임시 파일 → 이름 바꾸기로 쓴다(ADR-002 그대로). 꼴은 설계서 「10. 상세 설계」 (← 10. 상세 설계)
- Inbox 읽은 결과는 상태판 메모리에 (폴더, 파일 수정 시각 · 크기)로 캐시한다 (← 우리 칸)
- 트랙 레포 경로는 worktree 경로로 메모리에 캐시하고, 브랜치는 바퀴마다 읽는다 (← 10. 상세 설계)
- gh 결과(머지 목록 · 하네스 · dotfiles · 볼트)는 지금처럼 뒤 스레드가 메모리에 둔다 (← 10. 상세 설계)

## 불변 규칙

- Inbox 자료는 읽기만 한다. 질문 파일은 지우지 않고 읽지만 않는다 (← 4. 고른 안과 버린 안)
- 바깥 글은 화면에 내기 전에 제어 글자(C0 · C1)를 거른다(`safe_term`) (← 8. 상황별 동작)
- OSC 8 링크는 글을 자른 뒤 감싼다. 닫는 신호가 잘리면 칸 나머지가 링크가 된다 (← 10. 상세 설계)
- 숫자 키는 셸을 거치지 않고, 스레드 id가 `msg_[0-9A-Za-z]{6,64}`일 때만 부른다 (← 11. 공통 관심사)
- `[seat] timeout` · `[seat] cleanup` 깨움 줄 꼴은 그대로다 (← 우리 칸)
- 정리 판정(`phase_index_paths` · `_phases_done`)은 바뀐 phase가 없으면 모든 phase를 보는 지금 규칙 그대로다 (← 8. 상황별 동작)

## 코드 지도

| 무엇 | 이번에 하는 일 | 출처 |
|---|---|---|
| `split_doc` ~ `_view_image`, `Viewer` 설계서 · 그림 · glow, `GLOW_*` · `RSVG_*` · `MMDC_*` · `KITTY_*` | 지운다 | 10. 상세 설계 |
| `questions_state` ~ `cmd_label`, `BoardLoop._questions`, 파서 네 명령 | 지운다 | 10. 상세 설계 |
| `inbox_project` · `link_threads` · `phase_blocked` · `recent_lines` · `count_newer` · `render_panel` | 새로 쓴다(코어) | 10. 상세 설계 |
| `render_board` | Finn 차례를 빼고 ⏸ 줄을 더한다 | 10. 상세 설계 |
| `inbox_load` | 새로 쓴다(셸, `SEAT_INBOX_DIR`) | 10. 상세 설계 |
| `BoardLoop._phase` · `_once` | 단계는 그 브랜치 phase만, 답 대기 · 알림 · board.json 꼴 | 10. 상세 설계 |
| `gh_scan` | 열린 PR 목록을 빼고 머지 목록 · 하네스 · dotfiles · 볼트를 더한다 | 10. 상세 설계 |
| `cmd_view` | `render_panel`로 그리고 숫자 키 · q만 받는다 | 10. 상세 설계 |
| `cmd_up` · 비율 상수 | 오른쪽 0.5 · 왼쪽 아래 상태판 0.25 | 10. 상세 설계 |
| `bar_text` | `finn` 길이 그대로(꼴만 새 항목) | 4. 고른 안과 버린 안 |
| `README.md` | 설치 줄 넷을 뺀다 | 4. 고른 안과 버린 안 |

## 요청 하나 따라가기

- lrn 트랙 스레드에 질문이 하나 열린다 → 다음 바퀴 `inbox_load`가 바뀐 `questions.jsonl`만 다시 읽는다 → `inbox_project`가 그 질문을 열림으로 본다 → `link_threads`가 스레드 이름 앞머리 `lrn · `로 lrn 트랙에 잇는다 → `Board.tick`에 lrn 칸이 답 대기로 들어가 시간 초과 깨움에서 빠진다 → `board.json` `finn`에 질문 항목이 들어간다 → 오른쪽 칸이 claude-harness 아래 「[1] lrn … ❓ …」를 그린다 → 사용자가 1을 누르면 `plannotator inbox --open <스레드 id>` (← 3. 전체 구조)

## 테스트 전략

- 코어는 단위 테스트로 바로 부른다(가짜 Inbox 줄 · 지어낸 글). Inbox 가짜 자료는 plannotator 0.29.18 실제 꼴(`seq` · `at` · `kind` · `id` · `record`)만 쓴다 (← 우리 칸)
- 셸은 가짜 Inbox 폴더(`SEAT_INBOX_DIR`) · 가짜 gh(실제 2.21 옵션만) · 가짜 plannotator 실행 파일 · 시험 git 레포로 돈다 (← 우리 칸)
- herdr 배치는 이름 붙인 헤드리스 herdr 세션 테스트(`*_herdr.py`)로 본다 (← 테스트 계획)
- 오른쪽 칸 앱은 pty로 띄워 화면 글을 본다(`ViewPty`) (← 테스트 계획)

## 배포와 롤백

- 머지 → `./sync.sh` → 상태판 · 오른쪽 칸 다시 띄우기 → 지금 지휘 탭 배치 옮기기(herdr 명령, 실제 환경 step에서 확인해 PR에 싣는다) → (원하면) 사용자가 brew 지우기 (← 12. 배포와 롤백)
- 되돌리기: 되돌리는 커밋 머지 → sync → 두 칸 다시 띄우기. 질문 파일은 남아 있다 (← 12. 배포와 롤백)

## ADR 문턱을 못 넘은 기술 결정

- 🔀는 스레드에 건 열린 PR로 본다(gh 열린 PR 목록 조회를 뺀다) — 트랙(하네스 레포 ADR-026) (← 9. 열린 질문과 누가 정하나)
- 최근 일은 깨움 · 시작 · 닫힘 · 머지 마지막 6줄 — 트랙(하네스 레포 ADR-026) (← 9. 열린 질문과 누가 정하나)
- 하네스 릴리스 · dotfiles sync는 gh api, 볼트는 `@{u}..HEAD`, 레포는 폴더 이름 상수로 고른다 — 트랙(하네스 레포 ADR-026) (← 9. 열린 질문과 누가 정하나)
- blocked step 트랙도 시간 초과 깨움에서 뺀다 — 트랙(하네스 레포 ADR-026) (← 9. 열린 질문과 누가 정하나)
- 「결정 대기」 알림은 Inbox 새 열린 질문 중 Stopped — 트랙(하네스 레포 ADR-026) (← 9. 열린 질문과 누가 정하나)
