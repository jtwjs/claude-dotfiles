# 보는 칸을 「내 일과 지난 일」 칸으로(seat-panel) 설계 문서

> 상태: 최종본 (2026-12-06). 정할 것 0. 9번 1 · 2는 사용자가 Inbox에서 정했다(AI 추천 수용, 지휘 전달). 사용자 결정이 다 반영되어 지휘가 최종본 확인을 따로 받지 않고 승인했다(지휘, 2026-12-06).
>
> 이력: 1판(9d520d1) 초안 · 최종본: 9번 답을 「4. 고른 안과 버린 안」 · 9번 표 주체 칸에 옮기고, 질문 파일 지우기 수용 조건 둘(AC-35 · AC-36)을 더하고, 아주 자세히 3칸을 채웠다. 최종본 뒤: 지휘 실측(blocked step 트랙 헛깨움)으로 `blocked-hold`와 AC-37을 더했다(트랙 결정).

## 가설

- 가설: 지휘 탭 오른쪽 칸에 관리하는 레포마다 트랙별로 사람 몫(❓ 질문 · 📄 설계서 · 🔀 머지)을 보이고 숫자 키로 그 Inbox 스레드를 열게 하면, Inbox에서 기다리는 결정을 놓치는 일이 준다.
- 재는 법: 미측정: Inbox 질문의 물은 시각(질문 첫 줄 `at`)과 고른 시각(`picked_at`)의 차이 중앙값을 머지 전 1주와 머지 뒤 1주로 비교한다 / 머지 뒤 1주
- 틀린 신호: 오른쪽 칸의 ❓ 수가 Inbox 화면의 열린 질문 수와 다르거나, 사용자가 오른쪽 칸을 두고 Inbox 탭을 따로 찾아 들어가는 일이 되풀이된다.

## 간단히

### 1. 한 줄 요약

- 보는 칸의 설계서 탭과 그림 변환을 걷고, 그 칸을 「Finn 차례(레포별 · 트랙별 Inbox 몫과 링크) · 최근 일 · 볼트와 릴리스」 칸으로 바꾸는 설계를 제안했다. 상태판은 지휘 칸 아래로 옮겨 지휘 탭을 반반으로 나누고, 답 대기 판정을 Inbox 기준으로 바꾸고, 트랙 줄 단계 표시 버그를 고친다.

### 2. 문제

- 보는 칸이 좁고 그림이 작아 설계서를 바로 이해하기 어렵다(사용자 말). 그래서 사용자는 설계서 보기와 결정 질문을 plannotator(웹)로 되돌렸다.
- 그런데 지휘 탭에서는 「지금 Inbox에서 나를 기다리는 것이 어느 레포 · 어느 트랙 것인가」가 안 보인다. 지휘는 질문을 Inbox로 묻는데, 상태판 Finn 차례와 답 대기 판정은 질문 파일을 본다. 질문 파일의 열린 질문은 0개다(지휘 확인, 2026-12-06).
- 트랙 줄 단계가 다른 phase를 보인다. 2026-12-06 상태판에서 lrn 트랙은 「2/17 outcome-check」(다른 phase)로, 이 트랙은 「18/18 review-fix-filter」(앞 트랙 seat-view의 phase)로 보였다.

### 맥락

넘겨받은 사실 (지휘, 2026-12-06)

- 사용자 결정: herdr는 작업 칸 · 상태판 · 깨움 · 정리만 맡는다. 설계서 보기와 결정 질문은 plannotator로 되돌린다. 이유(사용자 말): 보는 칸이 좁고 그림을 보기 어렵다 · plannotator가 편했다. 이 결정은 ADR-002(지휘 탭 보는 자리)의 전제를 뒤집어서 새 ADR(이 레포 ADR-003)로 남긴다
- 사용자가 고른 할 일: 설계서 탭과 그림 변환 걷기(README 설치 줄 포함. brew 지우기와 브라우저 캐시 지우기는 머지 뒤 사용자가 직접) · 답 대기 판정을 Inbox 기준으로 · 지휘 탭 50:50 · 두 칸 나눔(왼쪽 상태판 = 지금 상태, 오른쪽 칸 = 내 일과 지난 일) · 단계 표시 버그
- 왼쪽 상태판: 지휘 상태 · 깨움 · 출력 · 트랙 줄 · 정리. 트랙끼리 기다림은 트랙 줄 아래 「⏸ 무엇을 기다림」 한 줄(트랙 계획의 blocked step 사유에서). Finn 차례는 오른쪽으로 옮긴다 (사용자 승인)
- 오른쪽 칸 Finn 차례 넓힘 (사용자 결정 셋, AI 추천 수용, 2026-12-06). 사용자 말: 「작업 중인 것에 설계서와 결정이 필요한 건이 생기면 링크로, 관리하는 프로젝트별로 구분해서(전체 보여주기)」
  - 트랙 하나 = Inbox 스레드 하나. 지휘가 디스패치 때 그 레포 프로젝트(레포 클론 경로)에 「<트랙> · <주제>」 스레드를 열고 설계서 첨부 · 질문 · PR을 거기 모은다. 규칙 전에 이름을 지은 스레드가 하나 있다(이름은 한 번만 정해진다). 그래서 트랙과 스레드를 잇는 법은 이름 앞머리만 믿지 않고 트랙이 정한다
  - 여는 법: 숫자 키로 그 스레드를 브라우저로 연다(늘). 줄 클릭 터미널 링크(OSC 8)는 herdr가 넘기면 덤. Inbox 주소 포트는 재시작 때 바뀌니 매번 새로 읽는다
  - 답했거나 머지된 건은 숨기고 「오늘 끝난 결정 n · 머지 n」 한 줄로 보인다
  - 표식: ❓ 사용자 답이 필요한 열린 질문 · 📄 읽을 설계서(스레드 첨부) · 🔀 머지 확인 대기(스레드에 건 PR 중 열린 것) · ⏳ 트랙이 쓰는 중(Inbox에 사용자 몫 없음)
  - 프로젝트 목록은 지휘 설정 레포 넷을 늘 보인다. 일이 없으면 「없음」, 보류 표시는 읽을 곳이 있으면
  - 최근 일 · 볼트와 릴리스 묶음은 목록 아래에 둔다. 공간이 모자라면 목록이 먼저다
