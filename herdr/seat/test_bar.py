"""Step 6 — 탭 줄 명령 `seat.py bar` (AC-9 탭 줄 부분).

board.json만 읽고 herdr를 부르지 않는다. 상태 폴더는 테스트마다 임시 폴더. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

from test_support import clean_env, run_seat

FAKE_HERDR = """#!/bin/sh
echo "$@" >> "$FAKE_HERDR_LOG"
exit 1
"""


def model(at: float, finn: int = 2, today: int = 3) -> dict:
    return {"at": at, "conductor": {"name": "c", "state": "idle"}, "wakes": {"today": today, "idle": 0, "unknown": 0},
            "finn": [{"kind": "question", "label": f"F{i + 1}", "track": "t", "title": "x", "blocks": False}
                     for i in range(finn)],
            "tracks": [], "cleanup": None, "gh": {"ok": True, "last_ok": at}, "warnings": [], "repo_prefixes": []}


class 탭_줄_bar(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="seat-bar-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.dir), True)
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        herdr = self.bin / "herdr"
        herdr.write_text(FAKE_HERDR)
        herdr.chmod(0o755)
        self.herdr_log = self.dir / "herdr.log"
        env = clean_env({"SEAT_STATE_DIR": str(self.dir / "state"), "FAKE_HERDR_LOG": str(self.herdr_log),
                         "PATH": f"{self.bin}:{os.environ.get('PATH', '')}"})
        env.pop("HERDR_ENV", None)
        self.env = env
        (self.dir / "state").mkdir()
        self.board = self.dir / "state" / "board.json"

    def bar(self):
        r = run_seat(["bar"], self.env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.herdr_log.exists(), "bar는 herdr를 부르지 않는다")
        return r.stdout.strip()

    def test_board_json이_없으면_bar가_seat_대시를_낸다(self):
        self.assertEqual(self.bar(), "seat -")

    def test_깨진_board_json이면_bar가_seat_대시를_낸다(self):
        for text in ("{반쯤", "[]", json.dumps({"at": "어제"})):
            self.board.write_text(text, encoding="utf-8")
            self.assertEqual(self.bar(), "seat -", text)

    def test_오래된_board_json이면_bar에_상태판_몇_분_전이_붙는다(self):
        at = time.time() - 180
        self.board.write_text(json.dumps(model(at)), encoding="utf-8")
        self.assertEqual(self.bar(), f"Finn 2 · 깨움 3 · {datetime.fromtimestamp(at).strftime('%H:%M')} · 상태판 3분 전")

    def test_bar는_herdr를_부르지_않고_Finn_깨움_한_줄을_낸다(self):
        at = time.time() - 1
        self.board.write_text(json.dumps(model(at, finn=0, today=5)), encoding="utf-8")
        self.assertEqual(self.bar(), f"Finn 0 · 깨움 5 · {datetime.fromtimestamp(at).strftime('%H:%M')}")


if __name__ == "__main__":
    unittest.main()
