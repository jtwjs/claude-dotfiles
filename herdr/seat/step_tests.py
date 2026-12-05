"""step 판정용 테스트 고르기 — `.claude/harness.json` verify `$step.test`가 부른다(하네스 레포 ADR-025 꼴).

고르는 규칙(트랙, ADR-026): herdr 시험 세션을 띄우지 않는 테스트 파일 전부(`*_herdr.py` 아닌 것) +
<since> 뒤 바뀐 테스트 파일(`*_herdr.py` 포함). 바뀌지 않은 `*_herdr.py`는 PR 직전 전체 test에서만 돈다.
쓰는 법: python3 herdr/seat/step_tests.py <since 커밋>   (레포 루트에서)
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    if len(sys.argv) != 2:
        print("쓰는 법: step_tests.py <since 커밋>", file=sys.stderr)
        return 2
    diff = subprocess.run(["git", "diff", "--name-only", sys.argv[1], "--", str(HERE)],
                          capture_output=True, text=True)
    if diff.returncode != 0:
        print(diff.stderr.strip() or "git diff 실패", file=sys.stderr)
        return 2
    changed = {Path(p).name for p in diff.stdout.split()}
    files = sorted(p.name for p in HERE.glob("test_*.py")
                   if not p.name.endswith("_herdr.py") or p.name in changed)
    mods = [f[:-3] for f in files]
    print("step 테스트: " + " ".join(mods), file=sys.stderr)
    return subprocess.run([sys.executable, "-m", "unittest", *mods], cwd=str(HERE)).returncode


if __name__ == "__main__":
    sys.exit(main())
