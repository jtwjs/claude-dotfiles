# Step 1: drop-viewer-docs

## 읽어야 할 파일

- CLAUDE.md, docs/seat-panel-2026-12-06/{PRD,ARCHITECTURE,ADR}.md (ADR-003)
- `herdr/seat/seat.py` — 「보는 칸」 절(`split_doc`부터 `cmd_view`까지), `README.md` 설치 줄(`brew install glow` · `librsvg` · `mermaid-cli` · `puppeteer browsers install`)
- 옛 테스트(검증 세션이 테스트 커밋에서 지우거나 고쳤다): `test_view_design.py` · `test_view_images.py` · `test_view_list.py` · `test_view_mermaid.py`(지움), `test_view_app.py` · `test_view_safety.py`(설계서 탭 · 그림 테스트를 뺌)
- 새 테스트: `herdr/seat/test_panel_drop.py`

## 의도

- 채우는 수용 조건: AC-1 · AC-2 — 설계서 보기는 plannotator로 갔고 보는 칸의 설계서 탭 · 그림 변환 · glow와 그 설치 줄을 걷는다(빼기가 먼저)

## 작업

1. `seat.py`에서 지운다: `_FENCE_RE` · `_IMAGE_LINE_RE` · `split_doc` · `_mermaid_source` · `GLOW_*` · `RSVG_*` · `MMDC_*` · `KITTY_*` · `_PNG_SIG` · `image_path` · `png_size` · `fit_cells` · `kitty_chunks` · `_git_root` · `_newest_doc` · `_cell_px` · `_view_image`, `Viewer`의 설계서 탭 · 목록 · 상세 · 그림 · mermaid · SVG · glow 부분(`doc_*` · `_summaries` · `_doc_cache` · `_glow_cache` · `_image_*` · `_mmd_*` · `pending_mmd` · `showing` · `drawn_at` · `dismissed` · `track_docs` · `current_doc` · `doc_lines` · `open_image` · `open_mermaid` · `run_pending` · `_show_mermaid` · `_convert_*` · `_svg_png` · `_glow` · `render_doc` · `_summary` · `_list_lines` · `_doc_lines`). 쓰지 않게 된 import(`base64` · `hashlib` · `signal` · `struct` 등)도 지운다
2. `Viewer`는 「Finn 차례」 목록과 자세히만 남긴다. Tab · Esc · Enter는 아무것도 바꾸지 않는다(설계서 탭이 없다). 첫 줄은 `Finn 차례` + (낡았으면) `상태판 n분 전`. `cmd_view`에서 그림 그리기 · 지우기 신호와 미룬 변환을 지운다. `safe_term` · `clip_ansi` · `_write_all` · `parse_keys`는 남긴다
3. `README.md`에서 glow · librsvg · mermaid-cli · 브라우저 설치 줄 넷을 지운다(다른 줄은 그대로)
- 🔴 보는 칸은 어떤 파일에도 쓰지 않는다. 바깥 글은 `safe_term`을 지나야 한다(C0 · C1 거르기)

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- `verify."$step".test` 통과 — 검증 세션이 판정한다
- 엣지 5축(`herdr/seat/test_panel_drop.py`):
  - 빈 값·경계: `test_README에_보는_칸_그림_설치_줄이_없다`
  - 비정상 입력: 해당 없음: 지우기만 하는 step
  - 실패 경로: `test_seat_py가_glow_mmdc_rsvg_convert를_부르지_않는다`
  - 상태 전이: `test_seat_py에_Kitty_그림_신호가_없다`
  - 동시성: 해당 없음: 지우기만 하는 step

## 검증 절차

1. 검증 세션이 `verify.lint` · `verify."$step".test`를 돌린다. 구현 세션은 테스트(전체 · 바뀐 부분 · 판정 스크립트)를 돌리지 않는다. `verify.lint`는 돌려도 된다.
2. 아키텍처 대조 — `docs/seat-panel-2026-12-06/ARCHITECTURE.md` 「경계 · 의존 방향」 · 「불변 규칙」.
3. 결과는 검증 세션이 `phases/seat-panel/index.json`에 적는다(구현 세션은 적지 않는다).

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 지난 설계 · ADR 본문 · `phases/*/` · `docs/retro/`)은 고치지 않는다.
- `~/.claude` 아래(대화 기록 · 원장 · 설정)와 `~/.plannotator`를 읽지 않는다. 레포 안 `.claude/`와 플러그인 스킬 문서는 예외다.
- 🔴 공개 레포다: 사람 이름 · 홈 절대 경로 · 비밀값을 넣지 않는다. 🔴 파이썬 3.9 호환, 표준 라이브러리만.
