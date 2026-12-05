# Step 2: upstream-head

> 지울 worktree 찾기가 머지된 PR을 upstream 브랜치 이름으로 찾는다.

## 작업

1. `head_branch(local, upstream_ref)` (입출력 없음): upstream이 `refs/remotes/<remote>/<이름>`이면 `<이름>`, 아니면 `local`
2. `gh_scan`이 레포마다 `git for-each-ref --format='%(refname:lstrip=2)%09%(upstream)' refs/heads`를 한 번 읽어 로컬 이름 → upstream 표를 만든다. `gh pr list --head`에는 `head_branch` 값을 넘긴다. 이 명령이 실패하면 지금처럼 로컬 이름
3. 고른 이름이 주 worktree 브랜치(main 등)면 로컬 이름으로 묻는다. `branch.autoSetupMerge=true`면 origin/main에서 딴 브랜치의 upstream이 main이다(리뷰 지적으로 고침)
4. `merged` 표 키와 `cleanup_candidates`는 로컬 이름 그대로

## 테스트

- `test_cleanup_scan.py` 「upstream_이름으로_찾기」: 로컬 `local-x` · upstream `origin/f/remote-x`인 worktree는 `f/remote-x`로 묻고 후보가 된다. upstream이 없으면 로컬 이름으로 묻는다
- `head_branch` 순수 함수 표
