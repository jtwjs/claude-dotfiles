"""seat-panel Step 2 — 질문 파일에 열린 질문이 있어도 상태판은 읽지 않고 지우지 않는다 (AC-36).

`seat up`이 띄운 상태판을 그대로 쓴다. herdr · cc가 없으면 건너뛴다. 값은 모두 가짜. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import hashlib
import json
import time

from test_board_herdr import FAST, BoardTest

QUICK = ("--timeout-min", "0.05")  # 3초
OPEN_ASK = {"type": "ask", "label": "F1", "at": "2026-12-06T00:00:00+09:00", "track": "alpha", "repo": "demo",
            "title": "멈추는 질문", "question": "무엇을 고르나", "options": [{"key": "A", "text": "가"}],
            "recommend": "A", "reason": "가가 낫다", "blocks": True}


class Given_상태가_바뀐_뒤(BoardTest):
    def test_열린_질문이_있어도_상태판은_답_대기로_보지_않고_파일을_그대로_둔다(self):
        path = self.s.state / "questions.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(OPEN_ASK, ensure_ascii=False) + "\n", encoding="utf-8")
        before = (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
        self.up(*QUICK, *FAST)
        self.track()
        lines = self.s.wait_for(self.wake_lines, timeout=15)
        self.assertTrue(lines, "질문 파일의 열린 질문이 깨움을 막으면 안 된다: " + str(self.s.fake_lines()))
        self.assertRegex(lines[0], r"^IN: \[seat\] timeout alpha-verify=idle/\d+m$")
        self.assertNotIn("답 대기", self.track_line("alpha") or "", self.board_text())
        self.assertNotIn("F1", self.board_text())
        self.assertEqual([n for n in self.notes() if n["title"] == "결정 대기"], [], self.notes())
        model = json.loads((self.s.state / "board.json").read_text(encoding="utf-8"))
        self.assertEqual([f for f in model["finn"] if f.get("kind") == "question"], [], model["finn"])
        time.sleep(1)
        self.assertTrue(path.exists(), "질문 파일을 지우면 안 된다")
        self.assertEqual((hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns), before)


if __name__ == "__main__":
    import unittest
    unittest.main()
