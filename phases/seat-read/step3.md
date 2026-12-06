# Step 3: panel-mine-first

## 읽어야 할 파일

- CLAUDE.md, docs/seat-read-2026-12-06/{PRD,ARCHITECTURE}.md — 설계서 `DESIGN-DOC.md` 「10. 상세 설계」 `render_panel` 절과 「8. 상황별 동작」이 이 step의 명세다
- `herdr/seat/seat.py` — 지금 `render_panel`(「오른쪽 칸」 절) · `_panel_head` · `wait_age` · `_plain` · `_fit` · `_short_track` · `_hhmm` · `BAR_STALE_S` · `Viewer.frame` · `Viewer._open` · step 1의 색 입히기 도움 함수
- 테스트(검증 세션이 고침 · 더함): `herdr/seat/test_panel_render.py` · `test_panel_app.py` · `test_view_safety.py`

## 의도

- 채우는 수용 조건: AC-10 ~ AC-24 — 보는 칸 맨 위를 내 차례만 급한 순 한 목록으로, 최근 일은 최신 먼저로, 0인 줄은 빼고, 숫자 키는 줄 오른쪽 끝으로

## 작업

코어 `render_panel(model, width, rows, now) -> Tuple[List[str], List[Optional[str]]]`만 다시 쓴다. 돌려줌 꼴은 그대로다: (줄들, 숫자 키 n마다 스레드 id). `Viewer`는 고치지 않는다.