- 묶음은 떠오를 때 하나씩 더한다. 미리 일반화하지 않는다 (사용자 말)

코드 · 자료에서 확인한 사실 (검증 세션, 2026-12-06)

- 단계 표시 버그 원인(확인함): `phase_index_paths`는 이 브랜치가 바꾼 phase가 없으면 모든 phase를 돌려준다(`herdr/seat/seat.py:1706-1712`). 트랙 줄(`seat.py:1371-1382`)이 그 결과에서 안 끝난 phase 중 수정 시각이 가장 늦은 것을 고른다(`seat.py:553-562`). lrn 브랜치와 이 브랜치는 아직 phase를 바꾸지 않았다(merge-base 뒤 `phases` diff가 빈 출력). 모든 phase를 보는 쪽은 정리 판정을 「안 끝남」 쪽으로 두려는 장치다(`seat.py:1715-1725`)
- 지금 지휘 탭은 162×54칸이다. 지휘 65칸 | 오른쪽 97칸(위 상태판 14줄 · 아래 보는 칸 40줄)이다(`herdr pane layout`). `seat up`이 쓰는 비율은 `seat.py:1071-1073`이다
- Inbox 자료(plannotator 0.29.18): `~/.plannotator/inbox/projects/<프로젝트>/`에 `project.json`(이름 · 루트 = 레포 주 클론 경로) · `messages.jsonl` · `questions.jsonl` · `pulls.jsonl`이 있다. 줄마다 `seq` · `at` · `record`가 있다. 같은 id가 여러 줄로 쌓이고, seq가 가장 큰 줄이 지금 값이다
- 질문 상태 규칙(plannotator 안의 `inboxQuestionState` 그대로): 대체됨(`superseded_by`) · 답장 안에서 답함(`answered_in_reply`) · 에이전트가 끝낸 할 일 · 스레드 보관(뿌리 메시지 `resolved_at`. 보관 뒤에 쓴 메시지는 빼고) · 치워 둠(`set_aside`)이면 닫힘이다. 그 밖에 `answer`가 없으면 열림, 있으면 고름(보내기 전) 또는 보냄이다. 열림 · 고름이 사람 몫이다
- 스레드: 뿌리 메시지 id가 `thread_id`이고 이름은 `thread_name`이다. 스레드에 건 PR(`pulls.jsonl`)은 상태(`open` · `merged` 등)와 머리 브랜치(`head`)를 갖는다. 첨부(`attachments`)는 보낸 파일 경로(`path`) · 이름 · 종류를 갖는다
- 스레드 주소는 `<Inbox 주소>#thread=<스레드 id>`다. Inbox 주소는 `inbox.json`의 `url`이다. `plannotator inbox --open <스레드>`가 그 스레드를 브라우저로 연다(`plannotator inbox --help`)
- 지금 Inbox 프로젝트: 지휘 설정 레포 넷 중 둘(claude-harness · claude-dotfiles)과 지휘 자리 · 볼트다. 지휘 자리 프로젝트에 11월 말 질문 6개가 열려 있다
- 볼트 경로는 지휘 설정의 `secondBrain.path`다. 하네스 릴리스는 `plugins/claude-harness/.claude-plugin/plugin.json` 버전을 올리는 커밋이고 태그는 없다. 설치본 버전 · 커밋은 `~/.claude/plugins/installed_plugins.json`에 있다
- 질문 파일과 `seat.py ask · answer · withdraw · label`을 부르는 곳: 하네스 0.57.0 스킬 · 훅에는 없다. 지휘 자리 폴더에는 이 트랙 지시문 한 곳뿐이다. 볼트의 지휘 자리 문서에 있는지는 모른다(작업 세션은 볼트를 읽지 않는다)

### 3. 전체 구조

```mermaid
flowchart LR
  subgraph OUT[읽기만]
    IB[(Inbox 자료 파일)]
    GH[gh: 머지 · 릴리스 · sync]
    WT[트랙 worktree의 phase]
    LG[(장부 · 깨움 기록)]
    VB[볼트 git]
  end
  BD[상태판 seat.py board<br/>모으기 · 판정 · 깨움]
  LEFT[왼쪽 아래 상태판 화면<br/>지휘 · 트랙 줄 · ⏸ · 정리]
  BJ[(board.json)]
  RIGHT[오른쪽 칸 seat.py view<br/>Finn 차례 · 최근 일 · 볼트와 릴리스]
  PL[plannotator 브라우저]
  IB --> BD
  GH --> BD
  WT --> BD
  LG --> BD
  VB --> BD
  BD --> LEFT
  BD --> BJ --> RIGHT
  RIGHT -- 숫자 키 --> PL
```

지휘 탭 배치(바뀐 뒤)

```
┌──────────────── 81 ───────────────┬──────────────── 81 ───────────────┐
│ 지휘 칸 (위 75)                    │ 오른쪽 칸 (seat.py view)           │
│                                   │  Finn 차례 · 최근 일 · 볼트와 릴리스 │
│                                   │                                   │
├───────────────────────────────────┤                                   │
│ 상태판 (아래 25)                   │                                   │
└───────────────────────────────────┴───────────────────────────────────┘
```

왼쪽 아래 상태판(지어낸 예)

```
01:52 · 지휘 쉼 · 깨움 3(헛 1) · 출력 120k
트랙
 ▶ tut 검증 ▓▓░░░ 1/3 tutorial-template 4분
 · tut 구현 ▓▓░░░ 1/3 tutorial-template 12분
   ⏸ lrn 학습용 틀 머지 기다림
 ▶ lrn 검증 설계 중 26분
정리 지울 worktree 0 · 검사 0/2
```

오른쪽 칸(지어낸 예, 사용자가 본 그림 꼴)

