"""seat-panel Step 2 — 질문 파일 읽기와 질문 명령 넷을 지운다 (AC-35).

질문 창고는 plannotator Inbox 하나다(ADR-003). 질문 파일은 사용자 기록이라 지우지 않고 읽지만 않는다.
파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from test_support import clean_env, run_seat

OLD_ARGS = {
    "ask": ["ask", "--track", "alpha", "--repo", "demo", "--title", "제목", "--question", "무엇을 고르나",
            "--option", "A", "가", "--option", "B", "나", "--recommend", "A", "--reason", "가가 낫다"],
    "answer": ["answer", "F1", "A"],
    "withdraw": ["withdraw", "F1", "--reason", "필요 없음"],
    "label": ["label"],
}


class QuestionDropTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="seat-qdrop-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.state = self.tmp / "state"
        self.state.mkdir()
        self.env = clean_env({"HOME": str(self.tmp), "SEAT_STATE_DIR": str(self.state)})


class Given_빈_값과_경계(QuestionDropTest):
    def test_질문_명령_넷은_인자_오류다(self):
        for cmd, args in OLD_ARGS.items():
            with self.subTest(cmd=cmd):
                r = run_seat(args, self.env, timeout=30)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn("invalid choice", r.stderr)


class Given_비정상_입력(QuestionDropTest):
    def test_질문_명령을_불러도_질문_파일이_생기지_않는다(self):
        for cmd, args in OLD_ARGS.items():
            with self.subTest(cmd=cmd):
                run_seat(args, self.env, timeout=30)
                self.assertFalse((self.state / "questions.jsonl").exists())
        self.assertEqual(list(self.state.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
