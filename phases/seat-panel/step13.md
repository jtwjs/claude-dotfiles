# Step 13: review-fix-age-release

## 읽어야 할 파일

- CLAUDE.md, docs/seat-panel-2026-12-06/DESIGN-DOC.md 「트랙이 정한 것」 `release-read` 고침 · `wait-age`
- `herdr/seat/seat.py` — `render_panel`의 ❓ · ❗ 표식 · `count_newer` · `gh_scan`의 하네스 칸 · `_commit_shas`
- 바뀐 테스트: `herdr/seat/test_panel_render.py` · `herdr/seat/test_gh_extras.py` · `herdr/seat/test_support.py`(가짜 gh 커밋 목록에 parents)

## 의도

- 실제 환경 실측(step 12) 뒤 지휘 결정 둘(2026-12-06, 주체 지휘)
- 오래 기다린 시간: 「11308분」 → 「7일」
- 하네스 릴리스 대기: 커밋 수 31 → PR 머지 수 5(머지 커밋 PR 하나가 커밋 26개를 데려옴)

## 작업

1. 코어 `wait_age(minutes) -> str`: 60 미만 「n분」 · 1440 미만 「n시간」(버림) · 그 이상 「n일」(버림). 음수 · 숫자 아님은 「0분」. `render_panel`의 ❓(질문 since부터) · ❗(minutes) 표식이 쓴다. 다른 분 글(최근 일 · 왼쪽 상태판 · 「상태판 n분 전」)은 그대로
2. 코어 `count_first_parent(commits, sha) -> Optional[int]`: commits는 gh api 커밋 목록(최신부터, 항목마다 `sha` · `parents: [{sha}]`). 첫 항목에서 `parents[0].sha`를 따라가며 sha에 닿기까지 걸음 수. sha가 None · 목록이 비었음 · 따라가다 목록 밖으로 나감 · 꼴이 틀림이면 None. 첫 항목이 sha면 0
3. `gh_scan` 하네스 칸: `{"unreleased": count_first_parent(커밋 목록, 릴리스 sha)}`. gh 호출(인자 · 횟수)은 그대로. dotfiles 칸은 「새 커밋」이라 `count_newer` 그대로
- 🔴 파이썬 3.9 호환, 표준 라이브러리만

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축:
  - 빈 값·경계: `test_기다린_시간은_60분_하루를_경계로_분_시간_일이다`(test_panel_render.py)
  - 비정상 입력: `test_first_parent_길이_끊기거나_꼴이_틀리면_None이다`(test_gh_extras.py)
  - 실패 경로: 해당 없음: gh 실패 처리는 그대로(기존 테스트)
  - 상태 전이: `test_릴리스_대기는_머지_커밋_PR을_하나로_센다`(test_gh_extras.py)
  - 동시성: 해당 없음

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 결과는 검증 세션이 `phases/seat-panel/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다.
