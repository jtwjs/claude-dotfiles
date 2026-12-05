"""Step 17 — 뒤 PR 리뷰 1회차 수정: 바깥 글의 터미널 신호 거르기 · SVG 캐시 원자 쓰기 · 그림 신호 끝까지 쓰기.

AC-20 · AC-23 · AC-24 보강. 코어 `safe_term`은 그대로 부르고, 셸 부분은 pty의 `seat.py view`에 가짜 glow ·
가짜 rsvg-convert를 준다. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import base64
import os
import re
import signal
import struct
import sys
import time
import unittest
import zlib

from test_view_images import DOC_DIR, ImageViewTest, kitty_images
from test_view_app import ask, q_item
from test_view_design import GlowViewTest
from test_support import KEY

try:
    import seat
except ImportError:  # 구현 전(RED)에는 테스트마다 실패로 보이게 한다
    seat = None

OSC52 = "\x1b]52;c;ZXZpbA==\x07"
TITLE = "\x1b]0;EVILTITLE\x07"

# 느린 가짜 rsvg-convert: 플래그 파일이 있으면 PNG 머리만 쓰고 5초 잡은 뒤 같은 손잡이로 나머지를 쓴다
SLOW_RSVG = """#!{python}
import json, os, sys, time
a = sys.argv[1:]
with open(os.environ["FAKE_RSVG_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({{"args": a}}, ensure_ascii=False) + "\\n")
out = a[a.index("-o") + 1]
data = open(os.environ["FAKE_RSVG_PNG"], "rb").read()
with open(out, "wb") as f:
    if os.path.exists(os.environ["FAKE_RSVG_SLOW"]):
        f.write(data[:29])
        f.flush()
        time.sleep(5)
        f.write(data[29:])
    else:
        f.write(data)
"""


def noise_png(w: int, h: int) -> bytes:
    """압축이 안 되는 큰 PNG(그림 신호가 pty 버퍼를 넘게)."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + os.urandom(w * 3) for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 0)) + chunk(b"IEND", b""))


class 신호_거르기(unittest.TestCase):
    def test_신호가_없는_글은_그대로고_탭은_빈칸으로_편다(self):
        self.assertEqual(seat.safe_term(""), "")
        self.assertEqual(seat.safe_term("한글 abc · 표 | 값"), "한글 abc · 표 | 값")
        self.assertEqual(seat.safe_term("a\tb"), "a   b")

    def test_색과_링크만_남고_클립보드_제목_커서_그림_신호와_제어_글자는_지운다(self):
        color = "\x1b[1;38;5;99m굵게\x1b[0m"
        link = "\x1b]8;;https://example.com\x1b\\링크\x1b]8;;\x1b\\"
        self.assertEqual(seat.safe_term(color), color)
        self.assertEqual(seat.safe_term(link), link)
        bad = (OSC52 + TITLE + "\x1b[2J\x1b[H\x1b[10;5H\x1b_Ga=T,f=100;QUFB\x1b\\"
               + "\x1bP1$r0m\x1b\\" + "\x1bc" + "\x07\x08\r\x00\x7f")
        self.assertEqual(seat.safe_term("앞" + bad + "뒤"), "앞뒤")
        self.assertEqual(seat.safe_term(color + OSC52 + link), color + link)



_ALLOWED = re.compile(r"\x1b\[[0-9;]*m|\x1b\]8;[\x20-\x3a\x3c-\x7e]*;[\x20-\x7e]*(?:\x07|\x1b\\)")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def left_controls(out: str) -> list:
    """남겨도 되는 신호(SGR · 보이는 글자만 든 OSC 8)를 빼고 남은 제어 글자(C0 · DEL · C1)."""
    return _CONTROL.findall(_ALLOWED.sub("", out))


class 신호_거르기_2회차(unittest.TestCase):
    """step 18 — 리뷰 2회차: 8비트 제어 글자 · 링크 칸 안 제어 글자 · 정규식 시간."""

    def test_보통_글자와_라틴_글자는_그대로다(self):
        for text in ("café · naïve ¡ ¿ ©", "한글 표 | 값 ✓ 😀", "\u00a0앞뒤"):
            with self.subTest(text=text):
                self.assertEqual(seat.safe_term(text), text)

    def test_8비트_제어_글자는_지운다(self):
        self.assertEqual(seat.safe_term("a\u009b2J\u009b10;5Hb"), "a2J10;5Hb")
        self.assertEqual(seat.safe_term("a\u009d52;c;ZXZpbA==\u009cb"), "a52;c;ZXZpbA==b")
        self.assertEqual(seat.safe_term("a\u0090q\u009c\u009fG\u009c\u0085b"), "aqGb")
        self.assertEqual(seat.safe_term("x\u0080\u009fy"), "xy")

    def test_링크_칸_안에_제어_글자가_있으면_링크로_남기지_않는다(self):
        for bad in ("\x1b]8;;\u009c\u009d52;c;ZXZpbA==\x07x",
                    "\x1b]8;;a\x18\u009d52;c;ZXZpbA==\x07x",
                    "\x1b]8;;\r\n\x08\x05http://x\x07L",
                    "\x1b]8;id=\u009b2J;http://x\x1b\\L"):
            with self.subTest(bad=bad):
                got = seat.safe_term(bad)
                self.assertEqual(left_controls(got), [], repr(got))
                self.assertNotIn("\x1b]52", got)
        link = "\x1b]8;id=a:b;https://example.com/x?y=1\x1b\\링크\x1b]8;;\x1b\\"
        self.assertEqual(seat.safe_term(link), link)

    def test_끝맺지_않은_링크_머리에_세미콜론이_많아도_빨리_거른다(self):
        import time as _t
        for tail in ("", "\x1b", "x" * 10):
            with self.subTest(tail=repr(tail)):
                s = "\x1b]8;" + ";" * 50000 + tail
                start = _t.perf_counter()
                got = seat.safe_term(s)
                took = _t.perf_counter() - start
                self.assertLess(took, 0.2, f"{took:.3f}s")
                self.assertEqual(left_controls(got), [], repr(got[:80]))

class Given_바깥_글(GlowViewTest):
    def test_설계서에_든_클립보드_신호는_glow가_있든_없든_화면에_나가지_않는다(self):
        for glow in (True, False):
            with self.subTest(glow=glow):
                if not glow:
                    (self.bin / "glow").unlink()
                wt = self.worktree(f"wt-esc-{glow}", f"# 신호\n\n앞글 {OSC52}{TITLE} 뒤글\n")
                self.board(tracks=[self.track(wt)])
                v = self.view()
                self.assertIsNotNone(v.wait_text("[Finn 차례]"), v.text())
                v.send("tab", "enter")
                self.assertIsNotNone(v.wait_text("뒤글"), v.text())
                v.pump(1.0)
                self.assertNotIn(b"\x1b]52;", v.raw)
                self.assertNotIn(b"EVILTITLE\x07", v.raw)
                self.assertNotIn(b"\x1b]0;", v.raw)

    def test_질문_글에_든_신호도_Finn_차례_탭에_나가지_않는다(self):
        self.questions(ask("F1", "제목" + OSC52, [("A", "가" + TITLE), ("B", "나")], "A", "이유" + OSC52))
        self.board(finn=[q_item("F1", "제목" + OSC52)])
        v = self.view()
        self.assertIsNotNone(v.wait_text("답: 지휘 채팅에 「F1 A」"), v.text())
        v.pump(1.0)
        self.assertNotIn(b"\x1b]52;", v.raw)
        self.assertNotIn(b"\x1b]0;", v.raw)


class SlowSvgTest(ImageViewTest):
    def setUp(self):
        super().setUp()
        (self.bin / "rsvg-convert").write_text(SLOW_RSVG.format(python=sys.executable), encoding="utf-8")
        self.slow = self.tmp / "slow.flag"
        self.slow.write_text("1")
        self.env["FAKE_RSVG_SLOW"] = str(self.slow)

    def kill_mid_convert(self):
        v = self.doc_with("img/b.svg", {f"{DOC_DIR}/img/b.svg": b"<svg><text>ok</text></svg>"})
        v.send("enter")
        self.assertIsNotNone(v.wait_for(lambda t: len(self.rsvg_calls()) == 1, timeout=5), "변환이 시작되지 않았다")
        time.sleep(0.5)
        v.proc.send_signal(signal.SIGTERM)
        self.assertIsNotNone(v.wait_exit(), "끝나지 않았다")
        time.sleep(0.5)
        img = self.state / "img"
        return sorted(p.name for p in img.iterdir()) if img.exists() else []


class Given_끊긴_변환(SlowSvgTest):
    def test_변환_중_보는_칸이_끝나면_캐시에_파일이_남지_않는다(self):
        self.assertEqual(self.kill_mid_convert(), [])

    def test_끊긴_변환_뒤_다시_Enter면_다시_변환해_그린다(self):
        self.kill_mid_convert()
        self.slow.unlink()
        v = self.view()
        self.assertIsNotNone(v.wait_text("[Finn 차례]"), v.text())
        v.send("tab", "enter")
        self.assertIsNotNone(v.wait_text("그림 1 · 구조 · Enter로 보기"), v.text())
        v.send("enter")
        self.assertIsNotNone(v.wait_for(lambda t: len(kitty_images(v.raw)) == 1), v.raw[-300:])
        self.assertEqual(len(self.rsvg_calls()), 2, self.rsvg_calls())
        img = kitty_images(v.raw)[0]
        self.assertEqual(base64.b64decode(b"".join(img["data"])), self.rsvg_png.read_bytes())


class Given_큰_그림(ImageViewTest):
    def test_그림을_쓰는_중_칸_크기가_바뀌어도_그림_신호가_끝까지_나간다(self):
        png = noise_png(400, 400)
        v = self.doc_with("img/big.png", {f"{DOC_DIR}/img/big.png": png})
        os.write(v.master, KEY["enter"])  # send는 뒤에 읽어 그림을 다 비운다 — 읽지 않고 누른다
        time.sleep(0.6)  # 읽지 않는다 — pty가 차서 그림 쓰기가 막힌 동안 크기를 바꾼다
        for rows, cols in ((28, 86), (26, 82), (30, 90)):
            v.resize(rows, cols)
            time.sleep(0.2)

        def done(_):
            imgs = kitty_images(v.raw)
            return imgs and imgs[-1]["m"][-1] == b"0" and v.proc.poll() is None
        self.assertIsNotNone(v.wait_for(done, timeout=15), len(v.raw))
        v.pump(1.0)
        imgs = kitty_images(v.raw)
        # 첫 덩어리에서 끊긴 그림은 ESC \\로 닫히지 않아 kitty_images에 안 잡힌다 — 시작 신호 수로 센다
        self.assertEqual(v.raw.count(b"\x1b_Ga=T,"), len(imgs), "끝나지 않은 그림 신호가 있다")
        self.assertTrue(all(i["m"][-1] == b"0" for i in imgs), [(len(i["data"]), i["m"][-1]) for i in imgs])
        for i in imgs:
            self.assertEqual(base64.b64decode(b"".join(i["data"])), png)


if __name__ == "__main__":
    unittest.main()
