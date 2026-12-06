# Step 5: thread-link

## 읽어야 할 파일

- CLAUDE.md, docs/seat-panel-2026-12-06/{PRD,ARCHITECTURE,ADR}.md (ADR-003) — 설계서 「4. 고른 안과 버린 안」 `thread-track-link`, 「8. 상황별 동작」 스레드 줄
- `herdr/seat/seat.py` — `_short_track` · step 4 `inbox_project` 결과 꼴
- 새 테스트: `herdr/seat/test_thread_link.py`

## 의도

- 채우는 수용 조건: AC-13 · AC-14 · AC-15 · AC-16 — 트랙 하나 = Inbox 스레드 하나(ADR-003 결정할 것 4)

## 작업

1. 코어 `link_threads(projects: List[dict], tracks: List[dict]) -> Dict[str, str]` — 스레드 id → 트랙 이름(전체 이름, 예 `demo-alpha`)
   - projects: `[{"project": {"name", "root"} | None, "threads": [thread…]}]`(step 4 꼴). tracks: `[{"track": "demo-alpha", "short": "alpha", "repo": "/…/demo", "worktree": "/…/demo-alpha", "branch": "feature/alpha" | None}]`
   - 경로 비교는 끝 `/`를 뗀 문자열로 한다(실제 경로로 푸는 일은 부르는 쪽)
   - 프로젝트 root == 트랙 repo인 트랙만 후보다. project가 None이면 잇지 않는다
   - 스레드마다 후보 트랙을 이 순서로 본다: ① name이 `<short> · `로 시작 ② pulls 중 `head == branch`(branch가 None이면 안 맞음) ③ paths 중 `worktree`와 같거나 `worktree + "/"`로 시작. 단계마다 tracks 순서의 첫 트랙
2. 코어 `track_short(track: str, prefixes) -> str` = `_short_track`(이름만 공개, 같은 함수여도 된다)

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_thread_link.py`):
  - 빈 값·경계: `test_트랙이나_스레드가_없으면_빈_사전이다`
  - 비정상 입력: `test_다른_레포_프로젝트는_같은_짧은_이름이어도_잇지_않는다`
  - 실패 경로: `test_어느_규칙에도_안_맞으면_잇지_않는다`
  - 상태 전이: `test_이름_앞머리_PR_머리_브랜치_첨부_경로_순으로_잇는다`
  - 동시성: 해당 없음: 순수 함수

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-panel-2026-12-06/ARCHITECTURE.md` 「경계 · 의존 방향」 · 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-panel/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · ADR 본문 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
