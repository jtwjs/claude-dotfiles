# Step 14: viewer-images

> 뒤 단계 PR의 마지막 step. 설계서에 건 그림 파일을 Kitty 그래픽으로 그린다. 이 step이 끝나면 검증 세션이 뒤 단계 PR을 준비한다.

## 읽어야 할 파일

- CLAUDE.md, docs/seat-view-2026-12-05/{PRD,ARCHITECTURE,ADR}.md — ADR-002 「결정」 보는 칸 그림, ARCHITECTURE 「불변 규칙」(worktree 밖 그림을 열지 않음) · 「ADR 문턱을 못 넘은 기술 결정」 Kitty 그림 크기, 설계서 「8. 상황별 동작」 보는 칸 그림 줄들
- `phases/seat-view/index.json`의 step 11 summary(rsvg-convert 한글 · 시간 · Kitty 칸 수 실측)
- `herdr/seat/seat.py` — Step 12 `view` · Step 13 `split_doc` · 그림 줄 자리
- 테스트: `herdr/seat/test_view_images.py` · `herdr/seat/test_support.py`(가짜 `rsvg-convert`, 작은 PNG 바이트) (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-23 · AC-24 · AC-25 — mermaid가 아닌 그림도 herdr 칸 안에서 보고, worktree 밖 파일은 열지 않는다

## 작업

🔴 파이썬 3.9 호환, 표준 라이브러리만.

코어(입출력 없음)

- `image_path(doc_path: str, link: str, root: str) -> tuple[Optional[str], str]` — (풀린 실제 경로 또는 None, 이유). 이유: `ok` · `outside`(절대 경로 · URL(`://`) · `..`로 밖 · 링크가 밖을 가리킴) · `missing`. 판정은 `os.path.realpath` 뒤 `root`(worktree 실제 경로) 안인지
- `png_size(data: bytes) -> Optional[tuple[int, int]]` — PNG 머리(IHDR)의 가로 · 세로. PNG가 아니면 None
- `fit_cells(img_w, img_h, cols, rows, cell_w, cell_h) -> tuple[int, int]` — 비율을 지켜 칸 안에 맞는 (c, r). 1 이상
- `kitty_chunks(png: bytes, c: int, r: int) -> list[bytes]` — `ESC _G a=T,f=100,c=<c>,r=<r>,q=2,m=1;<base64 4096바이트> ESC \` … 마지막은 `m=0`. 지우기는 `ESC _G a=d ESC \`

셸

- 설계서 탭 그림 줄 자리에서 Enter(화면 맨 위에서 가장 가까운 그림 줄, `n` · `p`로 옮김)
  - `image_path` → `outside`면 `worktree 밖 그림` 한 줄, `missing`이면 `그림 파일 없음: <링크>` 한 줄. 🔴 둘 다 파일을 열지 않는다
  - `.png`면 그대로 읽는다. `.svg`면 `rsvg-convert -w 1600 -o <상태 폴더>/img/<SVG 내용 sha256>.png <파일>`(인자 목록, 10초 제한). 캐시 파일이 이미 있으면 부르지 않는다
  - rsvg-convert가 `PATH`에 없으면 `SVG를 그리려면 rsvg-convert가 필요하다: brew install librsvg` 한 줄, SVG 원문은 보이지 않는다
  - 변환 실패(종료 0이 아님 · 시간 초과 · 결과 없음)면 `그림 변환 실패: <링크>` 한 줄
  - 그리기: 화면을 지우고 `fit_cells`(칸 픽셀 크기는 `TIOCGWINSZ`, 0이면 글자 칸 1 : 2 가정)로 c · r을 정해 `kitty_chunks`를 쓴다
  - 아무 키나 오면 `a=d`를 쓰고 글 화면을 다시 그린다. 그림을 보는 중 칸 크기가 바뀌면 지우고 새 크기로 다시 그린다
- 그림 캐시 폴더(`<상태 폴더>/img/`)는 보는 칸이 쓰는 유일한 곳이다. ARCHITECTURE 「상태 관리 규약」 그대로. 질문 파일 · 설계서 · worktree에는 쓰지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify.test` 통과
- 엣지 5축(`herdr/seat/test_view_images.py`):
  - 빈 값·경계: `test_칸이_좁아도_그림_칸_수는_1_이상이고_비율을_지킨다`
  - 비정상 입력: `test_PNG가_아닌_파일은_크기를_None으로_본다` · `test_URL과_절대_경로_그림은_worktree_밖이다`
  - 실패 경로: `test_rsvg_convert가_없으면_설치_안내_한_줄이고_SVG_원문은_안_보인다` · `test_변환이_실패하면_그림_변환_실패_한_줄이다` · `test_없는_그림은_그림_파일_없음_한_줄이다`
  - 상태 전이: `test_두_번째_Enter에는_rsvg_convert를_다시_부르지_않는다` · `test_키를_누르면_지우는_신호가_나가고_글_화면으로_돌아온다`
  - 동시성: 해당 없음: 보는 칸 하나가 차례로 그린다
  - 그 밖: `test_PNG는_변환_없이_Kitty_신호가_칸_크기와_함께_나간다` · `test_SVG는_rsvg_convert_한_번_뒤_Kitty_신호가_나간다` · `test_worktree_밖_그림은_신호를_내지_않고_파일을_열지_않는다` · `test_링크가_밖을_가리키는_그림은_worktree_밖이다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. librsvg가 깔려 있으면 이름 붙인 세션 칸에서 한글 SVG 그림을 띄워 사람이 볼 수 있게 지휘에 알린다(👤 그림이 좁은 칸에서 깨지지 않는지).
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래를 읽지 않는다. 🔴 worktree 밖 파일을 열지 않는다.
- 🔴 사용자 herdr 기본 세션 · 실제 지휘 · 상태판 칸에 그림 신호나 키를 보내지 않는다.
