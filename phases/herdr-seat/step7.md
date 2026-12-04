# Step 7: demo-measure

## 읽어야 할 파일

- CLAUDE.md, docs/herdr-seat-2026-12-04/{PRD,ARCHITECTURE,ADR}.md — 특히 PRD 「수용 조건」 AC-7 · AC-8 · AC-9와 「사람이 볼 것」, ARCHITECTURE 「테스트 전략」 마지막 줄
- `herdr/seat/seat.py`

## 의도

- 채우는 수용 조건: AC-7 · AC-8 · AC-9의 실제 화면 증거와 가정 「2초마다 읽는 비용」 측정 — 진짜 Claude 칸 하나와 가짜 지휘 칸으로 이름 붙인 세션에서 끝까지 보인다. 사람이 볼 것(👤) 셋의 재료를 만든다

## 작업

검증 세션이 직접 한다(`kind: "measure"` — 레포 코드를 바꾸지 않는다). 결과는 이 step의 `summary`에 명령(백틱)과 결과로 남긴다.

1. 임시 폴더에 원격 없는 git 레포를 만든다. 가짜 지휘용 바이너리(이름 `claude`, 받은 줄을 파일에 적음)를 빌드해 둔다
2. 이름 붙인 세션 `seat-demo`를 띄운다. 세션 설정은 레포 `herdr/config.toml` 그대로(진짜 Claude 칸은 로그인 셸이 필요하다)
3. `seat.py up --session seat-demo --timeout-min <짧게>`로 지휘 자리를 만든다. 지휘 칸에는 가짜 지휘를 띄운다(방법은 그때 가장 단순한 것: 예 — 지휘 칸에서 가짜 바이너리를 직접 실행하고 `herdr agent rename`으로 이름 `conductor`)
4. `seat.py track demo --role verify --session seat-demo --cwd <임시 레포> -- --model haiku`로 진짜 Claude 칸 하나를 띄운다(신뢰 값 미리 쓰기가 실제 `~/.claude.json`에 한 번 일어난다 — 승인된 예외)
5. 상태판 칸 글(`herdr --session seat-demo pane read <상태판 칸>`)로 그 칸의 이름 · 상태 · 몇 분째가 보이는 것을 남긴다
6. 그 Claude에 질문 창(AskUserQuestion)을 띄우는 프롬프트를 넣어 blocked로 만든다 → OS 알림 + 소리가 난다(`SEAT_NOTIFY_LOG` 없이, 진짜로)
7. 시간 초과를 기다려 가짜 지휘 칸이 받은 줄 파일에 `[seat] timeout demo-verify=blocked/…` 한 줄이 들어가고 `wake.jsonl`에 delivered가 남는 것을 남긴다
8. 상태판 프로세스 CPU 시간을 `ps -o time= -p <pid>`로 시작과 10분 뒤 두 번 잰다(가정 「2초마다 읽는 비용」의 첫 측정)
9. 화면: 가능하면 Ghostty 창에 `herdr session attach seat-demo`를 띄워 `screencapture`로 상태판 화면을 찍어 스크래치 폴더에 둔다. 화면 기록 권한 창이 뜨면 찍지 않고 5 · 7의 글 증거로 대신한다(사람이 못 보는 권한 창에서 멈추지 않는다)
10. Claude를 끝내고 세션을 멈추고 지운다. 임시 레포의 신뢰 항목은 그대로 둔다(지우면 `~/.claude.json`을 한 번 더 고치게 된다)

- 진짜 Claude는 haiku로 한 번만 띄운다(미리 승인된 3회 중 설계 실측에 1회 씀, 이 step 1회)
- (지휘 조건, 2026-12-04) 미리 승인된 범위(haiku · 3회까지 · 원격 없는 임시 레포) 안에서만 한다. 쓴 횟수와 비용(대화 기록의 토큰으로 계산, 계산 근거 포함)을 PR 본문에 적는다

## Acceptance Criteria

- 5 · 7의 글 증거와 8의 숫자가 `summary`에 있다
- 6의 OS 알림 · 소리는 사람이 화면으로 본다(👤) — 검증 세션은 상태판이 알림을 냈다는 기록만 남긴다
- `verify.test` 통과(레포 코드를 바꾸지 않았으므로 그대로)

## 검증 절차

1. 위 작업 1~10을 실제로 돌리고 출력을 남긴다.
2. 사용자 herdr 기본 세션에 명령을 하나도 보내지 않았는지 명령 기록으로 확인한다.
3. 결과를 `phases/herdr-seat/index.json`의 이 step `summary`에 적는다.

## 금지사항

- 레포 코드 수정 금지(측정 전용).
- 🔴 사용자 herdr 기본 세션에 명령을 보내지 않는다. `--session seat-demo`만 쓴다.
- `~/.claude.json`은 4의 신뢰 값 쓰기(승인된 예외) 말고 고치지 않는다.