```
Finn 차례 3                                   ↻ 01:52
─ claude-harness ───────────── ❓1 📄1 🔀0 ─
 [1] lrn  학습용 틀        ❓ 첫 장 구성 · 12분
                           📄 설계서 초안 · 정할 것 1
 [2] tut  레포 튜토리얼    ⏳ 화면 틀 · lrn 기다림
─ claude-dotfiles ──────────── ❓0 📄0 🔀0 ─
 [3] panel 오른쪽 칸       ⏳ 설계 중
─ jtwjs-desk ───────────────── 없음 ────────
─ stack-kits ───────────────── 없음 ────────
오늘 끝난 결정 6 · 머지 4
숫자 키 = 그 트랙 스레드를 브라우저로 열기
최근 일
 01:40 머지 claude-harness#191 로컬 검증 통과 표시
 01:28 깨움 lrn 검증 idle 15분
 01:12 시작 lrn 검증
볼트와 릴리스
 볼트 push 안 한 커밋 3
 하네스 릴리스 대기 PR 4 · 설치본 0.57.0
 dotfiles sync 필요 · 새 커밋 2
```

### 4. 고른 안과 버린 안

- `drop-viewer-docs` 보는 칸의 설계서 탭 · 그림 변환(mermaid · SVG) · glow 글 서식 · Kitty 그림을 걷고, README 설치 줄 넷을 뺀다
  - 이유: 설계서 보기는 plannotator로 돌아갔고, 남기면 쓰지 않는 코드와 brew 의존 넷이 남는다
  - 주체: 사용자(2026-12-06, 지시문)
- `inbox-source` Finn 차례와 답 대기 판정은 Inbox 자료 파일을 직접 읽는다. 파일 수정 시각 · 크기가 바뀐 바퀴에만 다시 읽는다. 답 대기는 「그 트랙 스레드에 ❓(열림 · 고름 질문)가 있음」이고, 닫히면 닫힌 시각부터 시간 초과를 다시 잰다
  - 이유: 지휘가 이미 Inbox로 묻는다. 파일 읽기는 Inbox에 아무것도 쓰지 않는다
  - 버린 안: `plannotator inbox call read_thread`(스레드를 읽으면 「읽음」이 정리되고, 꺼진 Inbox를 켠다 = 읽기만 규칙에 어긋남) · 질문 파일 그대로(아무도 쓰지 않는다)
  - 주체: 사용자(Inbox 기준, 지시문) · 트랙(파일 직접 읽기, 하네스 레포 ADR-026)
- `thread-track-link` 트랙과 스레드는 같은 레포 프로젝트 안에서 이 순서로 잇는다: ① 스레드 이름 앞머리가 「<트랙 짧은 이름> · 」(짧은 이름 = 상태판 트랙 이름) ② 스레드에 건 PR의 머리 브랜치가 트랙 worktree 브랜치 ③ 스레드 첨부 경로가 트랙 worktree 안. 못 이은 스레드에 사람 몫이 있으면 그 프로젝트 아래 스레드 이름 줄로 따로 보이고, 답 대기에는 세지 않는다
  - 이유: 지휘가 따로 적을 것이 없다. 규칙 전 스레드도 PR이나 설계서 첨부가 붙으면 이어진다
  - 버린 안: 지휘가 쓰는 대응 표(새 계약 파일이 하나 늘고 지휘 일이 는다) · `seat track --thread <이름>`(이미 연 트랙은 못 잇고, 지휘의 트랙 여는 명령이 바뀐다)
  - 주체: 트랙(지휘가 맡김, 2026-12-06)
- `panel-groups` 오른쪽 칸은 Finn 차례 · 최근 일 · 볼트와 릴리스 셋이다. Finn 차례의 🔀는 스레드에 건 열린 PR이고, 지금의 gh 열린 PR 목록 조회는 뺀다. 지시문의 「할 일(릴리스 대기 · sync 필요)」은 새 Finn 차례 그림에 자리가 없어 「볼트와 릴리스」에 둔다. 승인 창(❗)은 그 트랙 줄에 붙인다. 머리 숫자는 사람 몫 합(❓ 질문 수 · 📄 · 🔀 · ❗)이고 탭 줄 「Finn n」과 같다
  - 이유: 사용자가 본 그림 꼴을 따르고, 같은 수를 두 곳에 두지 않는다
  - 주체: 사용자(묶음 · 그림, AI 추천 수용) · 트랙(할 일 자리 · 승인 창 자리 · 머리 숫자, 하네스 레포 ADR-026)
- `drop-question-file` 질문 파일을 읽는 코드와 `seat.py ask · answer · withdraw · label`을 지운다. 질문 파일 자체는 사용자 기록이라 코드가 지우지 않고 읽지만 않는다
  - 이유: 질문은 Inbox로 간다. 질문 창고가 하나여야 Finn 차례 수를 믿는다
  - 버린 안: 명령을 남긴다(쓰면 아무 화면에도 안 보이는 질문이 생긴다)
  - 주체: 사용자(2026-12-06, AI 추천 수용)
- `board-json-shape` `board.json`의 Finn 항목을 Inbox 꼴(프로젝트 · 트랙 · 스레드 · 표식)로 바꾸고, 트랙 줄에 프로젝트 · 스레드 · 지금 step · 기다림을 더하고, 새 칸(레포 목록 · 스레드 · 오늘 끝난 것 · 최근 일 · 볼트 · 하네스 · dotfiles · Inbox 주소)을 더한다. 옛 질문 항목과 gh 열린 PR 항목은 뺀다
  - 이유: 읽는 곳은 보는 칸 · 탭 줄 둘이고 둘 다 이 PR에서 고친다. 꼴이 하나라 다음 묶음은 칸 하나만 더한다
  - 버린 안: 옛 칸을 두고 새 칸만 더한다(같은 사실이 두 꼴로 남는다)
  - 주체: 사용자(2026-12-06, AI 추천 수용)
- `layout-half` 지휘 탭은 왼쪽 열(지휘 위 75 · 상태판 아래 25) | 오른쪽 칸 50이다. `seat up`이 이 배치로 만든다. 지금 열린 탭은 머지 뒤 herdr 명령 둘(상태판 칸 옮기기 · 비율 맞추기)로 한 번 옮긴다
  - 이유: 사용자가 50:50을 골랐다. 이미 열린 탭은 `seat up`을 다시 부를 수 없다(지휘 · 트랙이 죽는다)
  - 버린 안: `seat.py layout` 새 명령(한 번 쓰고 남는 명령이고, 칸이 무엇을 도는지 알아내는 코드가 는다)
  - 주체: 사용자(50:50) · 트랙(왼쪽 열 위아래 · 옮기는 법, 하네스 레포 ADR-026)

