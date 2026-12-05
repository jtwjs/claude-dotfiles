"""Step 13 — 보는 칸 설계서 글 서식(glow) · 그림 줄 자리 · 줄 자르기. AC-19 · AC-21 · AC-28 · AC-29.

코어 `split_doc` · `clip_ansi`는 그대로 부르고, 셸 부분은 pty의 `seat.py view`에 가짜 glow를 PATH로 준다.
가짜 glow는 받은 인자 · stdin을 FAKE_GLOW_LOG에 적고, 줄마다 `GLOW:`를 붙여 색 신호와 같이 낸다.
PATH는 가짜 bin · /usr/bin · /bin만 둔다(이 맥에 깔린 진짜 glow가 잡히지 않게). 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
import unittest
from pathlib import Path

from test_view_app import ViewTest

try:
    import seat
except ImportError:  # 구현 전(RED)에는 테스트마다 실패로 보이게 한다
    seat = None

FAKE_GLOW = """#!{python}
import json, os, sys
data = sys.stdin.read()
with open(os.environ["FAKE_GLOW_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({{"args": sys.argv[1:], "stdin": data}}, ensure_ascii=False) + "\\n")
if "FAILME" in data:
    sys.stderr.write("boom\\n")
    sys.exit(1)
for line in data.splitlines():
    if line.strip():
        print("\\x1b[38;5;252mGLOW:" + line + "\\x1b[0m")
if "WIDE" in data:
    print("\\x1b[1m" + "가" * 30 + "\\x1b[0m")
"""

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def width(s: str) -> int:
    s = ANSI.sub("", s)
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in s)


class 글_나누기(unittest.TestCase):
    """split_doc — (text, 글 덩어리) · (image, 그림 줄)."""

    def test_코드_울타리_안_이미지_줄과_문장_안_이미지는_그림_줄이_아니다(self):
        doc = ("# 제목\n"
               "문장 안 ![작은](a.png) 그림\n"
               "```\n![울타리 안](b.png)\n```\n"
               "~~~text\n![물결 울타리 안](c.png)\n~~~\n"
               "  ![진짜 그림](img/d.svg)  \n"
               "끝 문단\n")
        got = seat.split_doc(doc)
        kinds = [k for k, _ in got]
        self.assertEqual(kinds, ["text", "image", "text"], got)
        self.assertIn("img/d.svg", got[1][1])
        first = got[0][1]
        for word in ("a.png", "b.png", "c.png"):
            self.assertIn(word, first, "울타리 안 · 문장 안 이미지는 글에 남는다")
        self.assertIn("끝 문단", got[2][1])

    def test_빈_글_덩어리는_glow에_보내지_않는다(self):
        got = seat.split_doc("![하나](a.png)\n\n![둘](b.png)\n본문\n")
        self.assertEqual([k for k, _ in got], ["image", "image", "text"], got)
        self.assertTrue(all(v.strip() for k, v in got if k == "text"), got)


class 줄_자르기(unittest.TestCase):
    """clip_ansi — ANSI는 0칸 · 한글 2칸으로 세어 자르고, 끝은 늘 ESC[0m."""

    def test_너비_40칸이면_ANSI를_빼고_40칸을_넘는_줄이_없고_잘린_줄_끝에_말줄임과_리셋이_있다(self):
        line = "\x1b[1m\x1b[38;5;99m" + "가" * 30 + "\x1b[0m"
        got = seat.clip_ansi(line, 40)
        self.assertLessEqual(width(got), 40, repr(got))
        self.assertTrue(ANSI.sub("", got).endswith("…"), repr(got))
        self.assertTrue(got.endswith("\x1b[0m"), repr(got))
        self.assertTrue(got.startswith("\x1b[1m\x1b[38;5;99m"), "앞 신호는 지킨다")
        odd = seat.clip_ansi("a" + "가" * 30, 40)
        self.assertLessEqual(width(odd), 40, repr(odd))

    def test_줄_끝마다_리셋_신호가_있다(self):
        for line in ("짧은 줄", "\x1b[31m빨강", "x" * 40, ""):
            with self.subTest(line=line):
                got = seat.clip_ansi(line, 40)
                self.assertTrue(got.endswith("\x1b[0m"), repr(got))
                self.assertEqual(ANSI.sub("", got), ANSI.sub("", line), "넘지 않으면 글은 그대로")


class GlowViewTest(ViewTest):
    def setUp(self):
        super().setUp()
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        g = self.bin / "glow"
        g.write_text(FAKE_GLOW.format(python=sys.executable), encoding="utf-8")
        g.chmod(0o755)
        self.glow_log = self.tmp / "glow.jsonl"
        self.env["PATH"] = f"{self.bin}:/usr/bin:/bin"
        self.env["FAKE_GLOW_LOG"] = str(self.glow_log)

    def calls(self) -> list:
        if not self.glow_log.exists():
            return []
        return [json.loads(l) for l in self.glow_log.read_text(encoding="utf-8").splitlines() if l.strip()]

    def open_doc(self, text: str, cols: int = 90):
        wt = self.worktree("wt-doc", text)
        self.board(tracks=[self.track(wt)])
        v = self.view(cols=cols)
        self.assertIsNotNone(v.wait_text("[Finn 차례]"), v.text())
        v.send("tab", "enter")
        self.assertIsNotNone(v.wait_text("[설계서]"), v.text())
        return v


class Given_빈_값과_경계(GlowViewTest):
    def test_그림_줄이_없으면_glow를_한_번만_부른다(self):
        v = self.open_doc("# 제목\n\n본문 하나\n\n## 둘째\n본문 둘\n")
        self.assertIsNotNone(v.wait_text("GLOW:본문 둘"), v.text())
        v.pump(1.0)
        self.assertEqual(len(self.calls()), 1, self.calls())


class Given_실패_경로(GlowViewTest):
    def test_glow가_없으면_원문과_설치_안내_한_줄이_보인다(self):
        (self.bin / "glow").unlink()
        v = self.open_doc("# 원문 제목\n\n**굵게** 본문\n")
        self.assertIsNotNone(v.wait_text("서식을 보려면 glow가 필요하다: brew install glow"), v.text())
        self.assertIsNotNone(v.line("# 원문 제목"), v.text())
        self.assertIsNotNone(v.line("**굵게** 본문"), v.text())

    def test_glow가_실패하면_그_덩어리만_원문과_글_서식_실패다(self):
        v = self.open_doc("앞 덩어리\n\n![그림](x.png)\n\nFAILME 뒤 덩어리\n")
        self.assertIsNotNone(v.wait_text("글 서식 실패"), v.text())
        self.assertIsNotNone(v.line("GLOW:앞 덩어리"), v.text())
        self.assertIsNotNone(v.line("FAILME 뒤 덩어리"), v.text())
        self.assertIsNone(v.line("GLOW:FAILME"), v.text())


class Given_상태가_바뀐_뒤(GlowViewTest):
    def test_같은_너비로_다시_열면_glow를_다시_부르지_않는다(self):
        v = self.open_doc("# 캐시\n\n본문\n")
        self.assertIsNotNone(v.wait_text("GLOW:본문"), v.text())
        v.send("esc", "esc")
        self.assertIsNotNone(v.wait_for(lambda t: "[Finn 차례]" in t.splitlines()[0]), v.text())
        v.send("tab", "enter")
        self.assertIsNotNone(v.wait_text("GLOW:본문"), v.text())
        v.pump(1.0)
        self.assertEqual(len(self.calls()), 1, self.calls())

    def test_칸_너비가_바뀌면_glow를_다시_부른다(self):
        v = self.open_doc("# 너비\n\n본문\n", cols=90)
        self.assertIsNotNone(v.wait_text("GLOW:본문"), v.text())
        self.assertEqual([c["args"] for c in self.calls()], [["-s", "dark", "-w", "88", "-"]])
        v.resize(30, 60)
        got = v.wait_for(lambda t: len(self.calls()) >= 2, timeout=6)
        self.assertIsNotNone(got, self.calls())
        self.assertEqual(self.calls()[-1]["args"], ["-s", "dark", "-w", "58", "-"])


class Given_그_밖(GlowViewTest):
    def test_그림_줄_앞뒤_덩어리마다_glow를_s_dark_w_너비_빼기_2로_부른다(self):
        v = self.open_doc("앞 글\n\n![전체 구조](img/arch.png)\n\n뒤 글\n", cols=90)
        self.assertIsNotNone(v.wait_text("그림 1 · 전체 구조 · Enter로 보기"), v.text())
        self.assertIsNotNone(v.wait_text("GLOW:뒤 글"), v.text())
        calls = self.calls()
        self.assertEqual(len(calls), 2, calls)
        self.assertTrue(all(c["args"] == ["-s", "dark", "-w", "88", "-"] for c in calls), calls)
        self.assertIn("앞 글", calls[0]["stdin"])
        self.assertIn("뒤 글", calls[1]["stdin"])
        self.assertNotIn("img/arch.png", calls[0]["stdin"] + calls[1]["stdin"])
        rows = v.text().splitlines()
        idx = lambda w: next(i for i, l in enumerate(rows) if w in l)
        self.assertLess(idx("GLOW:앞 글"), idx("그림 1 · 전체 구조"))
        self.assertLess(idx("그림 1 · 전체 구조"), idx("GLOW:뒤 글"))

    def test_너비_40칸이면_화면에도_40칸을_넘는_줄이_없다(self):
        v = self.open_doc("WIDE 넓은 줄을 내는 덩어리\n", cols=40)
        got = v.wait_for(lambda t: "가가가" in t)
        self.assertIsNotNone(got, v.text())
        self.assertTrue(all(width(l) <= 40 for l in v.text().splitlines()), v.text())
        self.assertIn("…\x1b[0m".encode(), v.raw)

    def test_mermaid_블록은_끊지_않고_glow에_그대로_간다(self):
        block = "```mermaid\nflowchart LR\n  A[지휘] --> B[상태판]\n```"
        v = self.open_doc(f"# 그림 없는 mermaid\n\n{block}\n\n끝\n")
        self.assertIsNotNone(v.wait_text("GLOW:끝"), v.text())
        calls = self.calls()
        self.assertEqual(len(calls), 1, calls)
        self.assertIn(block, calls[0]["stdin"])


if __name__ == "__main__":
    unittest.main()
