# Step 2: review-pr

> 새 맥락 code-reviewer 한 번, 전체 test 한 번, PR.

## 작업

1. code-reviewer 한 번. 사용자 파일 · 설정 손실, 보안, 실제 환경에서 안 되는 것만 고친다
2. 전체 test(`verify.test`) 한 번
3. `claude-harness:pr-write`로 PR. 머지하지 않는다(CI 없음, 머지 가드 확인 창)