1. 머리: 굵은 「내 차례 <len(finn)>」, 오른쪽 끝 흐린 「HH:MM 기준」(`at`). `now - at > BAR_STALE_S`면 「상태판 <n>분 전」. `at`이 숫자가 아니면 오른쪽 없음. `inbox.ok`가 거짓이면 다음 줄 「Inbox 없음」. 그다음 빈 줄
2. 내 차례 줄(finn 항목마다 한 줄 + 둘째 줄):
   - 순서: 종류(blocked 0 · question 1 · doc 2 · merge 3) → question은 `since` 오름차순(없으면 뒤) → board.json 순서
   - 종류 낱말: blocked 「🔴 승인 창」(빨강) · question 「질문」 · doc 「설계서」 · merge 「머지」(셋은 굵게). 11칸 열
   - 어디: 트랙이 있으면 `_short_track(track, repo_prefixes)`, 없으면 프로젝트 이름. 열 너비 = 가장 긴 어디 + 2(최소 6)
   - 무엇: 그 항목 `thread`의 스레드 이름(`threads`의 `name`)에서 「<짧은 이름> · 」 앞머리를 뗀 것. 비면 둘째 줄 글을 무엇으로 쓰고 둘째 줄을 뺀다
   - 첫 줄 = 「  」 + 종류 + 어디 + 무엇, 오른쪽 끝 = 기다린 시간(question `wait_age((now - since) // 60)` · blocked `wait_age(minutes)`, 흐리게, 그 밖 없음) + 「 」 + 숫자 키(흐린 숫자 하나, 없으면 빈칸 하나). 숫자 키가 칸 마지막 글자다. 무엇은 남은 칸에 맞춰 `…`로 자른다
   - 둘째 줄(흐리게) = 무엇 열 시작 칸까지 빈칸 + 글: question `prompt` · doc 「<name>」 + (open > 0이면 「 · 정할 것 <open>」) · merge 「<ref> <title>」 · blocked 「트랙 칸에 확인 창이 떠 있다」
   - 숫자 키: `thread`가 글인 줄에 위에서부터 1~9. 그 줄 스레드 id를 row_threads에 차례로 넣는다. 아홉 개를 넘으면 숫자 없음 · row_threads에 넣지 않음
   - 링크: 숫자 키 여부와 상관없이 `thread`가 있고 `inbox.url`이 글이면 첫 줄 전체(맨글을 맞춘 뒤)를 `ESC]8;;<url>#thread=<thread>ESC\` … `ESC]8;;ESC\`로 감싼다(지금 꼴 그대로)
   - 내 차례가 0이면 흐린 「  없음 · 트랙 <n>개는 쓰는 중(위 상태판)」(n = `tracks`의 서로 다른 `track` 수). n이 0이면 「  없음」
   - 레포 머리 줄 · 쓰는 중 트랙 줄 · ❓ 📄 🔀 ⏳ ❗ 표식은 없다
3. 빈 줄 + 굵은 「최근 일」 + 오른쪽 끝 흐린 「오늘 끝난 결정 <decisions> · 머지 <merges>」. `recent`를 뒤집어(최신 먼저) 「  <HH:MM>  <동사><나머지>」 — 시각은 오늘이면 HH:MM, 아니면 MM-DD HH:MM(흐리게), 동사 = 글의 첫 낱말을 6칸으로 채움, 나머지 = 그 뒤 글. `at`이 숫자가 아닌 줄은 건너뛴다
4. 볼트와 릴리스 줄: (vault.ahead가 0이 아니면) 「볼트 push 안 한 커밋 <ahead, None은 ?>」 · (harness.unreleased가 0이 아니면) 「하네스 릴리스 대기 PR <n, None은 ?> · 설치본 <installed, None은 ?>」 · (dotfiles.behind가 1 이상 정수면) 「dotfiles sync 필요 · 새 커밋 <n>」. 줄이 하나라도 있거나 `gh.ok`가 False면: 빈 줄 + 굵은 「볼트와 릴리스」(gh 실패면 뒤에 「  gh 실패(마지막 HH:MM)」) + 줄마다 앞에 「  」
5. 높이: 1 → 2 → 3 → 4 순으로 쌓고 넘치면 뒤부터 자른다. row_threads가 비지 않았으면 rows - 1줄까지만 쓰고(모자라면 빈 줄로 채우고) rows번째 줄에 흐린 「숫자 키 = 그 줄의 Inbox 스레드 열기」. row_threads가 비면 안내 줄 없이 rows 이하
- 🔴 바깥 글(스레드 이름 · prompt · PR title · recent text · 프로젝트 이름)은 지금처럼 `_plain`을 지난다. 우리가 감싼 OSC 8과 색 신호만 남는다
- 🔴 `bar_text`(탭 줄 「Finn n」)와 board.json 꼴은 바꾸지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_panel_render.py`):
  - 빈 값·경계: `test_내_차례가_없으면_없음과_쓰는_중_트랙_수다` · `test_너비_81칸과_40칸에서_어느_줄도_넘지_않는다` · `test_0인_줄과_빈_묶음은_빼고_못_읽은_값은_물음표다`
  - 비정상 입력: `test_바깥_글의_제어_신호는_지우고_우리_링크만_남는다`
  - 실패 경로: `test_Inbox_없음_gh_실패를_보인다` · `test_스레드_없는_줄은_숫자_키가_없고_다음_줄이_숫자를_받는다`
  - 상태 전이: `test_내_차례는_승인_창_질문_설계서_머지_순이고_질문은_오래된_것_먼저다` · `test_칸이_낮으면_내_차례를_남기고_뒤부터_자르며_안내는_맨_아래다`
  - 동시성: 해당 없음: 순수 그리기
  - 그 밖: `test_줄은_종류_어디_무엇_열이_맞고_둘째_줄이_무엇_열에_있다` · `test_줄_끝에_기다린_시간과_숫자_키가_있다` · `test_숫자_키는_아홉까지다` · `test_장식_이모지가_없고_빨강_점은_승인_창에만_있다` · `test_최근_일은_최신_먼저고_동사_뒤_열이_맞다` · `test_머리는_굵게_둘째_줄과_숫자_키는_흐리게_승인_창은_빨강이다` · `test_머리_숫자는_finn_수이고_탭_줄과_같다` · `test_스레드_링크는_자른_뒤_감싼다` · test_panel_app의 숫자 키 · 화면 테스트

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-read-2026-12-06/ARCHITECTURE.md` 「경계 · 의존 방향」 · 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-read/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
