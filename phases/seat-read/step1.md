# Step 1: board-render

## 읽어야 할 파일

- CLAUDE.md, docs/seat-read-2026-12-06/{PRD,ARCHITECTURE}.md — 설계서 `DESIGN-DOC.md` 「10. 상세 설계」의 「색 입히기」 · `render_board` · `board_frame` 절이 이 step의 명세다
- `herdr/seat/seat.py` — 지금 `render_board`(「새 상태판」 절) · `_fold` · `_fit` · `_pad` · `display_width` · `_short_track` · `_hhmm` · `_plain` · `_CONDUCTOR_WORD` · `_ROLE_LABEL` · `fmt_tokens` · `_view_draw`(줄마다 쓰는 꼴의 예)
- 테스트(검증 세션이 고침 · 더함, 구현은 고치지 않는다): `herdr/seat/test_core_board_render.py` · `test_board_left.py` · `test_review_fix.py` · `test_board_herdr.py` · `test_board_cleanup_herdr.py`

## 의도

- 채우는 수용 조건: AC-1 · AC-2 · AC-3 · AC-4 · AC-5 · AC-6 · AC-7 · AC-8 · AC-9(코어 `board_frame` 부분) — 상태판을 열 맞춘 표 · 낱말 상태로 다시 그리고, 화면 지우기 없는 화면 글을 만든다

## 작업

코어(입출력 없음)만 바꾼다. `cmd_board`는 step 2 몫이라 건드리지 않는다.

1. 색 입히기 도움 함수(이름 자유): 글 조각을 `ESC[<코드>m<글>ESC[0m`으로 감싼다. 코드는 굵게 `1` · 흐리게 `2` · 빨강 `31` 넷 밖을 쓰지 않는다(`0`은 끝맺음). 맨글을 칸 폭에 맞춘 뒤에 입힌다 — `_fit`은 신호 글자도 너비로 센다
2. `render_board(model: dict, width: int) -> str` 다시 쓰기. 줄마다 `\n`, 끝에 `\n`. 맨글(신호를 지운 글) 기준:
   - 머리: 조각 「지휘 <상태말>」 · 「깨움 <today>」 · 「헛깨움 <idle>」 · 「출력 <fmt_tokens(output_today)>」 · (unknown > 0이면) 「판정 못 함 <n>」 · 경고들을 「 · 」로 잇고 `_fold`로 접는다. 상태말은 `_CONDUCTOR_WORD` 그대로, 지휘가 없으면 「없음」. 첫 줄 오른쪽 끝에 「HH:MM 기준」(`at`)을 붙여 첫 줄 맨글 너비가 정확히 width가 되게 한다(들어가지 않거나 `at`이 None이면 뺀다). 「지휘」는 굵게, 「HH:MM 기준」은 흐리게
   - 빈 줄 하나
   - 트랙이 있으면 흐린 열 머리 「트랙 · 칸 · 상태 · 단계 · 머문 시간」(각 열 너비로 채움). 트랙이 없으면 열 머리 대신 「열린 트랙 없음」
   - 트랙 줄(트랙마다, 같은 트랙의 검증 · 구현은 따로): 짧은 이름(`_short_track(track, repo_prefixes)`, `_plain`) · 칸(`_ROLE_LABEL`, 없으면 「-」) · 상태말 · 단계(`phase`, `_plain`, 없으면 「-」) · 「<minutes>분」
     - 상태말: state blocked 「🔴 승인 창」(빨강) → waiting 참 「답 대기」 → working 「쓰는 중」 → idle · done 「쉼」 → 그 밖 「?」. ▶ · ✓ · ! · · 기호는 쓰지 않는다
     - 열 너비: 이름 = max(가장 긴 이름, 4) + 2 · 칸 6 · 상태 11 · 단계 = 가장 긴 단계 + 2 · 머문 시간은 끝(열 머리 「머문 시간」 9칸). 줄이 width를 넘으면 단계 열을 줄이고 단계 글을 `…`로 자른다. 머문 시간은 늘 남는다. 열 머리 「칸 · 상태 · 단계 · 머문」의 시작 칸 위치와 트랙 줄의 같은 열 시작 칸 위치가 같다
   - 같은 트랙 마지막 줄 아래 「   ⏸ <사유>」(지금 코드 그대로, 사유는 처음 나온 순 한 번씩)
   - 정리 줄: cleanup이 None이면 「정리 지휘 설정 없음」, 아니면 「정리 지울 worktree <n, 0이면 없음> · 검사 도는 중 <a> (상한 <b>)」
   - 모든 줄의 맨글 너비 ≤ width
3. 새 코어 `board_frame(text: str, rows: int) -> str`: 줄 i(1부터)마다 `ESC[<i>;1H ESC[2K <줄> ESC[0m`, rows를 넘는 줄은 빼고, 끝에 `ESC[<쓴 줄 수 + 1>;1H ESC[J`. 끝의 빈 줄(`text` 끝 `\n` 뒤)은 줄로 세지 않는다. 빈 글이면 `ESC[1;1H ESC[J`만. `ESC[2J` · `ESC[3J`는 쓰지 않는다
- 🔴 바깥 글(단계 · 사유 · 경고)은 지금처럼 `_plain`을 지난다
- 🔴 board.json 꼴 · `BoardLoop` · 사이드바 `sidebar_step` 글은 바꾸지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_core_board_render.py` 등):
  - 빈 값·경계: `test_열린_트랙이_없으면_열린_트랙_없음_한_줄이다` · `test_너비_40칸과_80칸에서_어느_줄도_넘지_않는다`
  - 비정상 입력: `test_모르는_상태와_칸은_물음표와_대시다` · `test_왼쪽_상태판의_사유와_단계_글도_제어_신호를_거른다`(test_review_fix, 그대로)
  - 실패 경로: `test_지휘_설정이_없으면_정리_줄이_설정_없음이다` · `test_기준_시각이_없으면_머리_오른쪽을_뺀다`
  - 상태 전이: `test_상태마다_상태말이_다르고_기호가_없다` · `test_답_대기는_상태_열에_쓰고_단계는_그대로다`
  - 동시성: 해당 없음: 순수 그리기
  - 그 밖: `test_머리_줄_왼쪽에_지휘_깨움_헛깨움_출력_오른쪽_끝에_기준_시각` · `test_트랙_표_열이_이름_길이와_상관없이_맞는다` · `test_정리_줄에_지울_worktree와_검사_도는_중_상한이_있다` · `test_머리는_굵게_열_머리와_시각은_흐리게_승인_창은_빨강이다` · `test_상태판_화면_글은_화면_지우기_없이_줄마다_쓰고_칸_높이에서_자른다` · test_board_left 셋 · test_board_herdr · test_board_cleanup_herdr의 머리 줄 · 트랙 줄 테스트

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-read-2026-12-06/ARCHITECTURE.md` 「경계 · 의존 방향」 · 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-read/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