### 5. 트레이드오프

- Inbox 파일을 직접 읽는다: 읽음 표시 · 켜기 같은 부작용이 없다. 대신 plannotator가 자료 꼴(v1)을 바꾸면 Finn 차례가 「Inbox 못 읽음」 한 줄로 떨어진다
- 이름 앞머리와 증거로 잇는다: 지휘 일이 늘지 않는다. 대신 규칙 전 스레드는 PR · 설계서 첨부가 붙기 전까지 트랙 줄에 안 붙는다. 그동안 그 트랙은 답 대기로 안 잡혀 헛깨움이 날 수 있다
- 보는 칸 그림을 걷는다: 코드와 brew 의존 넷이 빠진다. 대신 herdr 안에서는 설계서를 못 보고 브라우저로 간다

### 우리 칸

- 제약
  - 파이썬 3.9 표준 라이브러리만 쓴다
  - Inbox 자료는 읽기만 한다. 테스트는 진짜 herdr · gh · plannotator 자료를 건드리지 않는다(가짜 자료 폴더, 가짜는 실제 버전에 있는 옵션 · 꼴만 받는다)
  - 공개 레포다. 사람 이름 · 홈 절대 경로 · 비밀값 · Inbox 질문 원문을 커밋하지 않는다
  - 소유 경로 밖은 고치지 않는다
  - 질문 파일 · `board.json` · `[seat]` 깨움 줄은 지휘와 맺은 계약이다(ADR-002). 바꾸는 것은 「9. 열린 질문과 누가 정하나」로 올린다
- 가정
  - Inbox 자료 꼴은 plannotator 0.29.x 동안 그대로다. 확인: 실제 환경 step에서 진짜 자료를 읽어 화면으로 본다
  - 지휘가 「<트랙> · <주제>」 이름 규칙을 지킨다
  - herdr가 OSC 8 링크를 Ghostty로 넘긴다(모름). 확인: 실제 환경 step
  - gh 호출이 레포마다 하나 · 하네스 둘 · dotfiles 하나 늘어도 5분 간격이면 한도 안이다(추정)
- 비기능 수치
  - 상태판 한 바퀴 간격 2초를 지킨다. Inbox 자료는 파일 수정 시각 · 크기가 바뀐 바퀴에만 다시 읽는다. 가장 큰 프로젝트 전부 읽기 33ms(2026-12-06 실측, 1967줄)
  - gh 조회는 지금처럼 뒤에서 5분마다 돈다
  - 오른쪽 칸은 가로 40칸 · 세로 20줄에서도 Finn 차례 목록이 먼저 보인다
- 사람이 볼 것
  - 👤 머지 · sync · 상태판과 보는 칸 다시 띄우기 · 배치 옮기기 뒤, 왼쪽(지휘 · 상태판)과 오른쪽 칸이 반반이다
  - 👤 오른쪽 칸 Finn 차례에 레포 넷과 트랙 줄이 뜨고, ❓ 수가 Inbox 화면의 열린 질문 수와 같다
  - 👤 숫자 키로 그 트랙 스레드가 브라우저에 열린다

## 자세히

### 6. 목표와 비목표

#### 목표

- 보는 칸의 설계서 탭 · 그림 변환 · glow · Kitty 그림 코드와 테스트, README 설치 줄 넷을 뺀다
- 왼쪽 상태판: Finn 차례를 빼고, 트랙 줄 아래 「⏸ <blocked step 사유>」를 더한다
- 오른쪽 칸: Finn 차례(레포별 · 트랙별, 숫자 키 · 링크) · 최근 일 · 볼트와 릴리스
- 답 대기 판정과 「결정 대기」 알림을 Inbox 기준으로 바꾼다
- 지휘 탭 50:50(`seat up`과 지금 탭 옮기는 명령)
- 트랙 줄 단계는 그 트랙 브랜치의 phase만 본다
- ADR-003으로 ADR-002의 바뀐 결정을 남긴다

#### 비목표

- 오른쪽 칸에서 답하기 · 설계서 보기. plannotator 몫이다
- 트랙 상태 바뀜(일함 ↔ 쉼)을 최근 일에 넣기. 응답마다 바뀌어 줄이 넘친다. 다시 볼 조건: 사용자가 「언제 멈췄나」를 최근 일에서 찾는 일이 생기면
- 보류 표시. 읽을 곳이 없다. 다시 볼 조건: 지휘가 보류를 적는 곳이 생기면
- 볼트 프로젝트를 Finn 차례에 보이기. 지휘 설정 레포가 아니다. 지휘 자리 프로젝트는 사람 몫이 있을 때만 「지휘」 줄로 보인다
- 머지 가드 조건(Risk · CI · 규칙 파일)을 칸에서 다시 판정하기. 하네스 규칙 사본이 생긴다
- 숨긴 줄 보기 · 스크롤 키. 다시 볼 조건: 목록이 칸 높이를 넘는 일이 생기면

### 7. 대안 비교

| 정할 것 | 안 | 지휘 일 | 부작용 | 규칙 전 스레드 | 코드 |
|---|---|---|---|---|---|
| 트랙 · 스레드 잇기 | 이름 앞머리 + 증거(고름) | 없음 | 없음 | PR · 첨부가 붙으면 이어짐 | 함수 하나 |
| | 지휘 대응 표 | 디스패치마다 한 줄 | 새 계약 파일 | 바로 이어짐 | 명령 + 파일 |
| | `seat track --thread` | 여는 명령에 인자 | 없음 | 못 이음 | 인자 · 장부 칸 |
| Inbox 읽는 길 | 파일 직접(고름) | 없음 | 없음 | - | 꼴 읽기 |
| | `inbox call read_thread` | 없음 | 읽음 정리 · Inbox 켜기 | - | 바퀴마다 프로세스 |
| 지금 탭 옮기기 | herdr 명령 둘(고름) | 머지 뒤 한 번 | 없음 | - | 없음 |
| | `seat.py layout` | 없음 | 없음 | - | 새 명령 |

### 8. 상황별 동작

