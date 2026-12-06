# Step 8: gh-extras

## 읽어야 할 파일

- CLAUDE.md, docs/seat-panel-2026-12-06/{PRD,ARCHITECTURE,ADR}.md (ADR-003) — 설계서 「10. 상세 설계」 `gh_scan` · `recent_lines` · `count_newer`, 「9.」 「트랙이 정한 것」 `recent-sources` · `release-read`
- `herdr/seat/seat.py` — `gh_scan` · `_gh_json` · `_run` · `BoardLoop._gh_poll` · `_once` · `open_tracks` · `_json_lines` · `_short_track` · `fmt_elapsed`
- 옛 테스트: `test_cleanup_scan.py`(열린 PR 목록 단언을 머지 목록으로) · `test_support.py`(`FakeGh`)
- 새 테스트: `herdr/seat/test_gh_extras.py`

## 의도

- 채우는 수용 조건: AC-31 · AC-32(자료) · AC-25(머지 수) — 최근 일 · 볼트와 릴리스 재료

## 작업

1. 코어 `count_newer(shas: List[str], sha: Optional[str]) -> Optional[int]`: 최신부터 늘어선 sha 목록에서 sha(앞부분 일치 아님, 같음)의 자리. 없거나 sha가 None이면 None
2. 코어 `recent_lines(wakes, ledger, merged, prefixes, n=6) -> List[dict]` — 인자는 읽은 dict 목록(`_json_lines` 결과). `{"at": epoch, "text": str}`를 시각 순(오래된 것 → 새것, 같은 시각은 들어온 순) 마지막 n개. 시각(`at` · `started_at` · `closed_at` · `merged_at`)이 없거나 못 읽는 줄, entries가 목록이 아닌 줄은 건너뛴다
   - wakes(`wake.jsonl` 줄): `kind == "delivered"`만. `wake` 키가 없으면 entries마다 `깨움 <짧은 트랙> <역할> <state> <minutes>분`(칸 이름 `<트랙>-verify|impl`에서 역할을 뗀다, 역할 글은 검증 · 구현), `wake == "cleanup"`이면 `정리 깨움 <repo> <path 폴더 이름>`
   - ledger(`tracks.jsonl` 줄): `start`(role verify · impl만) → `시작 <짧은 트랙> <역할>` at=`started_at`, `close` → `닫힘 <짧은 이름> <역할> <fmt_elapsed(elapsed_s)>` at=`closed_at`(이름에서 트랙 · 역할을 가른다)
   - merged: `[{"repo", "number", "title", "merged_at": epoch}]` → `머지 <repo>#<number> <title>`
3. `gh_scan(conf, prev, now)`: 레포마다 `gh pr list --state open …`을 빼고(돌려줌의 `prs` 칸도 뺀다) `gh pr list --state merged --limit 10 --json number,title,mergedAt`를 부른다. 돌려줌 = `ok` · `last_ok` · `candidates` · 아래 넷:
   - `"merged"`: 위 꼴(모든 레포, `merged_at` 큰 순)
   - `"harness"`: 폴더 이름이 `claude-harness`인 레포에서(cwd) `gh api 'repos/{owner}/{repo}/commits?path=plugins/claude-harness/.claude-plugin/plugin.json&per_page=1'`의 첫 sha와 `gh api 'repos/{owner}/{repo}/commits?per_page=100'`의 sha 목록으로 `{"unreleased": count_newer(...)}`. 레포가 없거나 실패면 None 값
   - `"dotfiles"`: 폴더 이름이 `claude-dotfiles`인 레포에서 `gh api 'repos/{owner}/{repo}/commits?per_page=100'`와 `git -C <레포> rev-parse HEAD`로 `{"behind": count_newer(...)}`
   - `"vault"`: `conf["vault"]`가 있으면 `git -C <vault> rev-list --count @{u}..HEAD` 정수, 실패면 None → `{"ahead": …}`
   - gh 실패 처리(`ok` 거짓 · 지난 값 유지)는 지금과 같다. 지난 값이 없으면 merged `[]`, 나머지는 None 값(`{"unreleased": None}` 꼴)
   - `_once`의 board.json `finn`에서 gh 열린 PR 항목을 넣던 코드를 지운다
4. 셸 `harness_installed() -> Optional[str]`: 환경 변수 `SEAT_PLUGINS_JSON` 또는 `~/.claude/plugins/installed_plugins.json`의 `plugins["claude-harness@jtwjs-plugins"][0]["version"]`. 못 읽으면 None
5. `_once`의 board.json: `recent` = `recent_lines(wake.jsonl 줄, 장부 줄, gh merged, prefixes)`, `done_today.merges` = merged 중 오늘(로컬 자정 뒤) 수, `vault` · `harness`(`{"unreleased", "installed": harness_installed()}`) · `dotfiles`는 gh 결과(아직 없으면 값 None)
- 🔴 사용자 레포에 `git fetch` 등 쓰는 명령을 부르지 않는다. gh는 셸 없이 인자 목록으로 부른다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_gh_extras.py`):
  - 빈 값·경계: `test_기록이_없으면_최근_일이_비고_sha가_목록에_없으면_None이다`
  - 비정상 입력: `test_깨진_기록_줄은_건너뛴다`
  - 실패 경로: `test_gh가_실패하면_지난_값을_두고_ok_거짓이다`
  - 상태 전이: `test_머지_목록_하네스_릴리스_dotfiles_볼트를_읽는다` · `test_최근_일은_깨움_시작_닫힘_머지를_시각_순_마지막_6개로_낸다`
  - 동시성: 해당 없음: gh 조회는 지금처럼 뒤 스레드 하나
  - 그 밖: `test_설치본은_플러그인_목록의_첫_항목_버전이다` · `test_board_inbox_herdr.py`의 `test_board_json에_최근_일과_볼트_릴리스_칸이_있다`(board.json 칸)

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-panel-2026-12-06/ARCHITECTURE.md` 「경계 · 의존 방향」 · 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-panel/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · ADR 본문 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
