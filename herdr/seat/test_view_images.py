"""Step 14 — 보는 칸 그림(PNG · SVG)을 Kitty 그래픽으로 그리기. AC-23 · AC-24 · AC-25.

코어 `image_path` · `png_size` · `fit_cells` · `kitty_chunks`는 그대로 부르고, 셸 부분은 pty의 `seat.py view`에
가짜 glow · 가짜 rsvg-convert를 PATH로 준다. 가짜 rsvg-convert는 받은 인자를 FAKE_RSVG_LOG에 적고 준비한 PNG를 `-o` 자리에 복사한다.
worktree는 임시 git 레포다(그림 경로를 worktree 루트 안으로 판정한다). 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import unittest
import zlib
from pathlib import Path

from test_view_design import GlowViewTest

try:
    import seat
except ImportError:  # 구현 전(RED)에는 테스트마다 실패로 보이게 한다
    seat = None

FAKE_RSVG = """#!{python}
import json, os, shutil, sys
a = sys.argv[1:]
with open(os.environ["FAKE_RSVG_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({{"args": a}}, ensure_ascii=False) + "\\n")
src, out = a[-1], a[a.index("-o") + 1]
if "FAILSVG" in open(src, encoding="utf-8").read():
    sys.exit(1)
shutil.copyfile(os.environ["FAKE_RSVG_PNG"], out)
"""

KITTY_ANY = re.compile(rb"\x1b_G([^;\x1b]*)(?:;([A-Za-z0-9+/=]*))?\x1b\\")
KITTY_DELETE = b"\x1b_Ga=d\x1b\\"


def make_png(w: int, h: int) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\x80\x40\x20" * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def kitty_images(raw: bytes) -> list:
    """출력 안 Kitty 그림마다 (c, r, 덩어리 데이터 목록, m 값 목록)."""
    out, cur = [], None
    for m in KITTY_ANY.finditer(raw):
        keys = dict(kv.split(b"=", 1) for kv in m.group(1).split(b",") if b"=" in kv)
        if keys.get(b"a") == b"T":
            cur = {"c": int(keys[b"c"]), "r": int(keys[b"r"]), "data": [m.group(2) or b""], "m": [keys.get(b"m")]}
            out.append(cur)
        elif cur is not None and b"m" in keys and b"a" not in keys:
            cur["data"].append(m.group(2) or b"")
            cur["m"].append(keys[b"m"])
            if keys[b"m"] == b"0":
                cur = None
    return out


class 그림_코어(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp(prefix="seat-img-")).resolve()
        self.addCleanup(__import__("shutil").rmtree, str(self.tmp), True)
        self.root = self.tmp / "wt"
        (self.root / "docs" / "f").mkdir(parents=True)
        (self.root / "img").mkdir()
        self.doc = self.root / "docs" / "f" / "DESIGN-DOC.md"
        self.doc.write_text("# 문서\n", encoding="utf-8")
        (self.root / "docs" / "f" / "a.png").write_bytes(make_png(4, 2))

    def test_칸이_좁아도_그림_칸_수는_1_이상이고_비율을_지킨다(self):
        for (w, h, cols, rows) in [(1600, 100, 3, 1), (100, 1600, 1, 1), (1, 1, 1, 1)]:
            with self.subTest(img=(w, h), cells=(cols, rows)):
                c, r = seat.fit_cells(w, h, cols, rows, 10, 20)
                self.assertGreaterEqual(c, 1)
                self.assertGreaterEqual(r, 1)
                self.assertLessEqual(c, cols)
                self.assertLessEqual(r, rows)
        for (w, h) in [(1600, 800), (100, 1000), (800, 800)]:
            with self.subTest(img=(w, h)):
                c, r = seat.fit_cells(w, h, 80, 30, 10, 20)
                self.assertTrue(c == 80 or r == 30, (c, r))
                self.assertLessEqual(c, 80)
                self.assertLessEqual(r, 30)
                got, want = (c * 10) / (r * 20), w / h
                self.assertLess(abs(got - want) / want, 0.2, (c, r))

    def test_PNG가_아닌_파일은_크기를_None으로_본다(self):
        self.assertEqual(seat.png_size(make_png(7, 3)), (7, 3))
        for data in (b"", b"GIF89a\x01\x00\x01\x00", b"\x89PNG\r\n\x1a\n", b"<svg></svg>"):
            with self.subTest(data=data):
                self.assertIsNone(seat.png_size(data))

    def test_URL과_절대_경로_그림은_worktree_밖이다(self):
        doc, root = str(self.doc), str(self.root)
        for link in ("https://example.com/a.png", "file:///etc/a.png", "/etc/hosts", "../../../outside.png"):
            with self.subTest(link=link):
                self.assertEqual(seat.image_path(doc, link, root), (None, "outside"))
        self.assertEqual(seat.image_path(doc, "a.png", root),
                         (os.path.realpath(str(self.root / "docs" / "f" / "a.png")), "ok"))
        self.assertEqual(seat.image_path(doc, "없는.png", root), (None, "missing"))

    def test_링크가_밖을_가리키는_그림은_worktree_밖이다(self):
        outside = self.tmp / "outside.png"
        outside.write_bytes(make_png(2, 2))
        os.symlink(str(outside), str(self.root / "docs" / "f" / "link.png"))
        self.assertEqual(seat.image_path(str(self.doc), "link.png", str(self.root)), (None, "outside"))


class ImageViewTest(GlowViewTest):
    def setUp(self):
        super().setUp()
        self.rsvg_log = self.tmp / "rsvg.jsonl"
        self.rsvg_png = self.tmp / "rsvg-out.png"
        self.rsvg_png.write_bytes(make_png(300, 150))
        r = self.bin / "rsvg-convert"
        r.write_text(FAKE_RSVG.format(python=sys.executable), encoding="utf-8")
        r.chmod(0o755)
        self.env["FAKE_RSVG_LOG"] = str(self.rsvg_log)
        self.env["FAKE_RSVG_PNG"] = str(self.rsvg_png)

    def rsvg_calls(self) -> list:
        if not self.rsvg_log.exists():
            return []
        return [json.loads(l) for l in self.rsvg_log.read_text(encoding="utf-8").splitlines() if l.strip()]

    def doc_with(self, link: str, files: dict, cols: int = 90, rows: int = 30):
        """설계서에 그림 줄 하나(link)와 파일들(worktree 기준 상대 경로 → 바이트)을 두고 설계서 탭을 연다."""
        wt = self.worktree("wt-img", f"# 그림 문서\n\n앞 글\n\n![구조]({link})\n\n뒤 글\n")
        for rel, data in files.items():
            p = wt / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        subprocess.run(["git", "init", "-q", str(wt)], check=True, capture_output=True)
        self.board(tracks=[self.track(wt)])
        v = self.view(cols=cols, rows=rows)
        self.assertIsNotNone(v.wait_text("[Finn 차례]"), v.text())
        v.send("tab", "enter")
        self.assertIsNotNone(v.wait_text("그림 1 · 구조 · Enter로 보기"), v.text())
        self.wt = wt
        return v

    def assert_no_kitty(self, v):
        self.assertEqual(kitty_images(v.raw), [], "Kitty 그림 신호가 나가면 안 된다")


DOC_DIR = "docs/feat-2026-12-05"


class Given_실패_경로(ImageViewTest):
    def test_rsvg_convert가_없으면_설치_안내_한_줄이고_SVG_원문은_안_보인다(self):
        (self.bin / "rsvg-convert").unlink()
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><text>SVGSECRET</text></svg>'
        v = self.doc_with("img/b.svg", {f"{DOC_DIR}/img/b.svg": svg})
        v.send("enter")
        self.assertIsNotNone(v.wait_text("SVG를 그리려면 rsvg-convert가 필요하다: brew install librsvg"), v.text())
        self.assertNotIn(b"SVGSECRET", v.raw)
        self.assert_no_kitty(v)

    def test_변환이_실패하면_그림_변환_실패_한_줄이다(self):
        v = self.doc_with("img/b.svg", {f"{DOC_DIR}/img/b.svg": b"<svg><text>FAILSVG</text></svg>"})
        v.send("enter")
        self.assertIsNotNone(v.wait_text("그림 변환 실패: img/b.svg"), v.text())
        self.assertEqual(len(self.rsvg_calls()), 1, self.rsvg_calls())
        self.assert_no_kitty(v)

    def test_없는_그림은_그림_파일_없음_한_줄이다(self):
        v = self.doc_with("img/none.png", {})
        v.send("enter")
        self.assertIsNotNone(v.wait_text("그림 파일 없음: img/none.png"), v.text())
        self.assert_no_kitty(v)


class Given_상태가_바뀐_뒤(ImageViewTest):
    def test_두_번째_Enter에는_rsvg_convert를_다시_부르지_않는다(self):
        v = self.doc_with("img/b.svg", {f"{DOC_DIR}/img/b.svg": b"<svg><text>ok</text></svg>"})
        v.send("enter")
        self.assertIsNotNone(v.wait_for(lambda t: len(kitty_images(v.raw)) == 1), v.raw[-300:])
        v.send("space")
        self.assertIsNotNone(v.wait_text("그림 1 · 구조 · Enter로 보기"), v.text())
        v.send("enter")
        self.assertIsNotNone(v.wait_for(lambda t: len(kitty_images(v.raw)) == 2), v.raw[-300:])
        self.assertEqual(len(self.rsvg_calls()), 1, self.rsvg_calls())

    def test_키를_누르면_지우는_신호가_나가고_글_화면으로_돌아온다(self):
        v = self.doc_with("img/a.png", {f"{DOC_DIR}/img/a.png": make_png(200, 100)})
        v.send("enter")
        self.assertIsNotNone(v.wait_for(lambda t: len(kitty_images(v.raw)) == 1), v.raw[-300:])
        self.assertNotIn(KITTY_DELETE, v.raw)
        v.send("j")
        self.assertIsNotNone(v.wait_for(lambda t: KITTY_DELETE in v.raw and "그림 1 · 구조" in t), v.text())
        self.assertIn("[설계서]", self.header(v))
        self.assertIsNotNone(v.line("뒤 글"), v.text())


class Given_그_밖(ImageViewTest):
    def test_PNG는_변환_없이_Kitty_신호가_칸_크기와_함께_나간다(self):
        png = make_png(200, 100)
        v = self.doc_with("img/a.png", {f"{DOC_DIR}/img/a.png": png}, cols=90, rows=30)
        v.send("enter")
        self.assertIsNotNone(v.wait_for(lambda t: len(kitty_images(v.raw)) == 1), v.raw[-300:])
        img = kitty_images(v.raw)[0]
        self.assertTrue(1 <= img["c"] <= 90 and 1 <= img["r"] <= 30, img)
        self.assertEqual(img["m"][-1], b"0")
        self.assertTrue(all(m == b"1" for m in img["m"][:-1]), img["m"])
        self.assertTrue(all(len(d) <= 4096 for d in img["data"]), [len(d) for d in img["data"]])
        self.assertEqual(base64.b64decode(b"".join(img["data"])), png)
        self.assertEqual(self.rsvg_calls(), [])

    def test_SVG는_rsvg_convert_한_번_뒤_Kitty_신호가_나간다(self):
        svg = b"<svg><text>ok</text></svg>"
        v = self.doc_with("img/b.svg", {f"{DOC_DIR}/img/b.svg": svg})
        v.send("enter")
        self.assertIsNotNone(v.wait_for(lambda t: len(kitty_images(v.raw)) == 1), v.raw[-300:])
        calls = self.rsvg_calls()
        self.assertEqual(len(calls), 1, calls)
        cache = self.state / "img" / (hashlib.sha256(svg).hexdigest() + ".png")
        src = os.path.realpath(str(self.wt / DOC_DIR / "img" / "b.svg"))
        args = calls[0]["args"]
        self.assertEqual(args[:3], ["-w", "1600", "-o"], args)
        out = Path(os.path.realpath(args[3]))  # step 17: 같은 img/ 폴더 임시 파일(.으로 시작)에 쓰고 캐시 이름으로 옮긴다
        self.assertEqual(out.parent, Path(os.path.realpath(str(cache.parent))), args)
        self.assertTrue(out.name.startswith(".") and out.name.endswith(".png"), args)
        self.assertEqual(cache.read_bytes(), self.rsvg_png.read_bytes())
        self.assertEqual(sorted(p.name for p in cache.parent.iterdir()), [cache.name], "임시 파일이 남으면 안 된다")
        self.assertEqual(os.path.realpath(args[4]), src, args)
        self.assertEqual(len(args), 5, args)
        img = kitty_images(v.raw)[0]
        self.assertEqual(base64.b64decode(b"".join(img["data"])), self.rsvg_png.read_bytes())

    def test_worktree_밖_그림은_신호를_내지_않고_파일을_열지_않는다(self):
        outside = self.tmp / "outside.png"
        os.mkfifo(str(outside))  # 열면 막힌다 — 보는 칸이 열었다면 안내 줄이 나오지 않는다
        rel = os.path.relpath(str(outside), str(self.tmp / "wt-img" / DOC_DIR))
        v = self.doc_with(rel, {})
        v.send("enter")
        self.assertIsNotNone(v.wait_text("worktree 밖 그림"), v.text())
        self.assert_no_kitty(v)
        self.assertEqual(self.rsvg_calls(), [])


if __name__ == "__main__":
    unittest.main()
