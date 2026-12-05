# Step 15: review-fix-cleanup

> 앞 단계 PR 리뷰 1회차 수정 step. 번호는 뒤 단계 step(11~14) 번호를 그대로 두려고 15로 붙였고, 앞 PR에 들어간다. 새 맥락 리뷰가 찾은 실제 환경 실패 셋을 고친다.

## 읽어야 할 파일

- CLAUDE.md, docs/seat-view-2026-12-05/{ARCHITECTURE,DESIGN-DOC}.md — ARCHITECTURE 「불변 규칙」 지울 후보 줄, 설계서 「8. 상황별 동작」 지울 후보 줄
- `herdr/seat/seat.py` — `cleanup_candidates` · `gh_scan` · `_run` · `BoardLoop._wake_cleanup` · `parse_phase`
- 테스트: `herdr/seat/test_cleanup_scan.py` · `herdr/seat/test_board_cleanup_herdr.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-10 · AC-11 보강 — 아직 일하는 worktree나 스캔 뒤 바뀐 worktree로 지휘를 깨우지 않는다. AC-5 보강 — 바깥 명령 출력이 이상해도 상태판이 돈다
- 왜: 이 트랙처럼 phase 하나를 PR 둘로 나눠 내면 앞 PR이 머지되는 순간 조건 넷이 다 맞아, 지휘가 아직 도는 트랙의 칸을 닫고 worktree를 지우라는 줄을 받는다(리뷰 재현 · 검증 세션 재실행 확인)

## 작업

🔴 파이썬 3.9 호환, 표준 라이브러리만.

1. 지울 후보 조건 하나 더: worktree 안 `phases/*/index.json` 중 하나라도 끝나지 않았으면(`parse_phase`의 `complete`가 거짓) 또는 읽지 못하면(`parse_phase`가 None) 후보가 아니다. `index.json`이 없으면 이 조건은 통과다
   - 파일 읽기는 `gh_scan`(셸)이 하고, `cleanup_candidates`(코어)는 `dirty`처럼 경로 집합을 인자로 받는다
2. 넣기 직전 다시 보기: `_wake_cleanup`이 `agent prompt`를 부르기 직전에 그 경로의 `git status --porcelain`이 비었고 `git rev-parse HEAD`가 스캔 때 HEAD와 같을 때만 넣는다
   - 후보에 `head`를 같이 담는다
   - 다르거나 git이 실패하면 넣지 않고 `{"at","kind":"deferred","wake":"cleanup","repo","path","reason":"worktree changed"}`(같은 이유가 이어지면 한 번만). 깨운 집합에 넣지 않는다(다시 깨끗해지면 깨운다)
   - 지휘 쉼 · 입력 줄 판정 뒤, 넣기 바로 앞에 본다
3. 바깥 명령 출력 읽기: `_run`이 출력을 UTF-8로 읽다 못 읽는 바이트는 바꿈 글자로 둔다(`errors="replace"`). `ps` 줄 하나 때문에 바퀴가 오류로 끝나지 않는다
4. `git status`는 `git --no-optional-locks -C <경로> status --porcelain`으로 부른다(스캔 · 다시 보기 둘 다). 트랙의 `git commit`과 `index.lock`을 다투지 않는다
- 🔴 머리말 `[seat] cleanup ` · 기록 꼴(위 reason 하나 더함 밖)은 바꾸지 않는다. 스크립트는 여전히 아무것도 지우지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과(herdr · cc · git이 없으면 건너뜀)
- 엣지 5축:
  - 빈 값·경계: `test_모든_phase가_끝난_worktree는_지울_후보다` (`test_cleanup_scan.py`)
  - 비정상 입력: `test_깨진_index_json이_있는_worktree도_지울_후보가_아니다` · `test_ps_출력에_UTF8이_아닌_바이트가_있어도_검사_수를_센다` (`test_cleanup_scan.py`)
  - 실패 경로: 해당 없음: git이 실패하면 넣지 않는 길은 코드 리뷰로 본다
  - 상태 전이: `test_스캔_뒤_바뀐_worktree면_cleanup을_넣지_않고_미룸을_남긴다` (`test_board_cleanup_herdr.py`)
  - 동시성: `test_git_status는_index_lock을_잡지_않는다` (`test_cleanup_scan.py`)
  - 그 밖: `test_끝나지_않은_phase가_있는_worktree는_지울_후보가_아니다` (`test_cleanup_scan.py`)

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. 리뷰 재현 셋(phase 미완 · 스캔 뒤 바뀜 · ps 바이트)을 검증 세션이 다시 돌려 깨우지 않음 · 오류 없음을 본다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)를 읽지 않는다.
- 🔴 사용자 herdr 기본 세션 · 실제 지휘 · 상태판 칸에 명령을 보내지 않는다. 진짜 gh를 사용자 레포에 부르지 않는다.
