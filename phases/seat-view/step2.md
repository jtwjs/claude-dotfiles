# Step 2: board-render

> 앞 단계 PR. 새 상태판 그리기와 단계 읽기 코어만 만든다. 상태판 루프는 아직 옛 그리기를 쓴다(step 6에서 바꾼다).

## 읽어야 할 파일

- CLAUDE.md, docs/seat-view-2026-12-05/{PRD,ARCHITECTURE,ADR}.md — 설계서 「3. 전체 구조」 화면 모양, 「8. 상황별 동작」 단계 · 칸이 좁다 줄, 「10. 상세 설계」 `board.json`
- `herdr/seat/seat.py` — `display_width` · `_fit` · `_pad` · `fmt_tokens` · `render` · `BoardLoop._render`(머리 줄 「 · 」 접기)
- 테스트: `herdr/seat/test_core_board_render.py` (검증 세션이 먼저 커밋한다. 옛 `render` 테스트는 검증 세션이 `test_core_data.py`에서 이 커밋에 옮기거나 지운다)

## 의도

- 채우는 수용 조건: AC-3 · AC-4 · AC-5 · AC-6 (그리기 부분) — 같은 모형(`board.json` 꼴)에서 머리 줄 · Finn 차례 · 트랙 줄 · 정리 줄이 좁은 칸에 맞게 나온다

## 작업

`herdr/seat/seat.py`에 코어 함수를 더한다(입출력 없음). 🔴 파이썬 3.9 호환, 표준 라이브러리만.

- `parse_phase(text: str) -> Optional[dict]` — `phases/<p>/index.json` 글. 깨졌거나 `steps`가 목록이 아니면 None. 맞으면 `{"done": completed 수, "total": step 수, "current": 첫 미완료 step 이름(다 완료면 마지막 step 이름), "complete": bool}`
- `phase_text(entries: list[tuple[float, str]]) -> str` — (수정 시각, 글) 목록에서 트랙 줄 단계 칸 글을 만든다
  - 비었으면 `-`
  - 읽히는 것 중 미완료가 있는 phase들에서 수정 시각이 가장 늦은 것, 없으면 읽히는 것 중 가장 늦은 것
  - 읽히는 것이 없고 깨진 것만 있으면 `단계 ?`
  - 글: `<막대 5칸> <done>/<total> <current>`. 막대는 `progress_bar(done, total)`
- `progress_bar(done: int, total: int, width: int = 5) -> str` — `▓`(채움) · `░`(빔). total 0이면 모두 `░`
- `render_board(model: dict, width: int) -> str` — 모형은 설계서 「10. 상세 설계」 `board.json`과 같은 키. 줄 순서:
  1. 머리 줄: `HH:MM`(model `at`, 로컬) · `지휘 <상태말>` · `깨움 n(헛 m)` · `출력 <fmt_tokens>` · (`wakes.unknown` > 0이면) `판정 못 함 k` · `warnings` 항목들. 칸이 좁으면 「 · 」 단위로 다음 줄로 접는다(지금 `BoardLoop._render`와 같은 규칙)
     - 상태말: idle · done → `쉼`, working → `일함`, blocked → `승인 창`, unknown → `?`, 지휘 없음 → `없음`
  2. `Finn 차례 n` 다음에 항목마다 한 줄. 항목이 0이면 `Finn 차례 없음` 한 줄만
     - blocked: ` 승인 <이름>  <n>분`
     - question: ` <이름표> <⛔ if blocks> <짧은 트랙>: <제목>` (짧은 트랙 = 아래 이름 규칙)
     - pr: ` PR <레포>#<번호> <제목>`
     - 순서: 트랙을 멈추는 질문 → 승인 → 다른 질문 → PR
     - `gh.ok`가 거짓이면 PR 자리에 ` PR gh 확인 실패 (마지막 HH:MM)` 한 줄(마지막 성공이 없으면 `-`)
  3. `트랙` 다음에 트랙마다 ` <기호> <표시 이름> <단계 글 또는 답 대기> <n>분`. 기호: working `▶` · idle `·` · done `✓` · blocked `!` · unknown `?`. `waiting`이 참이면 단계 글 끝의 current 자리에 `답 대기`
  4. 정리 줄: `정리 지울 worktree n · 검사 a/b`. `cleanup`이 None(지휘 설정 없음)이면 `정리 지휘 설정 없음`
- 표시 이름(ARCHITECTURE 「ADR 문턱을 못 넘은 기술 결정」): 모형 트랙 항목의 `track`에서 `repo_prefixes`(모형 키, 레포 이름 목록) 중 맞는 `<레포>-` 접두사를 떼고, 역할(`verify` → 검증, `impl` → 구현)을 빈칸 뒤에 붙인다. 접두사가 안 맞으면 그대로
- 🔴 어느 줄도 `width`를 넘지 않는다. 넘으면 `_fit`처럼 잘라 끝에 `…`. 한글은 2칸(`display_width`). 머리 줄만 접고 다른 줄은 접지 않는다
- 옛 `render`는 step 6이 루프를 바꿀 때까지 남겨 둔다

모형 가린 샘플(테스트가 이 꼴로 만든다)

```json
{"at": 1764918720.0, "conductor": {"name": "conductor-seat", "state": "idle"},
 "wakes": {"today": 6, "idle": 2, "unknown": 0}, "output_today": 182000, "warnings": [],
 "repo_prefixes": ["claude-dotfiles", "claude-harness"],
 "finn": [{"kind": "blocked", "name": "claude-dotfiles-demo-impl", "minutes": 4},
          {"kind": "question", "label": "F2", "track": "claude-dotfiles-demo", "title": "설계서 그리기", "blocks": true},
          {"kind": "pr", "repo": "claude-harness", "number": 186, "title": "정리 줄"}],
 "tracks": [{"track": "claude-dotfiles-demo", "role": "verify", "state": "idle", "phase": "▓▓▓░░ 3/5 step-c", "waiting": true, "minutes": 12}],
 "cleanup": {"worktrees": [{"repo": "claude-harness", "path": "~/x/claude-harness-old"}], "verify": [1, 2]},
 "gh": {"ok": true, "last_ok": 1764918600.0}}
```

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과
- 엣지 5축(`herdr/seat/test_core_board_render.py`):
  - 빈 값·경계: `test_Finn_차례가_없으면_한_줄로_없음을_보인다` · `test_index_json이_없으면_단계가_대시다` · `test_step이_0개면_막대가_모두_빈칸이다`
  - 비정상 입력: `test_깨진_index_json만_있으면_단계_물음표다`
  - 실패 경로: `test_gh가_실패하면_PR_자리에_확인_실패와_마지막_성공_시각이_있다` · `test_지휘_설정이_없으면_정리_줄이_설정_없음이다`
  - 상태 전이: `test_phase가_여럿이면_미완료_중_가장_늦게_고친_것을_고른다` · `test_답_대기_트랙은_단계_자리에_답_대기가_있다`
  - 동시성: 해당 없음: 순수 함수
  - 그 밖: `test_Finn_차례에_승인_질문_PR이_한_줄씩_있고_질문_줄에_이름표가_있다` · `test_트랙_줄에_기호_이름_막대_3_5_step_분이_있다` · `test_정리_줄에_지울_worktree와_검사_수만_있다` · `test_너비_40칸이면_어느_줄도_40칸을_넘지_않는다` · `test_머리_줄에_시각_지휘_상태_깨움_헛_출력이_있다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. 설계서 「3. 전체 구조」 상태판 칸 모양과 줄 순서가 같은지 대조한다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)를 읽지 않는다.
