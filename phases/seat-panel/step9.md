# Step 9: panel-render

## 읽어야 할 파일

- CLAUDE.md, docs/seat-panel-2026-12-06/{PRD,ARCHITECTURE,ADR}.md (ADR-003) — 설계서 「3. 전체 구조」 오른쪽 칸 그림, 「8. 상황별 동작」, 「10. 상세 설계」 `render_panel` · `board.json`
- `herdr/seat/seat.py` — `render_board` · `_fit` · `_pad` · `display_width` · `_short_track` · `_hhmm` · `bar_text`
- 옛 테스트: `test_bar.py`
- 새 테스트: `herdr/seat/test_panel_render.py`

## 의도

- 채우는 수용 조건: AC-17 · AC-22 · AC-23 · AC-24 · AC-25 · AC-26 · AC-27 · AC-30 · AC-32 · AC-33 — 오른쪽 칸을 사용자가 고른 그림 꼴로

## 작업

코어 `render_panel(model: dict, width: int, rows: int, now: float) -> Tuple[List[str], List[Optional[str]]]` — (줄들, 번호 [n]마다 스레드 id 또는 None. 첫 칸이 [1]). 줄 수는 rows 이하.

1. 머리: `Finn 차례 N` 왼쪽, 오른쪽 `↻ HH:MM`(model `at`). N = `len(finn)`. `at`이 10초 넘게 낡았으면 오른쪽은 `상태판 n분 전`. 경고는 그리지 않는다(왼쪽 상태판 몫). `inbox.ok`가 거짓이면 머리 다음 줄 `Inbox 없음`
2. 프로젝트 묶음: `projects` 순서마다 머리 줄 `─ <이름> ` + `─` 채움 + 오른쪽 ` ❓<n> 📄<n> 🔀<n> ─`(그 프로젝트 finn 항목 kind별 수). 그 프로젝트에 트랙 줄도 스레드 줄도 없으면 오른쪽은 ` 없음 ────`. 마지막에 finn 항목이 있는 `"지휘"` 프로젝트가 있으면 같은 꼴로 `지휘`
3. 줄(묶음 안): 먼저 트랙(`tracks`에서 `project`가 같은 것, 같은 `track`은 한 줄로, 처음 나온 순서), 다음 못 이은 스레드(`threads` 중 그 프로젝트이고 `track`이 None이고 finn 항목이 있는 것, `last_at` 순)
   - 첫 줄: ` [n] <짧은 이름> <주제>` — 짧은 이름 = `_short_track(track, repo_prefixes)`, 주제 = 그 트랙 `thread`의 스레드 name에서 `<짧은 이름> · ` 머리를 뗀 것(스레드가 없으면 빈 글). 못 이은 스레드 줄은 ` [n] <스레드 name>`. 표식 글은 첫 줄 뒤(칸이 좁으면 다음 줄 들여쓰기)
   - 표식(그 트랙 · 스레드의 finn 항목): `❓ <첫 질문 prompt> · <now - since 분>분`(질문이 둘 이상이면 ` 외 <k>`), `📄 <name>` + (open > 0이면 ` · 정할 것 <open>`), `🔀 <ref> <title>` PR마다, `❗ 승인 창 · <minutes>분`. 줄마다 하나, 첫 표식은 첫 줄에 붙이고 나머지는 같은 들여쓰기로 아랫줄
   - 표식이 없으면 `⏳ <step>` + (blocked가 있으면 ` · <첫 사유>`). step이 비었으면 `⏳ 설계 중`
   - 스레드 id가 있고 `inbox.url`이 문자열이면, 첫 줄 글을 먼저 `_fit`로 칸 너비에 맞춘 뒤 `ESC]8;;<url>#thread=<id>ESC\` … `ESC]8;;ESC\`로 감싼다. url이 없으면 감싸지 않는다
4. `오늘 끝난 결정 <decisions> · 머지 <merges>`, 다음 줄 `숫자 키 = 그 트랙 스레드를 브라우저로 열기`
5. `볼트와 릴리스` 머리 다음: `볼트 push 안 한 커밋 <ahead>` · `하네스 릴리스 대기 PR <unreleased> · 설치본 <installed>` · (behind > 0일 때만) `dotfiles sync 필요 · 새 커밋 <behind>`. None은 `?`. `gh.ok`가 거짓이면 머리 옆 `gh 실패(마지막 HH:MM)`
6. `최근 일` 머리 다음: `recent`마다 ` HH:MM <text>`(오늘이 아니면 `MM-DD HH:MM`)
7. 칸 높이: 1~4(Finn 차례 · 오늘 끝난 결정)를 먼저, 다음 볼트와 릴리스, 마지막 최근 일. rows를 넘으면 뒤(최근 일 → 볼트와 릴리스)부터 자른다. Finn 차례도 넘치면 rows에서 끊는다
8. `bar_text`는 그대로 `len(finn)`을 쓴다(머리 N과 같다)
- 🔴 바깥 글(스레드 name · prompt · PR title · recent text)은 `safe_term`을 지난 뒤 남은 ESC 신호를 지운 글로 쓴다. OSC 8은 우리가 감싼 것만 남는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_panel_render.py`):
  - 빈 값·경계: `test_레포_넷이_설정_순서로_보이고_일_없는_레포는_없음이다`
  - 비정상 입력: `test_바깥_글의_제어_신호는_지우고_우리_링크만_남는다`
  - 실패 경로: `test_Inbox_없음_gh_실패_못_읽은_값은_물음표다`
  - 상태 전이: `test_트랙_줄에_표식이_있고_없으면_쓰는_중이다` · `test_못_이은_스레드와_지휘_줄이_번호와_함께_있다`
  - 동시성: 해당 없음: 순수 그리기
  - 그 밖: `test_머리_숫자는_finn_수이고_탭_줄과_같다` · `test_스레드_링크는_자른_뒤_감싼다` · `test_칸이_낮으면_최근_일부터_잘린다`

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-panel-2026-12-06/ARCHITECTURE.md` 「경계 · 의존 방향」 · 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-panel/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · ADR 본문 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
