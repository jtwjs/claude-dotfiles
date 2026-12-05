# Step 1: branch-phase

> 상태판 진행도와 지울 worktree 판정이 이 브랜치에서 바뀐 phase만 본다(사용자 결정 2026-12-05, 방식 A).

## 작업

1. `branch_phase_names(path)`: `git merge-base HEAD origin/HEAD` 뒤 바뀐 `phases/*/index.json`(커밋 · 작업 중 · 추적 안 된 것)의 phase 이름 묶음. git이 하나라도 실패하면 `None`
2. `phase_index_paths(path)`: worktree 안 `phases/*/index.json` 중 바뀐 phase만. 바뀐 phase가 없거나 · git이 실패하거나 · 걸러서 남는 파일이 없으면 전부(지금 방식)
3. `BoardLoop._phase`(진행도)와 `_phases_done`(정리 판정)이 둘 다 `phase_index_paths`를 쓴다
4. git 명령은 `--no-optional-locks`로 부른다(트랙의 git commit과 index.lock을 다투지 않게)

## 테스트

- `test_branch_phase.py`: origin main에 멈춘 옛 phase가 있고 브랜치가 새 phase를 끝냈으면, 진행도는 새 phase이고 지울 후보가 된다. 새 phase가 안 끝났으면 후보가 아니다. 브랜치가 phase를 안 바꿨으면 지금 방식. origin이 없으면 지금 방식. 추적 안 된 새 phase도 바뀐 phase로 친다
