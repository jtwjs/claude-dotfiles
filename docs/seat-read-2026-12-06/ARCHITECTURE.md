# seat-read ARCHITECTURE

> 설계서 `DESIGN-DOC.md` 최종본에서 뽑았다. 줄 끝 `(← 칸 이름)`은 설계서 출처다. 바탕 구조는 `docs/seat-panel-2026-12-06/ARCHITECTURE.md` 그대로이고, 이 문서는 바뀌는 칸만 쓴다.

## 개요

- `herdr/seat/seat.py` 한 파일 안의 코어(입출력 없음) · 셸 나눔은 그대로다. 바뀌는 것은 그리기 함수 둘(`render_board` · `render_panel`)과 셸 둘(`cmd_board` 화면 쓰기 · `cmd_up` 칸 나눔)이다 (← 3. 전체 구조)
- `board.json` 꼴 · 쓰는 곳(`BoardLoop`) · 읽는 곳(`Viewer` · `bar_text`)은 바뀌지 않는다 (← 우리 칸)

## 계층 배치

```mermaid
flowchart TB
  subgraph CORE[코어 - 입출력 없음]
    RB[render_board ✎다시 씀<br/>머리 · 트랙 표 · 기다림 · 정리]
    RP[render_panel ✎다시 씀<br/>내 차례 · 최근 일 · 볼트와 릴리스 · 안내]
    ST[_style 등 색 입히기 ★새]
  end
  subgraph SHELL[셸]
    CB[cmd_board ✎대체 화면 · 줄마다 지우기]
    VW[cmd_view · Viewer 그대로]
    UP[cmd_up ✎오른쪽을 위아래로]
    BL[BoardLoop 그대로]
  end
  BL --> RB
  CB --> BL
  VW --> RP
  RB --> ST
  RP --> ST
```

- 코어: 시계 · 파일 · 프로세스를 부르지 않는다. 모형 · 너비 · 줄 수 · 지금 시각은 인자로만 받는다(이 파일 머리 규칙) (← 10. 상세 설계)
- 셸: 화면 신호 쓰기와 herdr 부르기만 바뀐다 (← 10. 상세 설계)

## 데이터 흐름

```mermaid
flowchart LR
  BJ[(board.json)] --> RB[render_board ✎] --> CB[cmd_board ✎<br/>대체 화면에 줄마다 씀] --> TOP[상태판 칸]
  BJ --> VW[Viewer.reload] --> RP[render_panel ✎] --> FR[Viewer.frame<br/>safe_term · clip_ansi] --> BOT[보는 칸]
  RP -- row_threads --> KEY[숫자 키 → plannotator inbox --open]
```

- `render_panel`의 둘째 돌려줌 값(row_threads)은 지금처럼 숫자 n마다 스레드 id다. 뜻이 「번호 [n] 줄」에서 「숫자 키 n이 붙은 줄」로 바뀌고 꼴은 같다 (← 4. 고른 안과 버린 안)

## 경계 · 의존 방향

- 그리기 함수는 board.json 모형만 읽는다. Inbox · gh · 장부를 다시 읽지 않는다 (← 우리 칸)
- 색 신호는 그리기 함수가 맨글을 자른 뒤에 입힌다. 화면 줄 너비는 신호를 0칸으로 센다(`clip_ansi`) (← 트랙이 정한 것 `style-after-fit`)
- 바깥 글(스레드 이름 · 질문 글 · PR 제목 · 최근 일 글 · 단계 · 사유)은 지금처럼 `_plain`을 지난 뒤에만 그린다 (← 8. 상황별 동작)

## 상태 관리 규약

- 상태판 · 보는 칸 모두 상태를 두지 않는다. 바퀴마다 board.json 모형 하나로 화면 전체를 다시 그린다 (← 10. 상세 설계)
- `Viewer.row_threads`는 지난 frame의 숫자 키 → 스레드 대응이다(지금 그대로) (← 10. 상세 설계)

## 불변 규칙

- board.json 칸 · `[seat]` 깨움 줄 · 탭 줄 「Finn n」(= `len(finn)`) · 사이드바 `$step` 글은 바꾸지 않는다 (← 우리 칸)
- 보는 칸 머리 「내 차례 n」의 n은 `len(finn)`이다(탭 줄과 같은 수) (← 테스트 계획)
- 숫자 키는 스레드 id가 `msg_[0-9A-Za-z]{6,64}`일 때만 셸 없이 `plannotator inbox --open <id>`를 부른다(지금 그대로) (← 테스트 계획)
- 화면에 나가는 신호는 색(SGR)과 우리 링크(OSC 8)뿐이다 (← 맥락)
- 파이썬 3.9 호환, 표준 라이브러리만 (← 우리 칸)

## 코드 지도

