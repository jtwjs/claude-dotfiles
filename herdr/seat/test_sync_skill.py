"""Step 9 — `sync.sh`의 herdr 스킬 만들기 (AC-15).

`sync.sh`를 돌리지 않는다(실제 홈을 다룬다). `# >>> herdr-skill` · `# <<< herdr-skill` 사이 함수만 떼어
`C=<임시>`와 가짜 herdr로 bash에서 돈다(sync.sh와 같은 `set -euo pipefail`). 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SYNC = REPO / "sync.sh"
BASH = shutil.which("bash") or "/bin/bash"
SKILL = "---\nname: herdr\ndescription: 가짜 herdr 스킬\n---\n\n# herdr\n본문\n"


def herdr_skill_function() -> str:
    text = SYNC.read_text(encoding="utf-8")
    m = re.search(r"^# >>> herdr-skill\n(.*?)^# <<< herdr-skill$", text, re.S | re.M)
    if not m:
        raise AssertionError("sync.sh에 # >>> herdr-skill · # <<< herdr-skill 표시 줄이 없다")
    return m.group(1)


class 함수만_떼어_돌리기(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="seat-skill-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.c = self.tmp / "claude"
        self.c.mkdir()
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.skill = self.c / "skills" / "herdr" / "SKILL.md"

    def fake_herdr(self, body: str) -> None:
        exe = self.bin / "herdr"
        exe.write_text("#!/bin/sh\n" + body)
        exe.chmod(0o755)

    def old_skill(self, text="옛 스킬\n") -> None:
        self.skill.parent.mkdir(parents=True)
        self.skill.write_text(text, encoding="utf-8")

    def run_fn(self) -> subprocess.CompletedProcess:
        script = "set -euo pipefail\n" + herdr_skill_function() + "\nherdr_skill\n"
        env = {"C": str(self.c), "PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp / "home"), "LANG": "C.UTF-8"}
        r = subprocess.run([BASH, "-c", script], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def test_스킬_폴더가_없으면_만들고_SKILL_md가_출력과_같다(self):
        self.fake_herdr(f"[ \"$1\" = --skill ] || exit 9\ncat <<'EOF'\n{SKILL}EOF\n")
        self.run_fn()
        self.assertEqual(self.skill.read_text(encoding="utf-8").rstrip("\n"), SKILL.rstrip("\n"))

    def test_herdr가_없으면_건너뛰고_안내_한_줄을_낸다(self):
        self.old_skill()
        r = self.run_fn()
        self.assertIn("herdr가 없어 herdr 스킬을 건너뛴다", r.stdout + r.stderr)
        self.assertEqual(self.skill.read_text(encoding="utf-8"), "옛 스킬\n")

    def test_herdr_출력이_비면_기존_스킬_파일을_그대로_둔다(self):
        self.old_skill()
        self.fake_herdr("exit 0\n")
        r = self.run_fn()
        self.assertIn("herdr 스킬을 그대로 둔다", r.stdout + r.stderr)
        self.assertEqual(self.skill.read_text(encoding="utf-8"), "옛 스킬\n")

    def test_herdr_출력이_대시_셋으로_시작하지_않으면_그대로_둔다(self):
        self.old_skill()
        self.fake_herdr("echo 'error: unknown flag --skill'\n")
        r = self.run_fn()
        self.assertIn("herdr 스킬을 그대로 둔다", r.stdout + r.stderr)
        self.assertEqual(self.skill.read_text(encoding="utf-8"), "옛 스킬\n")

    def test_herdr_skill이_실패하면_그대로_둔다(self):
        self.old_skill()
        self.fake_herdr(f"cat <<'EOF'\n{SKILL}EOF\nexit 3\n")
        r = self.run_fn()
        self.assertIn("herdr 스킬을 그대로 둔다", r.stdout + r.stderr)
        self.assertEqual(self.skill.read_text(encoding="utf-8"), "옛 스킬\n")

    def test_함수는_C만_쓰고_HOME을_직접_쓰지_않는다(self):
        self.assertNotIn("$HOME", herdr_skill_function())
        self.assertNotIn("${HOME", herdr_skill_function())


class sync_sh_글(unittest.TestCase):
    def test_export가_herdr_스킬을_건너뛴다(self):
        line = next(l for l in SYNC.read_text(encoding="utf-8").splitlines() if l.startswith("MY_SKILL_SKIP="))
        names = re.match(r'MY_SKILL_SKIP="([^"]*)"', line).group(1).split()
        self.assertIn("herdr", names, line)

    def test_받기_단계가_herdr_skill을_부른다(self):
        lines = SYNC.read_text(encoding="utf-8").splitlines()
        calls = [i for i, l in enumerate(lines) if l.strip() == "herdr_skill"]
        self.assertEqual(len(calls), 1, "받기 단계에서 한 번만 부른다")
        agents_loop = next(i for i, l in enumerate(lines) if l.startswith('for d in "$REPO"/agents/skills/*/; do'))
        self.assertGreater(calls[0], agents_loop, "스킬 고리(claude/skills · agents/skills 복사) 뒤에 부른다")
        first_block_end = next(i for i, l in enumerate(lines) if l.startswith("if [ $FIRST -eq 0 ]; then"))
        depth = 0
        for l in lines[first_block_end:calls[0]]:
            depth += l.startswith("if ") - (l == "fi")
        self.assertEqual(depth, 0, "--first에서도 돌게 export 블록 밖에 둔다")


if __name__ == "__main__":
    unittest.main()
