"""바깥 글의 터미널 신호 거르기(seat-view Step 17에서, seat-panel Step 1이 설계서 · 그림 테스트를 걷었다).

코어 `safe_term`은 그대로 부르고, 셸 부분은 pty의 `seat.py view`를 쓴다. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import re
import time
import unittest

from test_panel_app import PanelTest
from test_panel_render import MODEL

try:
    import seat
except ImportError:  # 구현 전(RED)에는 테스트마다 실패로 보이게 한다
    seat = None

OSC52 = "\x1b]52;c;ZXZpbA==\x07"
TITLE = "\x1b]0;EVILTITLE\x07"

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

class Given_바깥_글(PanelTest):
    def test_질문_글에_든_신호도_오른쪽_칸에_나가지_않는다(self):
        finn = [dict(f, prompt=f["prompt"] + OSC52 + TITLE) if "prompt" in f else f for f in MODEL["finn"]]
        threads = [dict(t, name=t["name"] + OSC52) for t in MODEL["threads"]]
        self.board(finn=finn, threads=threads)
        v = self.view()
        self.assertIsNotNone(v.wait_text("채점 기준"), v.text())
        v.pump(1.0)
        self.assertNotIn(b"\x1b]52;", v.raw)
        self.assertNotIn(b"\x1b]0;", v.raw)


if __name__ == "__main__":
    unittest.main()
