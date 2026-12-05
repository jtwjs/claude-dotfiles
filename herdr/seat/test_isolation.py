"""테스트 격리 지킴 — seat.py가 읽는 SEAT_* 경로 환경 변수를 공용 테스트 준비 둘이 모두 임시 경로로 둔다.

새 SEAT_* 변수를 더했는데 테스트 준비에 빠지면, 테스트가 그 변수의 기본값(사용자 홈의 실제 파일)을 읽거나 쓴다.
2026-12-05 실측: 지휘 설정 변수가 GuardTest에 빠져 상태판 바퀴가 사용자 지휘 설정을 읽고 진짜 gh를 불렀다.
파이썬 3.9에서도 돈다. herdr가 없어도 돈다.
"""
from __future__ import annotations

import os
import re
import unittest
from pathlib import Path

import test_guards

HERE = Path(__file__).resolve().parent
NAMES = sorted(set(re.findall(r'environ\.get\("(SEAT_[A-Z_]+)"', (HERE / "seat.py").read_text(encoding="utf-8"))))


class 테스트_격리(unittest.TestCase):
    def test_seat_py가_읽는_SEAT_변수를_찾는다(self):
        self.assertIn("SEAT_STATE_DIR", NAMES, "찾는 꼴이 seat.py와 어긋났다")

    def test_herdr_시험_세션은_SEAT_변수를_모두_임시_경로로_둔다(self):
        src = (HERE / "test_support.py").read_text(encoding="utf-8")
        self.assertEqual([n for n in NAMES if f'"{n}":' not in src], [], "HerdrSession.seat_env에 더한다")

    def test_GuardTest는_SEAT_변수를_모두_임시_경로로_둔다(self):
        class T(test_guards.GuardTest):
            def runTest(self):
                pass
        t = T()
        t.setUp()
        self.addCleanup(t.doCleanups)
        root = str(t.root)
        self.assertEqual([n for n in NAMES if not os.environ.get(n, "").startswith(root)], [],
                         "test_guards.GuardTest.setUp · ENV_KEYS에 더한다")


if __name__ == "__main__":
    unittest.main()
