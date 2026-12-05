# Step 3: rules-and-timing

> 규칙 줄 둘을 넣고, 전체 test의 파일별 시간을 잰다(고치지 않음).

## 작업

1. `.claude/rules/non-obvious-patterns.md`에 seat-view 트랙 후보 두 줄을 넣는다(지시문 3번 원문 그대로의 판정)
2. 테스트 파일마다 `python3 -m unittest <모듈>`을 따로 돌려 걸린 시간을 잰다. 보고에만 싣고 레포에는 남기지 않는다
3. 전체 test를 PR 직전 한 번 돈다