| 이럴 때 | 이렇게 |
|---|---|
| 트랙 브랜치가 phase를 안 바꿨다 | 트랙 줄 단계 「설계 중」. 다른 phase 진행도를 안 보인다 |
| 트랙 브랜치 git이 실패했다 | 트랙 줄 단계 「단계 ?」. 정리 판정은 지금처럼 모든 phase를 본다 |
| 트랙 phase에 blocked step이 있다 | 왼쪽 트랙 줄 아래 「⏸ <사유>」, 오른쪽 그 트랙 ⏳ 줄에 「· <사유>」 |
| Inbox 폴더가 없다 | Finn 차례는 트랙 줄만(⏳)이고 머리 줄에 「Inbox 없음」. 답 대기는 아무도 아니다 |
| Inbox 줄이 깨졌다 · 꼴이 다르다 | 그 줄만 건너뛰고 「Inbox n줄 못 읽음」 경고 |
| `inbox.json`이 없거나 주소가 없다 | 링크 없이 그리고 숫자 키는 지금처럼 `--open`으로 연다 |
| plannotator 명령이 없다 | 숫자 키에 「plannotator 없음」 한 줄 |
| 스레드가 없는 트랙 줄의 숫자 키 | 「열 스레드 없음」 한 줄 |
| 한 트랙에 스레드가 둘 이상 이어졌다 | 사람 몫은 모두 그 트랙 줄에 모으고, 숫자 키는 마지막 메시지가 가장 늦은 스레드를 연다 |
| 못 이은 스레드에 사람 몫이 있다 | 그 프로젝트 아래 스레드 이름 줄(번호 있음). 답 대기에는 세지 않는다 |
| 트랙 phase에 blocked step이 있다 | 트랙 줄 아래 「⏸ <사유>」. 답 대기처럼 시간 초과 깨움에서 빠지고, 풀린 바퀴부터 다시 센다 |
| 지휘 자리 프로젝트에 사람 몫이 있다 | 레포 넷 아래 「지휘」 줄로 보인다 |
| gh가 실패했다 | 머지 · 릴리스 · sync는 지난 값과 「gh 실패(마지막 HH:MM)」. 처음부터 실패면 「?」 |
| 볼트에 upstream이 없다 · git 실패 | 「볼트 ?」 |
| 칸 높이가 모자란다 | Finn 차례 → 오늘 끝난 결정 → 볼트와 릴리스 → 최근 일 순으로 남기고 뒤를 자른다 |
| 바깥 글(스레드 이름 · 질문 · PR 제목)에 제어 글자가 있다 | 지금처럼 화면에 내기 전에 거른다(C0 · C1 포함) |
| board.json이 낡았다 | 머리 줄에 「상태판 n분 전」 |

### 테스트 계획

| AC | Given | When | Then |
|---|---|---|---|
| AC-1 | README | 읽는다 | glow · librsvg · mermaid-cli · chrome-headless-shell 설치 줄이 없다 |
| AC-2 | seat.py | 읽는다 | glow · mmdc · rsvg-convert를 부르는 줄과 Kitty 그림 신호가 없다 |
| AC-3 | 보는 칸이 떠 있다 | Tab · Enter · 화살표를 누른다 | 화면이 바뀌지 않는다(설계서 탭 없음) |
| AC-4 | 트랙 · Inbox 질문이 있다 | 왼쪽 상태판을 그린다 | 「Finn 차례」 줄이 없다 |
| AC-5 | 트랙 phase에 blocked step(사유 있음)이 있다 | 왼쪽 상태판을 그린다 | 그 트랙 줄 바로 아래 「⏸ <사유>」 한 줄 |
| AC-6 | 트랙 브랜치가 phase를 안 바꿨고 다른 phase가 있다 | 트랙 줄을 만든다 | 단계 「설계 중」, 다른 phase 진행도가 없다 |
| AC-7 | 트랙 브랜치가 phase 하나를 바꿨다(커밋 · 추적 안 됨) | 트랙 줄을 만든다 | 그 phase 진행도 |
| AC-8 | 트랙 worktree git이 실패한다 | 트랙 줄을 만든다 | 「단계 ?」, 정리 판정은 모든 phase를 본다 |
| AC-9 | 질문 줄 여럿(대체됨 · 답장 안 답 · 보관 · 치워 둠 · 답 없음 · 고름 · 보냄) | Inbox를 읽는다 | 답 없음 · 고름만 사람 몫 |
| AC-10 | 같은 질문 id가 여러 줄 | Inbox를 읽는다 | seq가 가장 큰 줄 값 |
| AC-11 | 보관된 스레드에 보관 뒤 새 질문 | Inbox를 읽는다 | 새 질문만 사람 몫 |
| AC-12 | Inbox 폴더 없음 · 깨진 줄 | Inbox를 읽는다 | 없음 표시 · 깨진 줄 수 경고, 다른 줄은 읽힌다 |
| AC-13 | 같은 레포 프로젝트에 「<짧은 이름> · 주제」 스레드 | 잇는다 | 그 트랙에 잇는다 |
| AC-14 | 이름이 규칙 밖이고 스레드 PR 머리 브랜치가 트랙 브랜치 | 잇는다 | 그 트랙에 잇는다 |
| AC-15 | 이름이 규칙 밖이고 첨부 경로가 트랙 worktree 안 | 잇는다 | 그 트랙에 잇는다 |
| AC-16 | 다른 레포 프로젝트에 같은 짧은 이름 스레드 | 잇는다 | 잇지 않는다 |
| AC-17 | 못 이은 스레드에 열린 질문 | 오른쪽 칸을 그린다 | 그 프로젝트 아래 스레드 이름 줄 |
| AC-18 | 트랙 스레드에 열린 질문, 트랙 idle 15분 넘음 | 상태판 바퀴 | 지휘를 깨우지 않는다 |
| AC-19 | 그 질문이 닫혔다 | 상태판 바퀴 | 닫힌 시각부터 15분 뒤에 깨운다 |
| AC-20 | 못 이은 스레드에 열린 질문, 같은 레포 트랙 idle 15분 넘음 | 상태판 바퀴 | 깨운다 |
| AC-37 | 트랙 phase에 blocked step, 트랙 idle 15분 넘음 → 그 step이 풀림 | 상태판 바퀴 | 막힌 동안 깨우지 않고, 풀린 바퀴부터 15분 뒤에 깨운다 |
| AC-21 | 새 열린 질문에 「Stopped」가 있다 | 둘째 바퀴 | 「결정 대기」 알림 한 번. 첫 바퀴는 울리지 않는다 |
| AC-22 | 지휘 설정 레포 넷, 한 레포에 일 없음 | 오른쪽 칸을 그린다 | 레포 넷이 설정 순서로 보이고 일 없는 레포는 「없음」 |
| AC-23 | 트랙에 ❓ · 📄 · 🔀 · 승인 창 | 오른쪽 칸을 그린다 | 「[n] 짧은 이름 주제」 줄 뒤로 표식 줄, 프로젝트 머리 ❓ · 📄 · 🔀 수 |
| AC-24 | 트랙에 사람 몫이 없다 | 오른쪽 칸을 그린다 | 「⏳ <지금 step>[ · <기다림 사유>]」, phase가 없으면 「⏳ 설계 중」 |
| AC-25 | 오늘 고른 질문 · 오늘 머지된 PR, 어제 것 | 오른쪽 칸을 그린다 | 「오늘 끝난 결정 n · 머지 n」에 오늘 것만, 답한 질문 · 머지된 PR 줄은 없다 |
| AC-26 | 사람 몫 합 N | 오른쪽 칸 · 탭 줄을 그린다 | 머리 「Finn 차례 N」 = 탭 줄 「Finn N」 |
| AC-27 | 지휘 자리 프로젝트에 열린 질문 | 오른쪽 칸을 그린다 | 레포 넷 아래 「지휘」 줄 |
| AC-28 | 스레드가 이어진 줄 [2] | 숫자 키 2 | `plannotator inbox --open <스레드 id>`를 셸 없이 부른다 |
| AC-29 | 스레드 없는 줄 · plannotator 없음 | 숫자 키 | 「열 스레드 없음」 · 「plannotator 없음」 한 줄 |
| AC-30 | Inbox 주소가 있다 | 트랙 줄을 그린다 | 줄이 OSC 8 링크 `<주소>#thread=<id>`로 감싸이고, 주소가 없으면 링크 없음 |
| AC-31 | 깨움 · 시작 · 닫힘 · 머지 기록 | 오른쪽 칸을 그린다 | 「최근 일」에 시각 순 마지막 6줄 |
| AC-32 | 볼트 앞선 커밋 · 하네스 릴리스 뒤 머지 · 설치본 · dotfiles 뒤처짐 | 오른쪽 칸을 그린다 | 「볼트와 릴리스」에 세 줄(sync는 뒤처졌을 때만), 못 읽은 값은 「?」 |
| AC-33 | 칸 높이 20줄, 목록이 길다 | 오른쪽 칸을 그린다 | Finn 차례 목록이 먼저 남고 최근 일이 먼저 잘린다 |
| AC-34 | herdr 시험 세션 | `seat up` | 왼쪽 열 지휘(위) · 상태판(아래), 오른쪽 칸, 가로 비율 0.5 |
| AC-35 | seat.py | `ask` · `answer` · `withdraw` · `label`을 부른다 | 인자 오류(종료 2)이고 질문 파일을 만들거나 바꾸지 않는다 |
| AC-36 | 질문 파일에 열린 질문이 있다 | 상태판 바퀴 · 보는 칸 | 그 파일을 읽지 않는다(깨움 · 화면에 영향 없음) · 지우지 않는다 |

