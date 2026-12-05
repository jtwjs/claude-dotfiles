# Step 17: review-fix-viewer

> 뒤 단계 PR 리뷰 1회차 수정 step. 번호는 앞 step 번호를 그대로 두려고 17로 붙였다. 새 맥락 리뷰가 찾은 실제 환경 실패 · 보안 셋을 고친다(검증 세션이 재현을 다시 돌려 확인함).

## 읽어야 할 파일

- CLAUDE.md, docs/seat-view-2026-12-05/{ARCHITECTURE,DESIGN-DOC}.md — ARCHITECTURE 「불변 규칙」 보는 칸 줄, 설계서 「8. 상황별 동작」 보는 칸 줄(step 17 표시)
- `herdr/seat/seat.py` — `clip_ansi` · 보는 칸 화면 줄 쓰기 · `Viewer._svg_png` · `_view_image`
- 테스트: `herdr/seat/test_view_safety.py` (검증 세션이 먼저 커밋한다)

## 의도

- 채우는 수용 조건: AC-20 · AC-23 · AC-24 보강 — 보는 칸이 바깥 글의 터미널 신호로 사용자 터미널을 바꾸지 않고, 끊긴 변환이 망가진 그림 캐시를 남기지 않으며, 큰 그림 신호가 중간에 끊기지 않는다
- 왜(리뷰 재현): ① 설계서에 `ESC ] 52 ; c ; <base64> BEL`이 있으면 `clip_ansi`가 그대로 지켜 화면에 낸다(glow 3.1.0도 통과시킴) — 보기만 해도 클립보드가 바뀔 수 있다 ② rsvg-convert가 캐시 이름에 바로 써서, 변환 중 SIGTERM이면 29바이트 PNG가 남고 다음 Enter가 그걸 캐시로 그린다 ③ 그림 신호를 `os.write` 한 번으로 써서, pty가 차 있을 때 SIGWINCH가 끼면 400000바이트 중 1024만 쓰고 돌아온다

## 작업

🔴 파이썬 3.9 호환, 표준 라이브러리만.

1. 코어 `safe_term(s: str) -> str` — 색 신호(SGR, `ESC [ <숫자 · ;> m`)와 링크(OSC 8, `ESC ] 8 ; … ; … (BEL | ESC \)`)만 남기고 다른 ESC 신호(CSI · OSC · APC · DCS · 두 글자 ESC)와 제어 글자(0x00~0x1F · 0x7F)는 지운다. 탭은 `expandtabs(4)`로 편다
   - 보는 칸이 화면 줄을 쓰는 한 곳에서 모든 줄이 `safe_term`을 거친다(설계서 원문 · glow 출력 · Finn 차례 탭의 제목 · 질문 · 선택지 · 이유 · 안내 줄 다). 보는 칸이 스스로 만드는 신호(줄 지우기 · 커서 · 대체 화면 · Kitty 그림)는 이 길 밖이다
2. SVG 캐시: rsvg-convert의 `-o`는 같은 `img/` 폴더의 임시 파일(`tempfile.mkstemp(dir=img, prefix=".", suffix=".png")`)이다. 종료 0이고 결과가 PNG(`png_size`가 None 아님)일 때만 `os.replace`로 캐시 이름에 옮긴다. 그 밖(실패 · 시간 초과 · 예외 · SystemExit 포함)에는 임시 파일을 지운다(`BaseException`에 걸어 지움 — `_write_model`과 같은 꼴)
   - rsvg-convert 인자는 「-o <임시 파일>」 말고는 그대로다(5개)
3. 화면 쓰기: 그림 신호와 화면 줄을 쓸 때 남은 바이트가 없을 때까지 이어 쓴다(일부만 쓰이면 나머지를 다시 쓴다. `InterruptedError`도 다시 쓴다)
- 🔴 안내 줄 글 · 머리말 · 캐시 이름(`<SVG sha256>.png`) · 그 밖 동작은 바꾸지 않는다

## Acceptance Criteria

- `.claude/harness.json`의 `verify.lint` 통과
- step 테스트 통과(`verify.$step.test`)
- 엣지 5축(`herdr/seat/test_view_safety.py`):
  - 빈 값·경계: `test_신호가_없는_글은_그대로고_탭은_빈칸으로_편다`
  - 비정상 입력: `test_색과_링크만_남고_클립보드_제목_커서_그림_신호와_제어_글자는_지운다`
  - 실패 경로: `test_변환_중_보는_칸이_끝나면_캐시에_파일이_남지_않는다`
  - 상태 전이: `test_끊긴_변환_뒤_다시_Enter면_다시_변환해_그린다`
  - 동시성: `test_그림을_쓰는_중_칸_크기가_바뀌어도_그림_신호가_끝까지_나간다`
  - 그 밖: `test_설계서에_든_클립보드_신호는_glow가_있든_없든_화면에_나가지_않는다` · `test_질문_글에_든_신호도_Finn_차례_탭에_나가지_않는다`

## 검증 절차

1. 위 AC 명령을 실제 실행한다.
2. 리뷰 재현 셋(a_esc · b_cache · e_write)을 검증 세션이 고친 코드로 다시 돌린다.
3. 결과는 검증 세션이 판정 스크립트 뒤 `phases/seat-view/index.json`에 적는다.

## 금지사항

- hook 우회(`--no-verify`) · 자동 생성물 직접 수정 · 요청 범위 밖 수정 · **테스트 파일 수정** 금지.
- 쌓기만 하는 기록(`docs/`의 설계 · ADR 본문 · `phases/*/`)은 고치지 않는다.
- `~/.claude` 아래를 읽지 않는다. 손으로 돌려 볼 때도 `SEAT_STATE_DIR` · `HOME`을 임시 경로로 둔다.
- 🔴 사용자 herdr 기본 세션 · 실제 지휘 · 상태판 칸에 키나 명령을 보내지 않는다.
