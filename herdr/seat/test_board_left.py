"""seat-panel Step 6 — 왼쪽 상태판: Finn 차례를 빼고 트랙 줄 아래 「⏸ <사유>」 (AC-4 · AC-5).

Finn 차례는 오른쪽 칸으로 갔다(ADR-003). 모형은 test_core_board_render의 것을 쓴다. 값은 모두 가짜. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import unittest

import seat
from test_core_board_render import LAST_OK, MODEL, lines_of, model, width_of

DEMO_V = dict(MODEL["tracks"][0])
DEMO_I = dict(MODEL["tracks"][0], role="impl", state="idle")
OTHER = {"track": "claude-harness-lrn", "role": "verify", "state": "idle", "phase": "설계 중", "waiting": False,
         "minutes": 1}


class Given_빈_값과_경계(unittest.TestCase):
    def test_왼쪽_상태판에_Finn_차례_줄이_없다(self):
        for m in (model(), model(finn=[]), model(gh={"ok": False, "last_ok": LAST_OK})):
            text = "\n".join(lines_of(m, 120))
            for word in ("Finn 차례", "F2", "설계서 그리기", "claude-harness#186", "정리 줄", "gh 확인 실패",
                         "claude-dotfiles-demo-impl  4분"):
                self.assertNotIn(word, text)
        lines = lines_of(model())
        self.assertTrue(any("demo 검증" in l for l in lines), lines)
        self.assertTrue(any(l.startswith("정리") for l in lines), lines)


class Given_비정상_입력(unittest.TestCase):
    def test_blocked_칸이_없거나_비면_기다림_줄이_없다(self):
        for blocked in ("없음", [], None):
            with self.subTest(blocked=blocked):
                t = dict(DEMO_V)
                if blocked != "없음":
                    t["blocked"] = blocked
                self.assertFalse(any("⏸" in l for l in lines_of(model(tracks=[t]))))


class Given_상태가_바뀐_뒤(unittest.TestCase):
    def test_트랙_묶음_마지막_줄_아래에_기다림_줄이_사유마다_있다(self):
        tracks = [dict(DEMO_V, blocked=["lrn 머지 대기"]), dict(DEMO_I, blocked=["lrn 머지 대기", "사용자 답 대기"]),
                  dict(OTHER)]
        lines = lines_of(model(tracks=tracks), 80)
        v = next(i for i, l in enumerate(lines) if "demo 검증" in l)
        im = next(i for i, l in enumerate(lines) if "demo 구현" in l)
        o = next(i for i, l in enumerate(lines) if "lrn 검증" in l)
        self.assertEqual(lines[im + 1], "   ⏸ lrn 머지 대기")
        self.assertEqual(lines[im + 2], "   ⏸ 사용자 답 대기")
        self.assertEqual(sum(1 for l in lines if "⏸" in l), 2, "같은 사유는 한 번")
        self.assertLess(v, im)
        self.assertEqual(o, im + 3, "다음 트랙 줄은 기다림 줄 뒤")
        long = [dict(DEMO_V, blocked=["아주 긴 기다림 사유가 칸을 넘어가도록 계속 이어진다 " * 3])]
        for l in lines_of(model(tracks=long), 40):
            self.assertLessEqual(width_of(l), 40, l)


if __name__ == "__main__":
    unittest.main()