### 9. 열린 질문과 누가 정하나

| # | 정할 것 | 선택지(고르면 생기는 일) | 추천 + 이유 체인 | 근거 파일:줄 | 개인 기록 관련 사실 | 주체 · 이유 |
|---|---|---|---|---|---|---|
| 1 | 질문 파일(`questions.jsonl`)과 `seat.py ask · answer · withdraw · label`을 어떻게 하나 | A 지운다: 명령 넷 · 파일 읽기 · 테스트가 빠진다. 지휘 자리 문서에 그 명령이 있으면 지휘가 그 줄을 지운다 / B 남긴다: 명령은 돌지만 아무 화면도 안 읽는다 | A: 질문은 이미 Inbox로 간다 → 남기면 쓰면 사라지는 질문을 지휘가 쓸 수 있다 → 지휘 · 사용자가 「어디에 물었지」를 두 곳에서 찾는다 → 궁극: 질문 창고가 하나여야 Finn 차례 수를 믿는다 | `herdr/seat/seat.py:1821-1904` · `seat.py:1349-1369` | 없음 | 사용자(2026-12-06, AI 추천 수용: A). 볼트 지휘 자리 문서 · 지휘 절차에 그 명령을 쓰라는 줄은 없다(지휘 확인) |
| 2 | `board.json` 칸을 바꾸나 | A 바꾼다: Finn 항목을 Inbox 꼴(프로젝트 · 트랙 · 스레드 · 표식)로 바꾸고, 트랙 줄에 프로젝트 · 스레드 · 기다림을 더하고, 새 칸(레포 목록 · 오늘 끝난 것 · 최근 일 · 볼트와 릴리스 · Inbox 주소)을 더한다. 옛 질문 항목(이름표 · ⛔)과 gh 열린 PR 항목은 빠진다 / B 옛 칸은 그대로 두고 새 칸만 더한다: 같은 사실이 두 꼴로 남는다 | A: board.json을 읽는 곳은 보는 칸 · 탭 줄 둘이고 둘 다 이 PR에서 고친다 → 옛 꼴을 남길 이유가 없다 → 궁극: 꼴이 하나라 다음 묶음을 더할 때 칸 하나만 더한다 | `seat.py:1597-1611` · `seat.py:1910-1924` · ADR-002 결정 「board.json」 | 없음 | 사용자(2026-12-06, AI 추천 수용: A) |

트랙이 정한 것 (하네스 레포 ADR-026 4줄)

