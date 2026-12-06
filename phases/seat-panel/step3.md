# Step 3: phase-mine-only

## 읽어야 할 파일

- CLAUDE.md, docs/seat-panel-2026-12-06/{PRD,ARCHITECTURE,ADR}.md (ADR-003) — 설계서 「8. 상황별 동작」 단계 줄 셋
- `herdr/seat/seat.py` — `parse_phase` · `phase_text` · `branch_phase_names` · `phase_index_paths` · `_phases_done` · `BoardLoop._phase` · `BoardLoop._once`(트랙 줄 만들기)
- 옛 테스트: `test_branch_phase.py`(옛 「바뀐 phase가 없으면 전부」 진행도 테스트를 새 동작으로 고침) · `test_core_board_render.py`
- 새 테스트: `herdr/seat/test_phase_mine.py`

## 의도

- 채우는 수용 조건: AC-6 · AC-7 · AC-8, AC-5의 자료 부분(blocked 사유 읽기) — 트랙 줄 단계가 다른 phase를 보이는 버그(설계서 「맥락」 원인 확인함)

## 작업

1. 코어 `pick_phase(entries) -> Optional[dict]`: `phase_text`가 고르는 phase(안 끝난 것 중 수정 시각 최신, 없으면 전부 중 최신)의 `parse_phase` 결과. 못 고르면 None. `phase_text`는 이것을 써서 지금과 같은 글을 낸다
2. 코어 `phase_blocked(text: str) -> List[str]`: index.json 글에서 `status == "blocked"`인 step마다 `blocked_reason`(앞뒤 공백 뗌). 사유가 비었으면 `"사유 없음"`. 깨진 글 · steps 없음이면 `[]`
3. 셸 `track_phase(cwd) -> dict`: `{"text": str, "step": str, "blocked": List[str]}`
   - `cwd`가 문자열이 아니면 `{"text": "-", "step": "", "blocked": []}`
   - `branch_phase_names(cwd)`가 None이면 text `"단계 ?"`
   - 빈 집합이면 text `"설계 중"`
   - 아니면 `phases/<이름>/index.json` 중 읽히는 것으로 text = `phase_text`, step = `pick_phase`의 `current`, blocked = 각 파일 `phase_blocked`를 이어 붙인 것. 하나도 못 읽으면 `"단계 ?"`
4. `BoardLoop._phase(cwd)`는 `track_phase(cwd)["text"]`를 돌려준다(staticmethod 그대로). `_once`의 트랙 항목에 `"step"` · `"blocked"`를 더한다
- 🔴 정리 판정(`phase_index_paths` · `_phases_done`)은 바꾸지 않는다: 바뀐 phase가 없거나 git이 실패하면 모든 phase를 보아 「안 끝남」 쪽으로 둔다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_phase_mine.py`):
  - 빈 값·경계: `test_브랜치가_phase를_안_바꿨으면_설계_중이고_다른_phase를_안_보인다`
  - 비정상 입력: `test_blocked_사유가_비었거나_index가_깨졌으면`
  - 실패 경로: `test_git이_실패하면_단계_물음표이고_정리는_모든_phase를_본다`
  - 상태 전이: `test_브랜치가_바꾼_phase의_진행도와_지금_step과_blocked_사유를_낸다`
  - 동시성: 해당 없음: 바퀴마다 다시 읽는 순수 읽기

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-panel-2026-12-06/ARCHITECTURE.md` 「경계 · 의존 방향」 · 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-panel/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · ADR 본문 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
