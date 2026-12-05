# Step 7: board-loop-sidebar-cleanup

> 앞 단계 PR. 상태판 루프에 칸 메타데이터 보고 · 지울 worktree 깨우기 · 헛깨움 판정을 더한다.

## 읽어야 할 파일

- CLAUDE.md, docs/seat-view-2026-12-05/{PRD,ARCHITECTURE,ADR}.md — ADR-002 「결정」 cleanup 깨움, PRD 「결정」 idle-wake-metric, ARCHITECTURE 「상태 관리 규약」(깨운 worktree는 `wake.jsonl`로 다시 채움) · 「ADR 문턱을 못 넘은 기술 결정」의 칸 메타데이터 · 헛깨움 창 · 깨우는 줄이 둘일 때
- `herdr/seat/seat.py` — Step 6 `BoardLoop._once` · `Board.prompt_deferred` · `prompt_result` · `input_state` · `_Transcript` · Step 3 `transcript_events` · `wake_verdicts` · Step 5 `gh_scan`
- 테스트: `herdr/seat/test_board_cleanup_herdr.py` · `herdr/seat/test_support.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-2 · AC-7 · AC-11 · AC-12 · AC-27 — 사이드바에 칸마다 단계 · 기다리는 대상이 보이고, 머지된 worktree로 지휘를 한 번 깨우고, 머리 줄이 헛깨움을 센다

## 작업

🔴 파이썬 3.9 호환, 표준 라이브러리만.

1. 칸 메타데이터 — 트랙 칸마다 `pane report-metadata <칸> --source seat --token step=<값> --token waiting=<값> --ttl-ms 60000`
   - `step` = 그 칸의 단계 글(`phase_text`, 없으면 `-`)
   - `waiting` = blocked면 `승인 창`, 열린 질문이 있으면 `답 대기`, 아니면 빈 글
   - 값이 지난 보고와 다르거나 지난 보고 뒤 30초가 지났을 때만 부른다
   - 실패하면 머리 줄 `warnings`에 `사이드바 보고 실패`, 다음 바퀴에 다시
2. 지울 worktree 깨우기
   - 켤 때 `wake.jsonl`에서 `kind == "delivered"` · `wake == "cleanup"` 줄의 `path`를 「깨운 worktree」 집합에 넣는다
   - `gh_scan` 결과 `candidates` 중 집합에 없는 것이 새 후보. 이번 바퀴에 timeout 깨우는 줄(`tick.prompt_line`)이 없을 때만, 새 후보 하나로 `[seat] cleanup <레포>=<경로>`(홈은 `~`) 한 줄을 만든다
   - 넣기 규칙은 timeout과 같다: 지휘가 쉼(idle · done)이고 입력 줄이 비었을 때만 `agent prompt`. 입력 중 · 못 읽음 · working이면 넣지 않고 `wake.jsonl`에 `{"at","kind":"deferred","wake":"cleanup","repo","path","reason"}`(같은 이유가 이어지면 한 번만)
   - 넣었으면 `{"at","kind":"delivered","wake":"cleanup","repo","path","reason":""}`를 쓰고 집합에 더한다. 후보에서 빠졌다가 다시 들어와도 같은 경로면 다시 깨우지 않는다
   - 🔴 머리말 `[seat] timeout `과 timeout 기록 꼴은 바꾸지 않는다
3. 헛깨움 — 지휘 대화 기록(장부의 가장 최근 지휘 시작 줄 세션)을 지금 토큰 세기처럼 이어 읽으며 `transcript_events`를 모은다. 오늘 `wake` 키 없는 delivered 줄의 시각들로 `wake_verdicts`. 대화 기록 파일이 없으면 `readable=False`. 결과를 모형 `wakes`에 넣는다
4. gh 실패 — `gh_scan`이 `ok: False`면 모형 `gh`에 그대로 넣는다(그리기는 Step 2가 한다). 상태판은 죽지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과(herdr · cc · git이 없으면 건너뜀)
- 엣지 5축(`herdr/seat/test_board_cleanup_herdr.py`):
  - 빈 값·경계: `test_오늘_깨움이_없으면_머리_줄이_깨움_0이다`
  - 비정상 입력: `test_지휘_대화_기록이_없으면_판정_못_함으로_센다`
  - 실패 경로: `test_gh가_실패하면_확인_실패와_마지막_성공_시각이_보이고_상태판이_돈다` · `test_지휘가_working이면_cleanup을_넣지_않고_미룸을_남긴다`
  - 상태 전이: `test_새_지울_후보는_한_번만_깨운다_상태판을_다시_켜도` · `test_칸_메타데이터는_값이_같으면_다시_보고하지_않는다`
  - 동시성: 해당 없음: 상태판 하나가 차례로 넣는다. timeout과 cleanup이 같은 바퀴에 있으면 timeout만 넣는다(`test_timeout과_cleanup이_겹치면_timeout을_먼저_넣는다`)
  - 그 밖: `test_칸마다_step과_waiting_토큰을_보고하고_blocked면_승인_창이다` · `test_머리_줄에_깨움_3_헛_1과_판정_못_함_1이_있다`
- 칸 메타데이터 확인은 `pane get <칸>`의 `tokens` 값으로 한다

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. ADR-002 「결정」 cleanup 깨움 · ADR-001 깨우는 줄 계약과 대조한다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)를 읽지 않는다. 손으로 돌려 볼 때도 `SEAT_*`를 임시 경로로 둔다.
- 🔴 worktree · 폴더 · 칸을 지우지 않는다. 사용자 herdr 기본 세션 · 실제 지휘 칸에 명령을 보내지 않는다. 진짜 `gh`를 부르지 않는다.
