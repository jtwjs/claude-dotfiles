# Step 12: real-env

## 읽어야 할 파일

- CLAUDE.md, docs/seat-panel-2026-12-06/{PRD,ARCHITECTURE,ADR}.md (ADR-003) — 「사람이 볼 것」 · 설계서 「12. 배포와 롤백」

## 의도

- 실제 환경 step(`kind: "measure"`): 진짜 Inbox 자료(읽기만) · 진짜 board 기록으로 상태판과 오른쪽 칸을 pty에 띄워 화면 출력으로 본다. 리뷰 전에 실제 환경에서 깨지는 것을 찾는다

## 작업

검증 세션이 돈다(구현 세션에 넘기지 않는다).

1. 이 worktree의 `seat.py board`를 진짜 herdr가 아닌 시험 상태 폴더(`SEAT_STATE_DIR`)에 진짜 장부 사본 · 진짜 Inbox 폴더(`SEAT_INBOX_DIR` 없이, 읽기만) · 진짜 지휘 설정으로 한 바퀴 돌려 board.json과 왼쪽 상태판 글을 남긴다(herdr 칸은 시험 세션)
2. 그 board.json으로 `seat.py view`를 pty(가로 81 · 세로 40, 가로 40 · 세로 20)에 띄워 화면 글을 남긴다. ❓ 수를 Inbox 자료의 열린 질문 수와 대조한다
3. 숫자 키는 가짜 plannotator로 인자만 확인한다(진짜 브라우저를 열지 않는다)
4. 시험 herdr 세션에서 옛 배치(오른쪽 위 상태판 · 아래 보는 칸)를 만들고 `herdr pane move` · `pane resize`로 새 배치로 옮기는 명령을 찾아 PR 본문에 싣는다
5. 왼쪽 상태판 · 오른쪽 칸 화면 출력을 리뷰 전에 지휘에 먼저 보낸다(지휘 요청 2026-12-06: 사용자가 고른 그림과 대조, 어긋나면 PR 전에 고친다)
- 결과(실행한 명령과 출력 요지)를 summary에 남긴다. 🔴 Inbox 자료에 쓰지 않는다. Inbox 질문 원문을 커밋하지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 실제 환경 step이라 테스트 대신 실행 명령과 출력을 summary에 남긴다

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-panel-2026-12-06/ARCHITECTURE.md` 「경계 · 의존 방향」 · 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-panel/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · ADR 본문 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
