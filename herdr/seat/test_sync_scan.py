"""`sync.sh` export 단계의 비밀값·회사 식별자 검사.

`sync.sh`를 돌리지 않는다(실제 홈을 다룬다). `# >>> secret-scan` 줄부터 `# <<< secret-scan` 줄까지 떼어
가짜 HOME(회사 식별자 목록) · 가짜 REPO로 bash에서 돈다(sync.sh와 같은 `set -euo pipefail`).
회사 식별자 실제 글자는 공개 레포에 두지 않는다. 시험 패턴은 가짜 값이다.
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
FAKE_LIST = "fakecorpx\nfakecorpx\\.example\n"
# 키 모양 글자를 이 파일(과 .pyc)에 그대로 두면 실제 sync.sh 검사가 이 파일에 걸린다. 실행할 때 조립한다
FAKE_TOKEN = "_".join(["ghp", "FAKEFAKE"])
SKIP_NOTE = "회사 식별자 검사만 건너뜁니다"
HIT_DIE = "비밀값 또는 회사 식별자로 보이는 문자열이 있습니다"
GREP_DIE = "검사 grep이 실패했습니다"
SHAPE_DIE = "비었거나 빈 줄 · 줄 앞뒤 공백 · CR · BOM이 있습니다"


def scan_block() -> str:
    text = SYNC.read_text(encoding="utf-8")
    m = re.search(r"^  # >>> secret-scan.*?# <<< secret-scan$", text, re.S | re.M)
    if not m:
        raise AssertionError("sync.sh에 `  # >>> secret-scan` · `# <<< secret-scan` 표시가 없다")
    return m.group(0) + "\n"


class 검사_블록만_떼어_돌리기(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sync-scan-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        (self.repo / "clean.txt").write_text("깨끗한 줄\n", encoding="utf-8")
        self.list = self.home / ".config" / "claude-dotfiles" / "company-patterns"

    def write_list(self, data: bytes) -> None:
        self.list.parent.mkdir(parents=True, exist_ok=True)
        self.list.write_bytes(data)

    def put(self, name: str, text: str) -> Path:
        p = self.repo / name
        p.write_text(text, encoding="utf-8")
        return p

    def run_block(self) -> subprocess.CompletedProcess:
        script = 'set -euo pipefail\ndie() { echo "✋ $*" >&2; exit 1; }\n' + scan_block() + "echo SCAN_PASSED\n"
        env = {"HOME": str(self.home), "REPO": str(self.repo), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
        return subprocess.run([BASH, "-c", script], env=env, capture_output=True, text=True, timeout=30)

    def assert_passed(self, r: subprocess.CompletedProcess) -> None:
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SCAN_PASSED", r.stdout)

    def assert_died(self, r: subprocess.CompletedProcess, why: str) -> None:
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertNotIn("SCAN_PASSED", r.stdout)
        self.assertIn(why, r.stderr)

    # 목록 파일이 없을 때
    def test_목록이_없으면_안내_한_줄을_내고_깨끗한_레포는_통과한다(self):
        r = self.run_block()
        self.assert_passed(r)
        self.assertIn(SKIP_NOTE, r.stdout)

    def test_목록이_없어도_비밀값은_걸려_멈춘다(self):
        self.put("secret.txt", f"token={FAKE_TOKEN}\n")
        r = self.run_block()
        self.assert_died(r, HIT_DIE)
        self.assertIn("secret.txt:1:", r.stdout)

    def test_목록이_없으면_회사_식별자는_건너뛴다(self):
        self.put("co.txt", "note: fakecorpx\n")
        r = self.run_block()
        self.assert_passed(r)
        self.assertIn(SKIP_NOTE, r.stdout)

    # 목록 파일이 정상일 때
    def test_목록이_있으면_회사_식별자가_걸려_멈춘다(self):
        self.write_list(FAKE_LIST.encode())
        self.put("co.txt", "note: fakecorpx\n")
        r = self.run_block()
        self.assert_died(r, HIT_DIE)
        self.assertIn("co.txt:1:", r.stdout)
        self.assertNotIn(SKIP_NOTE, r.stdout)

    def test_목록이_있어도_비밀값은_걸려_멈춘다(self):
        self.write_list(FAKE_LIST.encode())
        self.put("secret.txt", f"token={FAKE_TOKEN}\n")
        r = self.run_block()
        self.assert_died(r, HIT_DIE)
        self.assertIn("secret.txt:1:", r.stdout)

    def test_목록이_있고_깨끗한_레포는_안내_없이_통과한다(self):
        self.write_list(FAKE_LIST.encode())
        r = self.run_block()
        self.assert_passed(r)
        self.assertNotIn(SKIP_NOTE, r.stdout)

    def test_목록_줄은_확장_정규식으로_읽힌다(self):
        self.write_list(b"fakecorpx\\.example\n")
        self.put("near.txt", "fakecorpxXexample\n")
        self.assert_passed(self.run_block())
        self.put("hit.txt", "fakecorpx.example\n")
        r = self.run_block()
        self.assert_died(r, HIT_DIE)
        self.assertIn("hit.txt:1:", r.stdout)
        self.assertNotIn("near.txt", r.stdout)

    def test_sync_sh와_README는_검사에서_뺀다(self):
        self.write_list(FAKE_LIST.encode())
        self.put("sync.sh", f"pat='{FAKE_TOKEN} fakecorpx'\n")
        self.put("README.md", f"{FAKE_TOKEN} fakecorpx\n")
        self.assert_passed(self.run_block())

    def test_레포_자신이_비밀값_검사를_통과한다(self):
        # 키 모양 글자를 테스트 · 문서에 그대로 쓰면 실제 sync.sh가 매번 멈춘다. 그 실수를 여기서 먼저 잡는다
        self.repo = REPO
        self.assert_passed(self.run_block())

    # 목록 파일 모양이 잘못됐을 때: 조용히 통과하지 않는다
    def test_빈_목록_파일이면_멈춘다(self):
        self.write_list(b"")
        self.put("co.txt", "note: fakecorpx\n")
        self.assert_died(self.run_block(), SHAPE_DIE)

    def test_목록에_빈_줄이_있으면_멈춘다(self):
        self.write_list(b"fakecorpx\n\n")
        self.assert_died(self.run_block(), SHAPE_DIE)

    def test_목록이_CRLF면_멈춘다(self):
        self.write_list(b"fakecorpx\r\n")
        self.put("co.txt", "note: fakecorpx\n")
        self.assert_died(self.run_block(), SHAPE_DIE)

    def test_목록_줄_끝에_공백이_있으면_멈춘다(self):
        self.write_list(b"fakecorpx \n")
        self.put("co.txt", "note: fakecorpx\n")
        self.assert_died(self.run_block(), SHAPE_DIE)

    def test_목록_줄_앞에_탭이_있으면_멈춘다(self):
        self.write_list(b"\tfakecorpx\n")
        self.put("co.txt", "note: fakecorpx\n")
        self.assert_died(self.run_block(), SHAPE_DIE)

    def test_목록_첫_줄에_BOM이_있으면_멈춘다(self):
        self.write_list(b"\xef\xbb\xbffakecorpx\n")
        self.put("co.txt", "note: fakecorpx\n")
        self.assert_died(self.run_block(), SHAPE_DIE)

    def test_끝_줄바꿈이_없는_정상_목록은_모양_검사를_지나_걸린다(self):
        self.write_list(b"fakecorpx")
        self.put("co.txt", "note: fakecorpx\n")
        self.assert_died(self.run_block(), HIT_DIE)

    # grep 오류(rc=2)를 「걸린 것 없음」으로 읽지 않는다
    def test_목록_정규식이_틀리면_비밀값이_있어도_통과하지_않고_멈춘다(self):
        self.write_list(b"fakecorpx(\n")
        self.put("secret.txt", f"token={FAKE_TOKEN}\n")
        self.assert_died(self.run_block(), GREP_DIE)

    @unittest.skipIf(os.geteuid() == 0, "root는 읽기 권한을 무시한다")
    def test_목록을_읽을_수_없으면_멈춘다(self):
        self.write_list(FAKE_LIST.encode())
        self.list.chmod(0)
        self.addCleanup(self.list.chmod, 0o644)
        self.assert_died(self.run_block(), GREP_DIE)

    @unittest.skipIf(os.geteuid() == 0, "root는 읽기 권한을 무시한다")
    def test_레포_안_파일을_읽을_수_없으면_멈춘다(self):
        self.put("secret.txt", f"token={FAKE_TOKEN}\n")
        locked = self.put("locked.txt", "아무거나\n")
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o644)
        self.assert_died(self.run_block(), GREP_DIE)


if __name__ == "__main__":
    unittest.main()
