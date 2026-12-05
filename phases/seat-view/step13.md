# Step 13: viewer-design-glow

> 뒤 단계 PR. 설계서 탭 글에 glow 서식을 입히고 그림 줄 자리를 표시한다. README 설치 안내 두 줄도 여기서. 그림 그리기는 step 14.

## 읽어야 할 파일

- CLAUDE.md, docs/seat-view-2026-12-05/{PRD,ARCHITECTURE,ADR}.md — ADR-002 「결정」 보는 칸 글, 설계서 「4. 고른 안과 버린 안」 glow-invocation · 「8. 상황별 동작」 glow 줄 · 코드 울타리 안 이미지 줄
- `phases/seat-view/index.json`의 step 11 summary(glow 파이프 색 · 너비 · 시간 실측). 색을 내는 데 `CLICOLOR_FORCE=1`이 필요했으면 그대로 쓴다
- `herdr/seat/seat.py` — Step 12 `view` 설계서 탭 · `display_width` · `_ESC_RE`
- `README.md` — 받기(설치) 안내 절
- 테스트: `herdr/seat/test_view_design.py` · `herdr/seat/test_support.py`(가짜 `glow`) (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-19 · AC-21 · AC-28 · AC-29 — 설계서 글(한글 · 표)이 좁은 칸에서 서식대로 보이고, glow가 없어도 읽을 수 있다

## 작업

🔴 파이썬 3.9 호환, 표준 라이브러리만.

코어(입출력 없음)

- `split_doc(text: str) -> list[tuple[str, str]]` — 줄 단위로 읽어 (`"text"`, 글 덩어리) · (`"image"`, 그림 줄) 목록. 그림 줄 = 코드 울타리(```` ``` ```` · `~~~`로 시작하는 줄 사이) 밖에서, 앞뒤 빈칸을 뺀 줄 전체가 마크다운 이미지 하나(`![설명](경로)`)인 줄. 문장 안 이미지 · 울타리 안 줄은 글에 남긴다. 빈 글 덩어리(빈칸 · 빈 줄만 있는 것 포함)는 넣지 않는다
- `clip_ansi(line: str, width: int) -> str` — 보이는 글자(ANSI 신호는 0칸, 한글 2칸)가 `width`를 넘으면 신호는 지키며 잘라 `…`를 붙인다. 결과 끝은 늘 `ESC [0m`

셸

- 글 덩어리마다 `glow -s dark -w <칸 너비 - 2> -`에 덩어리를 stdin으로 준다(인자 목록, 10초 제한). 출력 줄마다 `clip_ansi(줄, 칸 너비)`
- 캐시: (덩어리 sha256, 너비) → 출력 줄 목록, 보는 칸 메모리에만. 같은 설계서 · 같은 너비면 다시 부르지 않는다. 너비가 바뀌면 다시 부른다
- 그림 줄 자리: `그림 <n> · <설명> · Enter로 보기` 한 줄(n은 문서 안 1부터). step 14 전까지 Enter는 아무 일도 하지 않는다
- glow가 `PATH`에 없으면 덩어리를 원문 그대로 쓰고, 설계서 탭 맨 위에 `서식을 보려면 glow가 필요하다: brew install glow` 한 줄
- glow가 실패하면(종료 0이 아님 · 시간 초과) 그 덩어리만 원문 + `글 서식 실패` 한 줄
- `n` · `p`: 다음 · 앞 그림 줄이 화면 맨 위에 오게 넘긴다

README

- 받기 안내에 두 줄: `brew install glow`(보는 칸 글 서식) · `brew install librsvg`(SVG 그림). 둘 다 없으면 안내 한 줄로 떨어진다는 말 한 마디. 🔴 README 변경은 이 두 줄(과 그 앞 한 줄 설명)만

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과
- `grep -q "brew install glow" README.md && grep -q "brew install librsvg" README.md`
- 엣지 5축(`herdr/seat/test_view_design.py`):
  - 빈 값·경계: `test_그림_줄이_없으면_glow를_한_번만_부른다` · `test_빈_글_덩어리는_glow에_보내지_않는다`
  - 비정상 입력: `test_코드_울타리_안_이미지_줄과_문장_안_이미지는_그림_줄이_아니다`
  - 실패 경로: `test_glow가_없으면_원문과_설치_안내_한_줄이_보인다` · `test_glow가_실패하면_그_덩어리만_원문과_글_서식_실패다`
  - 상태 전이: `test_같은_너비로_다시_열면_glow를_다시_부르지_않는다` · `test_칸_너비가_바뀌면_glow를_다시_부른다`
  - 동시성: 해당 없음: 보는 칸 하나가 차례로 부른다
  - 그 밖: `test_그림_줄_앞뒤_덩어리마다_glow를_s_dark_w_너비_빼기_2로_부른다` · `test_너비_40칸이면_ANSI를_빼고_40칸을_넘는_줄이_없고_잘린_줄_끝에_말줄임과_리셋이_있다` · `test_줄_끝마다_리셋_신호가_있다` · `test_mermaid_블록은_끊지_않고_glow에_그대로_간다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. glow가 깔려 있으면 이름 붙인 세션 칸에서 이 설계서를 열어 `pane read`로 몇 줄을 summary에 남긴다(👤 글 · 표가 깨지지 않는지는 사람이 본다).
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래를 읽지 않는다. 보는 칸은 파일에 쓰지 않는다(glow 캐시는 메모리).
- 🔴 사용자 herdr 기본 세션 · 실제 지휘 · 상태판 칸에 키나 명령을 보내지 않는다.
