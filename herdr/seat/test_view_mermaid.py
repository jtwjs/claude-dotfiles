"""seat-mmd step 1 — 설계서 mermaid 코드 블록을 mmdc로 PNG 그림으로.

코어 `split_doc`는 그대로 부르고, 셸 부분은 pty의 `seat.py view`에 가짜 glow · 가짜 mmdc를 PATH로 준다.
가짜 mmdc는 받은 인자와 -i 파일 내용을 FAKE_MMDC_LOG에 적고 준비한 PNG를 -o 자리에 복사한다. 진짜 mmdc는 부르지 않는다.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import unittest
from pathlib import Path

from test_view_images import ImageViewTest, kitty_images, make_png

try:
    import seat
except ImportError:  # 구현 전(RED)에는 테스트마다 실패로 보이게 한다
    seat = None

FAKE_MMDC = """#!{python}
import json, os, shutil, sys
a = sys.argv[1:]
known = ("-i", "-o", "--size")  # mermaid-cli 12.2.0에 있는 옵션만(-w는 없어 진짜 mmdc가 종료 1이었다)
if len(a) % 2 or any(a[i] not in known for i in range(0, len(a), 2)):
    sys.stderr.write("error: unknown option\\n")
    sys.exit(1)
src, out = a[a.index("-i") + 1], a[a.index("-o") + 1]
body = open(src, encoding="utf-8").read()
with open(os.environ["FAKE_MMDC_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({{"args": a, "input": body}}, ensure_ascii=False) + "\\n")
if "FAILMMD" in body:
    sys.exit(1)
shutil.copyfile(os.environ["FAKE_MMDC_PNG"], out)
"""

SRC = 'graph TD\n  A["$(touch PWNED) 시작"] --> B[\'끝\']'
DOC = f"# 문서\n\n앞 글\n\n```mermaid\n{SRC}\n```\n\n뒤 글\n"
MISSING = "mermaid 그림을 보려면 mmdc가 필요하다: brew install mermaid-cli"


class 글_나누기_mermaid(unittest.TestCase):
    def test_mermaid_울타리는_따로_나오고_원문을_지킨다(self):
        for fence in ("```", "~~~", "````"):
            with self.subTest(fence=fence):
                got = seat.split_doc(f"앞\n{fence}mermaid\ngraph TD\n  A-->B\n{fence}\n뒤\n")
                self.assertEqual([k for k, _ in got], ["text", "mermaid", "text"], got)
                self.assertEqual(got[1][1], f"{fence}mermaid\ngraph TD\n  A-->B\n{fence}")

    def test_다른_울타리와_닫히지_않은_mermaid는_글이다(self):
        got = seat.split_doc("```python\nx = 1\n```\n```mermaidx\nA\n```\n")
        self.assertEqual([k for k, _ in got], ["text"], got)
        got = seat.split_doc("앞\n```mermaid\ngraph TD\n")
        self.assertEqual([k for k, _ in got], ["text"], got)
        self.assertIn("graph TD", got[0][1])

    def test_울타리_안의_mermaid_글자는_블록이_아니다(self):
        got = seat.split_doc("````\n```mermaid\nA\n```\n````\n")
        self.assertEqual([k for k, _ in got], ["text"], got)


# puppeteer 흉내: 브라우저를 새 프로세스 묶음(setsid)으로 띄우고, SIGTERM을 받으면 브라우저를 끄고 끝난다
FAKE_MMDC_HANG = """#!{python}
import os, signal, subprocess, sys, time
b = subprocess.Popen(["sleep", "30"], start_new_session=True)
open(os.environ["FAKE_MMDC_CHILD"], "w").write(str(b.pid))
def bye(*_):
    b.kill()
    b.wait()
    sys.exit(0)
signal.signal(signal.SIGTERM, bye)
time.sleep(30)
"""


class 변환_시간_초과(unittest.TestCase):
    def test_시간_초과면_mmdc가_따로_띄운_브라우저까지_끝나고_임시_파일이_없다(self):
        import signal
        import tempfile
        import time
        tmp = Path(tempfile.mkdtemp(prefix="seat-mmd-")).resolve()
        self.addCleanup(__import__("shutil").rmtree, str(tmp), True)
        (tmp / "bin").mkdir()
        fake = tmp / "bin" / "mmdc"
        fake.write_text(FAKE_MMDC_HANG.format(python=sys.executable), encoding="utf-8")
        fake.chmod(0o755)
        child_file = tmp / "child.pid"
        env = {"PATH": f"{tmp / 'bin'}:/usr/bin:/bin", "FAKE_MMDC_CHILD": str(child_file)}
        old_env, old_timeout = os.environ.copy(), seat.MMDC_TIMEOUT_S
        os.environ.update(env)
        seat.MMDC_TIMEOUT_S = 1
        try:
            cache = tmp / "img" / "mmd-x.png"
            self.assertFalse(seat.Viewer._convert_mermaid("graph TD\n  A-->B", str(cache)))
        finally:
            os.environ.clear()
            os.environ.update(old_env)
            seat.MMDC_TIMEOUT_S = old_timeout
        pid = int(child_file.read_text().strip())
        for _ in range(20):  # 끝난 자식이 거둬지기까지 잠깐 기다린다
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.1)
        else:
            os.kill(pid, signal.SIGKILL)
            self.fail("mmdc가 띄운 브라우저가 살아 있다")
        self.assertEqual(list((tmp / "img").iterdir()), [], "임시 파일이 남으면 안 된다")


class MermaidViewTest(ImageViewTest):
    def setUp(self):
        super().setUp()
        self.mmdc_log = self.tmp / "mmdc.jsonl"
        self.mmdc_png = self.tmp / "mmdc-out.png"
        self.mmdc_png.write_bytes(make_png(320, 160))
        m = self.bin / "mmdc"
        m.write_text(FAKE_MMDC.format(python=sys.executable), encoding="utf-8")
        m.chmod(0o755)
        self.env["FAKE_MMDC_LOG"] = str(self.mmdc_log)
        self.env["FAKE_MMDC_PNG"] = str(self.mmdc_png)

    def mmdc_calls(self) -> list:
        if not self.mmdc_log.exists():
            return []
        return [json.loads(l) for l in self.mmdc_log.read_text(encoding="utf-8").splitlines() if l.strip()]

    def open_mmd(self, text: str = DOC):
        wt = self.worktree("wt-mmd", text)
        self.board(tracks=[self.track(wt)])
        v = self.view(cols=90, rows=30)
        self.assertIsNotNone(v.wait_text("[Finn 차례]"), v.text())
        v.send("tab", "enter")
        self.assertIsNotNone(v.wait_text("뒤 글"), v.text())
        self.wt = wt
        return v

    def cache(self, src: str = SRC) -> Path:
        return self.state / "img" / ("mmd-" + hashlib.sha256(src.encode("utf-8")).hexdigest() + ".png")


class Given_mmdc가_있으면(MermaidViewTest):
    def test_mermaid_블록_자리에_그림_줄이_보이고_코드는_glow에_가지_않는다(self):
        v = self.open_mmd()
        self.assertIsNotNone(v.wait_text("그림 1 · mermaid · Enter로 보기"), v.text())
        self.assertIsNone(v.line("graph TD"), v.text())
        self.assertFalse(any("graph TD" in c["stdin"] for c in self.calls()), self.calls())
        self.assertEqual(self.mmdc_calls(), [], "그리기만으로는 변환하지 않는다")

    def test_Enter면_원문을_파일로_넘겨_한_번_변환하고_캐시에서_그림이_나간다(self):
        v = self.open_mmd()
        self.assertIsNotNone(v.wait_text("그림 1 · mermaid · Enter로 보기"), v.text())
        v.send("enter")
        self.assertIsNotNone(v.wait_for(lambda t: len(kitty_images(v.raw)) == 1), v.text())
        calls = self.mmdc_calls()
        self.assertEqual(len(calls), 1, calls)
        self.assertEqual(calls[0]["input"].rstrip("\n"), SRC)
        args = calls[0]["args"]
        self.assertTrue(all(SRC not in a for a in args), "원문은 인자에 넣지 않는다")
        cache = self.cache()
        self.assertEqual(cache.read_bytes(), self.mmdc_png.read_bytes())
        self.assertEqual(sorted(p.name for p in cache.parent.iterdir()), [cache.name], "임시 파일이 남으면 안 된다")
        self.assertFalse((self.wt / "PWNED").exists())
        self.assertFalse(Path("PWNED").exists())

        v.send("space")
        self.assertIsNotNone(v.wait_text("그림 1 · mermaid · Enter로 보기"), v.text())
        v.send("enter")
        self.assertIsNotNone(v.wait_for(lambda t: len(kitty_images(v.raw)) == 2), v.text())
        self.assertEqual(len(self.mmdc_calls()), 1, "같은 원문이면 다시 변환하지 않는다")

    def test_변환이_실패하면_안내_한_줄이고_코드가_그대로_보인다(self):
        v = self.open_mmd("# 문서\n\n```mermaid\ngraph TD\n  FAILMMD-->B\n```\n\n뒤 글\n")
        self.assertIsNotNone(v.wait_text("그림 1 · mermaid · Enter로 보기"), v.text())
        v.send("enter")
        self.assertIsNotNone(v.wait_text("mermaid 그림 변환 실패"), v.text())
        self.assertIsNotNone(v.wait_text("GLOW:  FAILMMD-->B"), v.text())
        self.assertEqual(kitty_images(v.raw), [])
        self.assertEqual(len(self.mmdc_calls()), 1)
        self.assertEqual([p.name for p in (self.state / "img").iterdir()], [], "임시 파일이 남으면 안 된다")


class Given_mmdc가_없으면(MermaidViewTest):
    def test_코드_블록이_glow로_그대로_보이고_안내_한_줄이_더해진다(self):
        (self.bin / "mmdc").unlink()
        v = self.open_mmd()
        self.assertIsNotNone(v.wait_text(MISSING), v.text())
        self.assertIsNotNone(v.wait_text("GLOW:graph TD"), v.text())
        self.assertIsNone(v.line("Enter로 보기"), v.text())

    def test_mermaid가_없는_설계서엔_안내가_없다(self):
        (self.bin / "mmdc").unlink()
        v = self.open_mmd("# 문서\n\n```python\nx = 1\n```\n\n뒤 글\n")
        v.pump(0.5)
        self.assertIsNone(v.line("mmdc"), v.text())


if __name__ == "__main__":
    unittest.main()