| 파일 · 함수 | 이번에 하는 일 | 출처 |
|---|---|---|
| `herdr/seat/seat.py` `render_board` | 머리 줄(왼쪽 지휘 · 깨움 · 헛깨움 · 출력, 오른쪽 기준 시각) · 열 맞춘 트랙 표(상태 낱말) · 기다림 줄 · 정리 줄로 다시 쓴다 | 4. 고른 안과 버린 안 |
| `seat.py` `render_panel` | 내 차례 한 목록(급한 순, 종류 · 어디 · 무엇 열, 둘째 줄, 줄 끝 기다린 시간 · 숫자 키) · 최근 일(최신 먼저) · 볼트와 릴리스(0 뺌) · 맨 아래 안내로 다시 쓴다 | 4. 고른 안과 버린 안 |
| `seat.py` 색 입히기 도움 함수 | 굵게 · 흐리게 · 빨강 SGR을 맨글 조각에 입힌다 | 4. 고른 안과 버린 안 |
| `seat.py` `cmd_board` | 시작 때 대체 화면을 켜고, 바퀴마다 커서 맨 위 + 줄마다 그 줄 지우기 + 남은 아래 지우기로 쓰고, 끝날 때 되돌린다. 칸 높이를 넘는 줄은 쓰지 않는다 | 4. 고른 안과 버린 안 |
| `seat.py` `cmd_up` · `UP_*` 상수 | 지휘 칸을 오른쪽 50으로 나눠 상태판, 그 칸을 아래 75로 나눠 보는 칸 | 4. 고른 안과 버린 안 |
| `herdr/seat/test_*.py` | 바뀐 꼴에 맞춰 테스트를 고치고 더한다(검증 세션) | 테스트 계획 |

## 요청 하나 따라가기

- board.json에 finn 두 건(지휘 질문 8일 · mrg 승인 창 3분)이 있다 → `Viewer.reload`가 읽는다 → `render_panel`이 급한 순으로 세운다(승인 창 먼저) → 「  🔴 승인 창  mrg  트랙 머지 확인 창 없애기 … 3분 1」 · 둘째 줄 · 「  질문  지휘  하네스 #108(…) … 8일 2」 · 둘째 줄을 만든다 → row_threads = [mrg 스레드, 지휘 스레드] → `Viewer.frame`이 `safe_term` · `clip_ansi`로 칸 폭에 맞춘다 → 사용자가 2를 누르면 지휘 스레드가 열린다 (← 테스트 계획)

## 테스트 전략

- 코어 그리기(`render_board` · `render_panel`)는 모형을 넣고 줄을 단언하는 단위 테스트다. 색 신호를 지운 맨글로 열 위치 · 순서 · 낱말을 보고, 따로 신호가 든 줄을 본다 (← 테스트 계획)
- 대체 화면(AC-9) · 배치(AC-25) · 보는 칸이 뜨는지는 herdr 시험 세션 테스트다(`*_herdr.py`) (← 테스트 계획)
- 바뀐 꼴을 단언하던 옛 테스트(`test_core_board_render` · `test_board_left` · `test_review_fix` · `test_panel_render` · `test_board_herdr` · `test_board_cleanup_herdr` · `test_panel_app` · `test_up_track_herdr`)는 검증 세션이 테스트 커밋에서 같이 고친다 (← 검증 세션)
- 실제 환경 step: 시험 herdr 세션에서 두 칸을 81×14 · 81×40으로 띄워 읽는다(AC-26) (← 테스트 계획)

## 배포와 롤백

- 배포: PR 머지 → 사용자가 `./sync.sh`로 `~/.config/herdr/seat/seat.py`를 받는다 → 상태판 칸 · 보는 칸을 다시 띄운다(지휘 칸은 그대로) (← 12. 배포와 롤백)
- 롤백: 머지 커밋을 되돌리는 PR → sync → 두 칸 다시 띄우기. board.json 꼴이 그대로라 데이터 옮기기가 없다 (← 12. 배포와 롤백)

## ADR 문턱을 못 넘은 기술 결정

- ADR은 쓰지 않는다. 결정이 모두 한 파일 안 그리기 · 화면 쓰기라 되돌리기 싸다(되돌리기 비싸다 조건 미달) (← 검증 세션)
- `board-alt-screen` 상태판은 대체 화면에서 그린다 — 주체 트랙(하네스 레포 ADR-026) (← 4. 고른 안과 버린 안)
- `layout-right-split` 오른쪽을 위 25 · 아래 75로 나누는 순서 — 주체 사용자(배치) · 트랙(순서) (← 4. 고른 안과 버린 안)
- `kind-order` · `key-thread-rows` · `zero-hide` · `recent-newest` · `footer-when-keys` · `style-after-fit` — 주체 트랙(하네스 레포 ADR-026), 4줄은 설계서 「9. 열린 질문」 아래 (← 9. 열린 질문과 누가 정하나)
