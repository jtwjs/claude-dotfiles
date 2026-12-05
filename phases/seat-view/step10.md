# Step 10: measure-viewer-tools

> 뒤 단계 PR의 첫 step. 코드 변경이 없는 측정 step이다(`kind: "measure"`). 🔴 검증 세션이 돈다(구현 세션에 넘기지 않는다). glow · librsvg 설치는 사람 승인이 먼저다.

## 읽어야 할 파일

- docs/seat-view-2026-12-05/DESIGN-DOC.md — 「우리 칸」 가정(glow 파이프 색 · rsvg-convert 한글 · Kitty 칸 수 지정) · 비기능 수치(glow · SVG 변환 미측정), 「4. 고른 안과 버린 안」 glow-invocation
- docs/seat-view-2026-12-05/ARCHITECTURE.md — 「ADR 문턱을 못 넘은 기술 결정」 Kitty 그림 크기

## 의도

- 채우는 수용 조건: 없음(측정). step 11~13의 가정을 실측으로 바꾼다 — 틀리면 뒤 step을 짜기 전에 멈춘다

## 작업

0. 지휘에 설치 명령 두 줄(`brew install glow` · `brew install librsvg`)을 보고하고, 사람 승인을 받은 뒤에만 깐다. 승인 전에는 아래를 돌리지 않는다
1. glow 파이프 색: `printf '# 제목\n\n**굵게** 한글\n\n| 머리 | 값 |\n|---|---|\n| 가 | 나 |\n' | glow -s dark -w 40 - | od -c | head -20` — 출력에 `033 [`가 있으면 색이 남는다. 없으면 `CLICOLOR_FORCE=1`을 붙여 다시
2. glow 너비: 같은 입력을 `-w 40`으로 내고 각 줄의 보이는 글자 너비(ANSI를 뺀, 한글 2칸)의 최댓값을 잰다. 40을 넘는 줄이 있는지
3. glow 시간: `time glow -s dark -w 54 - < docs/seat-view-2026-12-05/DESIGN-DOC.md > /dev/null` 3번, 중앙값
4. rsvg-convert 한글: 스크래치 폴더에 한글 글자가 든 SVG를 만들어 `rsvg-convert -w 1600 -o <스크래치>/k.png <스크래치>/k.svg` → PNG를 Read로 열어 한글이 네모로 깨지지 않았는지 눈으로 본다. 시간도 잰다
5. Kitty 칸 수: 이름 붙인 herdr 시험 세션 칸에서 4의 PNG를 `c=` · `r=`를 주어 그리는 짧은 스크립트(스크래치, 레포에 두지 않음)로 띄우고, 사람이 보이는지 확인할 수 있게 지휘에 알린다. 확인이 오지 않으면 「미확인」으로 적는다. 끝나면 시험 세션을 치운다
- 결과를 summary에 명령(백틱)과 숫자로 남긴다. 미측정이 남으면 이유를 적는다

## Acceptance Criteria

- 코드 변경 0(이 step 커밋은 `phases/seat-view/index.json` summary뿐)
- 판정: 1~4 결과가 summary에 있다. 1에서 두 방법 다 색이 없거나, 4에서 한글이 깨지면 step 11~13을 시작하지 않고 지휘에 보고한다(설계서 가정이 틀림)

## 검증 절차

1. summary의 각 측정이 명령 · 결과 · 확신도(확인함 · 추정 · 모름)를 갖췄는지 본다.
2. 가정이 틀렸으면 설계서 「9. 열린 질문」에 올려 지휘에 보고하고 멈춘다.

## 금지사항

- hook 우회(`--no-verify`) · 레포 파일 변경 · 시제품 코드를 레포에 남기기 금지.
- 사람 승인 없이 brew 설치 금지.
- 🔴 사용자 herdr 기본 세션 · 실제 지휘 · 상태판 칸에 그림 신호나 키를 보내지 않는다. 시험은 이름 붙인 세션에서만 한다.
