"""테스트 고르기 — `.claude/harness.json` verify가 부른다(하네스 레포 ADR-025 꼴).

쓰는 법(레포 루트에서):
  python3 herdr/seat/step_tests.py <since 커밋>   step 판정(`verify.$step.test`)
  python3 herdr/seat/step_tests.py --pr            PR 직전 전체(`verify.test`)
  python3 herdr/seat/step_tests.py --all           전부(herdr 통합 테스트 5개 포함)

어느 모드든 herdr 시험 세션을 띄우지 않는 테스트(`*_herdr.py` 아닌 것)는 전부 돈다. 다른 것은 `*_herdr.py`를 고르는 법이다.
- step(트랙, ADR-026): <since> 뒤 바뀐 `*_herdr.py`만.
- --pr: origin/main과 갈라진 뒤 바뀐 파일(커밋 · 작업 트리 · 새 파일)로 pick_herdr가 고른다.
  herdr 테스트가 기대는 파일(DEPS)이 바뀌면 그 테스트를, 무관한 곳(UNRELATED_*)만 바뀌면 안 돌리고,
  둘 다 아닌 파일이 하나라도 있으면 애매하다고 보고 전부 돌린다.
"""
from __future__ import annotations

import ast
import functools
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEAT_DIR = "herdr/seat/"
# 모든 herdr 테스트가 기대는 파일: seat.py를 실행하고, 레포 herdr 설정을 쓰고, test_support가 세션을 띄운다.
# 테스트 파일 자신과 그 파일이 import하는 herdr/seat 모듈은 herdr_deps가 소스를 읽어 더한다.
COMMON_DEPS = {"herdr/seat/seat.py", "herdr/config.toml", "herdr/seat/test_support.py"}
# 바뀌어도 herdr 테스트에 닿지 않는 최상위 이름(.gitignore 허용 목록에서 herdr만 뺀 것). 새 최상위는 애매로 본다.
UNRELATED_TOP = {".gitignore", "README.md", "CLAUDE.md", "sync.sh", ".claude", "claude", "agents",
                 "ccstatusline", "docs", "phases", "ghostty", "zsh", "launchd"}


def herdr_tests() -> list:
    return sorted(p.name for p in HERE.glob("test_*_herdr.py"))


@functools.lru_cache(maxsize=None)
def _local_imports(name: str) -> frozenset:
    tree = ast.parse((HERE / name).read_text(encoding="utf-8"), name)
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            mods.add(node.module)
    return frozenset(f"{m}.py" for m in mods if (HERE / f"{m}.py").is_file())


def herdr_deps(test: str) -> set:
    seen, todo = set(), [test]
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo.extend(_local_imports(name))
    return COMMON_DEPS | {SEAT_DIR + n for n in seen}


def _unrelated(path: str) -> bool:
    if path.startswith(SEAT_DIR):
        name = path[len(SEAT_DIR):]
        # herdr가 안 쓰는 단위 테스트와 이 스크립트. DEPS에 든 테스트 파일은 pick_herdr가 먼저 걸렀다.
        # 지금 없는 파일(지웠거나 옛 이름)은 import 그래프에서 보이지 않으니 애매로 둔다.
        return "/" not in name and (HERE / name).is_file() and (
            name.startswith("test_") and name.endswith(".py") or name == "step_tests.py")
    return path.split("/", 1)[0] in UNRELATED_TOP


def pick_herdr(changed) -> set:
    tests = herdr_tests()
    deps = {t: herdr_deps(t) for t in tests}
    picked = set()
    for path in changed:
        hit = {t for t in tests if path in deps[t]}
        if hit:
            picked |= hit
        elif not _unrelated(path):
            return set(tests)
    return picked


def _git(*args, cwd=HERE):
    r = subprocess.run(["git", *args], capture_output=True, text=True, cwd=str(cwd))
    return r.stdout if r.returncode == 0 else None


def _changed_since_main(cwd=HERE):
    base = _git("merge-base", "HEAD", "origin/main", cwd=cwd)
    if base is None:
        return None
    # --no-renames: 이름을 바꾸면 옛 이름도 받는다. ls-files는 cwd 아래만 보여 `:/`로 레포 전체를 준다.
    diff = _git("diff", "--name-only", "--no-renames", base.strip(), cwd=cwd)
    new = _git("ls-files", "--others", "--exclude-standard", "--full-name", ":/", cwd=cwd)
    if diff is None or new is None:
        return None
    return diff.split() + new.split()


def _run(files) -> int:
    mods = [f[:-3] for f in sorted(files)]
    print("테스트: " + " ".join(mods), file=sys.stderr)
    return subprocess.run([sys.executable, "-m", "unittest", *mods], cwd=str(HERE)).returncode


def main() -> int:
    if len(sys.argv) != 2:
        print("쓰는 법: step_tests.py <since 커밋> | --pr | --all", file=sys.stderr)
        return 2
    arg = sys.argv[1]
    plain = {p.name for p in HERE.glob("test_*.py") if not p.name.endswith("_herdr.py")}
    if arg == "--all":
        return _run(plain | set(herdr_tests()))
    if arg == "--pr":
        changed = _changed_since_main()
        if changed is None:
            print("origin/main과 비교하지 못해 herdr 테스트를 전부 돌린다", file=sys.stderr)
            return _run(plain | set(herdr_tests()))
        picked = pick_herdr(changed)
        skipped = sorted(set(herdr_tests()) - picked)
        print(f"herdr 테스트 {len(picked)}/{len(herdr_tests())}개 고름. 뺀 것: {' '.join(skipped) or '없음'}"
              " (전부는 --all)", file=sys.stderr)
        return _run(plain | picked)
    diff = _git("diff", "--name-only", arg, "--", str(HERE))
    if diff is None:
        print("git diff 실패", file=sys.stderr)
        return 2
    changed = {Path(p).name for p in diff.split()}
    return _run(plain | {t for t in herdr_tests() if t in changed})


if __name__ == "__main__":
    sys.exit(main())
