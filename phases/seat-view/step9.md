# Step 9: herdr-skill-sync

> 앞 단계 PR의 마지막 step. `sync.sh`의 herdr 스킬 부분만 고친다(이 트랙이 맡은 `sync.sh` 범위).

## 읽어야 할 파일

- CLAUDE.md(🔴 CRITICAL: 홈 절대 경로 금지 · `.gitignore` 허용 목록), `.claude/rules/non-obvious-patterns.md`([동기화] 줄)
- docs/seat-view-2026-12-05/{PRD,ARCHITECTURE,ADR}.md — ADR-002 「결정」 herdr 스킬, 설계서 「10. 상세 설계」 `sync.sh` 함수
- `sync.sh` — `MY_SKILL_SKIP`(16줄) · export 스킬 고리(162~168줄) · 받기 스킬 고리(244~251줄)
- 테스트: `herdr/seat/test_sync_skill.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-15 — 설치된 herdr에서 스킬을 만들고, herdr가 없거나 출력이 이상하면 기존 파일을 지키고, export가 그 스킬을 레포로 옮기지 않는다

## 작업

`sync.sh`만 고친다.

1. `MY_SKILL_SKIP`에 `herdr`를 더하고 주석에 이유 한 마디(설치된 herdr가 정본, 받기 단계가 만든다)
2. `# >>> herdr-skill` · `# <<< herdr-skill` 표시 줄 사이에 함수 `herdr_skill`을 둔다(설계서 「10. 상세 설계」 꼴)
   - herdr가 없으면 `ℹ️ herdr가 없어 herdr 스킬을 건너뛴다` 한 줄, 종료 0
   - `herdr --skill` 출력이 `---`로 시작할 때만 `"$C/skills/herdr/SKILL.md"`에 쓴다(폴더가 없으면 만든다)
   - 실패 · 빈 출력 · 꼴이 다르면 `⚠️ herdr --skill 출력이 이상해 herdr 스킬을 그대로 둔다` 한 줄, 기존 파일을 건드리지 않는다
   - 함수는 `$C`만 쓴다(`$HOME`을 직접 쓰지 않는다). 테스트가 이 함수만 떼어 `C=<임시>`로 돈다
3. 받기 단계에서 스킬 고리(`claude/skills` · `agents/skills` 복사) 뒤에 `herdr_skill`을 한 번 부른다. `--first`에서도 돈다
- 🔴 `./sync.sh`를 돌리지 않는다(실제 홈을 다룬다). 확인은 테스트와 `bash -n`으로만

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과(`bash -n sync.sh` 포함)
- `verify.test` 통과
- 엣지 5축(`herdr/seat/test_sync_skill.py`):
  - 빈 값·경계: `test_herdr_출력이_비면_기존_스킬_파일을_그대로_둔다`
  - 비정상 입력: `test_herdr_출력이_대시_셋으로_시작하지_않으면_그대로_둔다`
  - 실패 경로: `test_herdr가_없으면_건너뛰고_안내_한_줄을_낸다` · `test_herdr_skill이_실패하면_그대로_둔다`
  - 상태 전이: `test_스킬_폴더가_없으면_만들고_SKILL_md가_출력과_같다`
  - 동시성: 해당 없음: `sync.sh`는 한 번에 하나 돈다
  - 그 밖: `test_export가_herdr_스킬을_건너뛴다` (MY_SKILL_SKIP 줄에 herdr) · `test_받기_단계가_herdr_skill을_부른다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. `git diff sync.sh`가 스킬 부분(MY_SKILL_SKIP 한 줄 · 함수 · 부르는 줄)만인지 본다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다. 이 step이 끝나면 검증 세션이 앞 단계 PR을 준비한다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래를 읽거나 쓰지 않는다. 🔴 `./sync.sh`를 실행하지 않는다.
- `sync.sh`의 스킬 부분 밖(도구 확인 · export · 비밀값 검사 · CONFIG_FILES)을 고치지 않는다.
