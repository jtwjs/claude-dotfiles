# Step 1: mermaid-image

> 설계서의 mermaid 코드 블록을 그림 줄로 보이고, Enter로 열 때 mmdc로 PNG를 만든다.

## 근거

- glow는 mermaid 코드 블록을 그림으로 그리지 못해 코드 그대로 보인다(2026-12-06 사용자가 화면에서 봄)
- 방향은 사용자 결정(2026-12-06, 방식 A — AI 추천 수용): mermaid-cli(`mmdc`) → PNG → 지금 있는 그림 줄 · 그림 보기 · PNG 캐시

## 작업

1. `split_doc` — 울타리 밖에서 여는 줄의 정보 글이 `mermaid`인 블록을 `("mermaid", 블록 원문)`으로 따로 낸다. 닫히지 않은 블록은 지금처럼 글이다
2. `render_doc` — mmdc가 있으면 mermaid 블록 자리에 「그림 n · mermaid · Enter로 보기」 줄을 둔다. mmdc가 없으면 블록을 지금처럼 글(glow)로 그리고, 설계서 맨 위에 안내 한 줄을 더한다
3. Enter — 캐시(`상태 폴더/img/mmd-<mermaid 원문 sha256>.png`)가 없으면 안내 「mermaid 그림 만드는 중」을 먼저 그린 뒤 변환한다. 변환은 원문을 임시 `.mmd` 파일로 넘기고 인자 목록으로 부른다(셸을 거치지 않는다). 끝까지 된 PNG만 캐시 이름으로 옮긴다
4. 변환이 실패하면 안내 「mermaid 그림 변환 실패」 한 줄을 내고, 그 블록은 이 보는 칸이 도는 동안 코드 그대로 보인다

## 테스트

- `test_view_mermaid.py` — 코어 `split_doc`, 셸은 pty의 `seat.py view`에 가짜 glow · 가짜 mmdc
- 진짜 mmdc를 부르지 않는다