- `thread-track-link` · `layout-half`(왼쪽 열 위아래 · 옮기는 법) · `panel-groups`(할 일 자리 · 승인 창 자리 · 머리 숫자): 「4. 고른 안과 버린 안」에 결정 · 대안 · 이유 · 대가가 있다
- `merge-signal` 🔀는 스레드에 건 열린 PR이다 · 대안: gh 열린 PR 전부 · 이유: 사용자 결정 표식 뜻 그대로이고 gh 조회가 하나 준다 · 대가: 스레드에 안 건 PR은 Finn 차례에 안 뜬다
- `recent-sources` 최근 일 = 깨움(전달됨) · 시작 · 닫힘 · 머지, 마지막 6줄 · 대안: 트랙 상태 바뀜까지 · 이유: 상태 바뀜은 응답마다 생겨 줄이 넘친다 · 대가: 「언제 멈췄나」는 최근 일에 없다
- `release-read` 하네스 릴리스 대기 = 기본 브랜치에서 `plugin.json`을 마지막으로 바꾼 커밋 뒤 커밋 수(gh api), 설치본 = `installed_plugins.json` 버전, dotfiles sync = 주 클론 HEAD 뒤 원격 커밋 수(gh api), 볼트 = `@{u}..HEAD` 커밋 수 · 대안: 레포 git fetch · 이유: 사용자 레포에 쓰기(fetch)를 하지 않는다 · 대가: 하네스 · dotfiles 레포 이름과 플러그인 이름을 코드 상수로 둔다
- `blocked-hold` 트랙 phase(그 브랜치가 바꾼 phase)에 blocked step이 있으면 답 대기처럼 시간 초과 깨움에서 뺀다. 풀리면 풀린 것을 본 바퀴 시각부터 다시 센다(지휘 실측 2026-12-06: tut 트랙 헛깨움) · 대안: 후속으로 미루기 · 이유: ⏸ 줄과 같은 자료라 더하는 코드가 작다 · 대가: blocked를 안 풀고 둔 트랙은 깨움 없이 계속 멈춰 있다(⏸ 줄로만 보인다)
- `release-read` 고침(리뷰 뒤 실측 2026-12-06, 주체 지휘): 하네스 릴리스 대기는 커밋 수가 아니라 기준 커밋 뒤 main first-parent 수(= PR 머지 수)다 · 대안: 커밋 수 그대로 두고 글을 「커밋」으로 · 이유: 머지 커밋 PR 하나(#192)가 커밋 26개로 보여 「릴리스 대기 PR 31」이 PR 5개를 31로 보였다 · 대가: 세션 시작 훅(커밋 수)과 숫자가 갈릴 수 있다(하네스 후속 후보)
- `wait-age` 오른쪽 칸 ❓ · ❗ 표식의 기다린 시간은 60분 미만 「n분」 · 하루 미만 「n시간」 · 그 이상 「n일」(버림)이다(리뷰 뒤 실측 2026-12-06, 주체 지휘) · 대안: 분 그대로 · 이유: 「11308분」은 한눈에 안 읽힌다 · 대가: 한 시간 넘으면 분 단위가 안 보인다
- `decision-alert` 「결정 대기」 알림은 Inbox 새 열린 질문 중 「Stopped」가 있는 것으로 · 대안: 알림 빼기 · 이유: 지금 ⛔ 알림의 뜻을 그대로 옮긴다 · 대가: Inbox 쪽 알림과 겹칠 수 있다

## 아주 자세히

### 10. 상세 설계

모두 `herdr/seat/seat.py` 한 파일이다. 코어(입출력 없음)와 셸(파일 · 프로세스)을 지금처럼 나눈다.

빼는 것

- 보는 칸: `split_doc` · `_mermaid_source` · `image_path` · `png_size` · `fit_cells` · `kitty_chunks` · `_git_root` · `_newest_doc` · `_cell_px` · `_view_image`, `Viewer`의 설계서 · 그림 · glow 부분, 상수 `GLOW_*` · `RSVG_*` · `MMDC_*` · `KITTY_*`
- 질문 파일: `questions_state` · `open_questions` · `next_label` · `validate_ask` · `LABEL_RE` · `new_alerts` · `cmd_ask` · `cmd_answer` · `cmd_withdraw` · `cmd_label` · `_open_ask` · `_questions` · `_questions_path` · `BoardLoop._questions`, 파서의 네 명령
- `gh_scan`의 열린 PR 목록 조회
- README 설치 줄 넷(glow · librsvg · mermaid-cli · 브라우저)

코어(입출력 없음)

- `inbox_project(project_text, message_lines, question_lines, pull_lines) -> (project, threads, bad)`: 줄마다 `record.id`로 seq가 가장 큰 줄을 고른다. project = `{name, root}`. thread = `{id, name, last_at, open: [{prompt, since, stopped}], closed_at, picked: [고른 시각], doc: {name, open} | None, pulls: [{ref, title, state, head}], paths: [첨부 경로]}`. 질문 상태는 「맥락」의 plannotator 규칙. 보관 판정은 뿌리 메시지에 `resolved_at`이 처음 생긴 줄의 seq와 질문 메시지 첫 줄 seq를 비교한다. doc는 사람 메시지가 뒤따르지 않은 가장 늦은 에이전트 메시지의 마크다운 첨부다
- `link_threads(projects, tracks) -> {thread_id: track}`: tracks = `[{track, short, repo, worktree, branch}]`. 같은 레포(프로젝트 root == 트랙 레포 경로) 안에서 ① 이름이 `<short> · `로 시작 ② PR `head` == branch ③ 첨부 경로가 worktree 안
- `phase_blocked(text) -> [사유]`: phase index.json에서 status `blocked`인 step의 `blocked_reason`
- `recent_lines(wakes, ledger, merged, prefixes, n=6) -> [{at, text}]`
- `count_newer(shas, sha) -> int | None`: 최신부터 늘어선 커밋 목록에서 sha 앞 개수, 없으면 None
- `render_board(model, width)`: Finn 차례를 빼고, 트랙 묶음의 마지막 줄 아래 `   ⏸ <사유>`를 사유마다 한 줄
- `render_panel(model, width, rows) -> (lines, row_threads)`: 「3. 전체 구조」 그림 꼴. row_threads는 [n]마다 스레드 id 또는 None. 스레드 링크는 `_fit`로 자른 뒤 OSC 8로 감싼다(자른 뒤 감싸야 닫는 신호가 잘리지 않는다)

셸

- `inbox_load(root) -> {폴더: (project, threads)}`: `~/.plannotator/inbox/projects/*/`. 파일마다 (수정 시각, 크기)가 같으면 지난 결과를 쓴다. 주소는 `inbox.json`의 `url`만 읽는다(다른 칸은 읽지 않는다). 자료 폴더는 `SEAT_INBOX_DIR`로 바꿀 수 있다(테스트)
- 트랙 정보: `git rev-parse --git-common-dir`의 부모로 트랙 레포를 찾고(worktree 경로로 캐시), `git branch --show-current`로 브랜치를 읽는다
- `_phase(cwd)`: `branch_phase_names`가 None이면 「단계 ?」, 바뀐 phase가 없으면 「설계 중」, 있으면 그 phase들로 `phase_text`. `phase_index_paths` · `_phases_done`(정리)은 그대로
- `BoardLoop._once`: 답 대기 = 이어진 스레드에 열린 질문이 있거나 phase에 blocked step이 있는 트랙의 칸 이름, restarts = 그 트랙 스레드들의 `closed_at`과 blocked가 풀린 것을 본 바퀴 시각 중 최대. 「결정 대기」 알림 = 처음 본 열린 질문 중 stopped(첫 바퀴는 울리지 않음)
- `gh_scan`: 레포마다 `gh pr list --state merged --limit 10 --json number,title,mergedAt`, 하네스 레포에서 `gh api 'repos/{owner}/{repo}/commits?path=plugins/claude-harness/.claude-plugin/plugin.json&per_page=1'` · `gh api 'repos/{owner}/{repo}/commits?per_page=100'`, dotfiles 레포에서 `gh api 'repos/{owner}/{repo}/commits?per_page=100'`과 주 클론 `git rev-parse HEAD`, 볼트 `git -C <secondBrain.path> rev-list --count @{u}..HEAD`. 레포는 지휘 설정 레포의 폴더 이름(`claude-harness` · `claude-dotfiles`)으로 고른다. 설치본은 `installed_plugins.json`의 `claude-harness@jtwjs-plugins` 첫 항목 `version`
- `cmd_view`: board.json만 읽어 `render_panel`로 그린다. 키는 숫자 1~9 · q · Ctrl-C만 쓴다. 숫자 키는 스레드 id가 `msg_[0-9A-Za-z]{6,64}`일 때만 `["plannotator", "inbox", "--open", id]`를 셸 없이, 입출력을 닫고 새 세션으로 띄운다
- `cmd_up`: 뿌리 칸을 `right` 0.5로 나눠 오른쪽에 보는 칸, 뿌리 칸을 `down` 0.75로 나눠 아래에 상태판

`board.json` (바뀐 꼴)

```json
{
  "at": 0, "conductor": {}, "wakes": {}, "output_today": 0, "warnings": [], "repo_prefixes": [],
  "tracks": [{"name": "", "track": "", "role": "verify", "state": "idle", "phase": "", "waiting": false,
              "minutes": 0, "worktree": "~/…", "project": "claude-harness", "thread": "msg_…", "step": "", "blocked": [""]}],
  "projects": ["claude-harness", "jtwjs-desk", "stack-kits", "claude-dotfiles"],
  "threads": [{"id": "msg_…", "project": "claude-harness", "name": "", "track": "claude-harness-lrn", "last_at": 0}],
  "finn": [{"kind": "question", "project": "", "thread": "msg_…", "track": "", "prompt": "", "since": 0, "stopped": false},
           {"kind": "doc", "project": "", "thread": "", "track": "", "name": "", "open": 1},
           {"kind": "merge", "project": "", "thread": "", "track": "", "ref": "owner/repo#1", "title": ""},
           {"kind": "blocked", "project": "", "track": "", "name": "", "minutes": 0}],
  "done_today": {"decisions": 0, "merges": 0},
  "recent": [{"at": 0, "text": ""}],
  "vault": {"ahead": 0}, "harness": {"unreleased": 0, "installed": "0.0.0"}, "dotfiles": {"behind": 0},
  "inbox": {"ok": true, "url": "http://localhost:0/"},
  "cleanup": {}, "gh": {"ok": true, "last_ok": 0}
}
```

- 지휘 자리 프로젝트의 항목은 `project`가 `"지휘"`다. 못 읽은 수는 `null`이다

### 11. 공통 관심사

- 보안: Inbox 자료와 `inbox.json`은 읽기만 한다. `inbox.json`의 토큰은 읽지 않고 board.json · 화면에 쓰지 않는다. 숫자 키는 셸을 거치지 않고 스레드 id 꼴을 검사한 뒤에만 부른다. 바깥 글은 지금처럼 화면에 내기 전에 제어 글자(C0 · C1)를 거른다
- 개인정보: board.json은 이 맥 상태 폴더에만 있다(git 밖). 테스트 자료는 지어낸 글이다. 커밋에 Inbox 원문을 넣지 않는다
- 운영: Inbox 꼴이 바뀌면 경고 한 줄로 떨어지고 상태판은 돈다. 질문 파일은 지우지 않는다
- 비용: gh 호출은 5분마다 레포 넷 × 1 + 하네스 2 + dotfiles 1 = 7번(지금 레포 넷 × 1에 머지된 worktree 조회). 열린 PR 조회 넷이 빠지고 머지 목록 넷이 들어온다

### 12. 배포와 롤백

배포 순서

1. PR을 머지하고 `./sync.sh`로 `~/.config/herdr/seat/seat.py`를 받는다
2. 상태판 칸에서 Ctrl-C 뒤 같은 `seat.py board …` 명령을 다시 띄운다. 보는 칸 칸에서 q 뒤 `seat.py view`를 다시 띄운다
3. 지금 지휘 탭을 반반으로 옮긴다: 상태판 칸을 지휘 칸 아래로 옮기고(`herdr pane move <상태판> --target-pane <지휘> --split down --ratio 0.75`) 지휘 탭 가로 나눔을 0.5로 맞춘다(정확한 명령은 실제 환경 step에서 시험 세션으로 확인해 PR 본문에 싣는다)
4. 사용자가 원하면 `brew uninstall glow librsvg mermaid-cli`와 브라우저 캐시 지우기를 직접 한다

되돌리기

- 이 PR을 되돌리는 커밋을 머지하고 `./sync.sh` 뒤 두 칸을 다시 띄운다. 질문 파일은 지우지 않았으니 옛 상태판이 그대로 읽는다. 배치는 `herdr pane move`로 되돌린다
