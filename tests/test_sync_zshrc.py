"""`sync.sh`가 ~/.zshrc에 alias source 줄을 한 번만 더하는지.

`sync.sh`를 돌리지 않는다(실제 홈을 다룬다). `# >>> zshrc-alias` · `# <<< zshrc-alias` 사이만 떼어
`HOME=<임시>`로 bash에서 돈다(sync.sh와 같은 `set -euo pipefail`). 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SYNC = REPO / "sync.sh"
BASH = shutil.which("bash") or "/bin/bash"
LINE = '[ -f "$HOME/.config/zsh/aliases.zsh" ] && source "$HOME/.config/zsh/aliases.zsh"'


def zshrc_block() -> str:
    text = SYNC.read_text(encoding="utf-8")
    m = re.search(r"^# >>> zshrc-alias\n(.*?)^# <<< zshrc-alias$", text, re.S | re.M)
    if not m:
        raise AssertionError("sync.sh에 # >>> zshrc-alias · # <<< zshrc-alias 표시 줄이 없다")
    return m.group(1)


class zshrc_한_번만_더하기(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="sync-zshrc-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.home), True)
        self.rc = self.home / ".zshrc"

    def add(self) -> None:
        script = "set -euo pipefail\n" + zshrc_block() + "\nzshrc_add_alias\n"
        env = {"HOME": str(self.home), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
        r = subprocess.run([BASH, "-c", script], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_파일이_없으면_만들고_source_줄이_하나다(self):
        self.add()
        self.assertEqual(self.rc.read_text(encoding="utf-8").splitlines().count(LINE), 1)

    def test_끝에_개행이_없어도_앞줄에_붙지_않는다(self):
        self.rc.write_text("export X=1", encoding="utf-8")
        self.add()
        self.assertEqual(self.rc.read_text(encoding="utf-8").splitlines(), ["export X=1", LINE])

    def test_두_번_돌려도_source_줄은_하나다(self):
        self.rc.write_text("plugins=(git)\n", encoding="utf-8")
        self.add()
        self.add()
        self.assertEqual(self.rc.read_text(encoding="utf-8").splitlines().count(LINE), 1)

    def test_이미_부르는_줄이_있으면_바이트가_그대로다(self):
        before = "source ~/.config/zsh/aliases.zsh\n"
        self.rc.write_text(before, encoding="utf-8")
        self.add()
        self.assertEqual(self.rc.read_text(encoding="utf-8"), before)

    def test_레포에_홈_절대_경로를_쓰지_않는다(self):
        self.assertIn('$HOME/.config/zsh/aliases.zsh', zshrc_block())
        self.assertNotIn("/Users/", zshrc_block())


class sync_sh_글(unittest.TestCase):
    def test_zshrc가_심볼릭_링크면_멈추는_목록에_있다(self):
        line = next(l for l in SYNC.read_text(encoding="utf-8").splitlines()
                    if l.startswith('for f in "$C/settings.json"') and "$CONFIG_FILES" in l)
        self.assertIn('"$ZSHRC"', line)


if __name__ == "__main__":
    unittest.main()
