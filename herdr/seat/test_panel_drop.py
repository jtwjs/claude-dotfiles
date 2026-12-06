"""seat-panel Step 1 — 보는 칸의 설계서 탭 · 그림 변환 · glow와 그 설치 줄을 걷는다 (AC-1 · AC-2).

설계서 보기는 plannotator로 갔다(ADR-003). 파일 글을 읽어 판정한다. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEAT = (HERE / "seat.py").read_text(encoding="utf-8")
README = (HERE.parent.parent / "README.md").read_text(encoding="utf-8")


class Given_빈_값과_경계(unittest.TestCase):
    def test_README에_보는_칸_그림_설치_줄이_없다(self):
        for word in ("glow", "librsvg", "mermaid-cli", "chrome-headless-shell", "puppeteer"):
            with self.subTest(word=word):
                self.assertNotIn(word, README)


class Given_실패_경로(unittest.TestCase):
    def test_seat_py가_glow_mmdc_rsvg_convert를_부르지_않는다(self):
        for word in ("glow", "mmdc", "rsvg-convert", "rsvg", "mermaid", "DESIGN-DOC"):
            with self.subTest(word=word):
                self.assertIsNone(re.search(re.escape(word), SEAT, re.IGNORECASE),
                                  f"seat.py에 {word!r}가 남았다")


class Given_상태가_바뀐_뒤(unittest.TestCase):
    def test_seat_py에_Kitty_그림_신호가_없다(self):
        for pat in (r"\\x1b_G", r"\\033_G", r"kitty", r"_PNG_SIG", r"base64"):
            with self.subTest(pat=pat):
                self.assertIsNone(re.search(pat, SEAT, re.IGNORECASE), f"seat.py에 {pat!r}가 남았다")


if __name__ == "__main__":
    unittest.main()
