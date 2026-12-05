"""Step 2 — 상태판 판정 코어(입출력 없음): 상태 구간 · 알림 · 시간 초과 · 지휘 깨우기 미룸.

AC-8 · AC-9 · AC-10 · AC-13의 판정 부분. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import unittest
from datetime import datetime

try:
    import seat
except ImportError:  # 구현 전(RED)에는 테스트마다 실패로 보이게 한다
    seat = None

B = 1_700_000_000  # 기준 시각(epoch 초)


def ag(name, status, pane=None):
    """herdr `agent list` 응답의 에이전트 하나(가짜 값)."""
    d = {"agent": "claude", "pane_id": pane or f"w1:{name or 'x'}", "tab_id": "w1:t2",
         "workspace_id": "w1", "state_change_seq": 1, "cwd": "/tmp/fake/wt"}
    if status is not None:
        d["agent_status"] = status
    if name is not None:
        d["name"] = name
    return d


def cond(status):
    return ag("conductor", status, pane="w1:p1")


def titles(tick):
    return [n[0] for n in tick.notifications]


class SeatTest(unittest.TestCase):
    def setUp(self):
        if seat is None:
            self.fail("herdr/seat/seat.py를 import할 수 없다")


class Given_칸이_하나도_없을_때(SeatTest):
    def test_칸이_없으면_알림도_깨우기도_없다(self):
        b = seat.Board()
        t = b.tick([], B)
        self.assertEqual((t.notifications, t.prompt_line, t.records, t.rows), ([], None, [], []))
        self.assertIsNone(t.conductor_status)
        t = b.tick([cond("idle")], B + 2000)
        self.assertEqual((t.notifications, t.prompt_line, t.records, t.rows), ([], None, [], []))
        self.assertEqual(t.conductor_status, "idle")


class Given_시간_초과_경계(SeatTest):
    def test_구간이_정확히_시간_초과_값이면_깨운다(self):
        b = seat.Board(timeout_s=60)
        b.tick([cond("idle"), ag("x-verify", "idle")], B)
        t = b.tick([cond("idle"), ag("x-verify", "idle")], B + 59)
        self.assertIsNone(t.prompt_line)
        self.assertEqual(t.notifications, [])
        self.assertFalse(t.rows[0]["timed_out"])
        self.assertEqual(t.rows[0]["minutes"], 0)
        t = b.tick([cond("idle"), ag("x-verify", "idle")], B + 60)
        self.assertEqual(t.prompt_line, "[seat] timeout x-verify=idle/1m")
        self.assertEqual(titles(t), ["시간 초과"])
        self.assertIn("x-verify", t.notifications[0][1])
        self.assertIn("idle", t.notifications[0][1])
        self.assertTrue(t.rows[0]["timed_out"])
        self.assertEqual(t.rows[0]["minutes"], 1)
        self.assertEqual(set(t.rows[0]), {"name", "pane_id", "status", "minutes", "timed_out"})


class Given_비정상_에이전트_값(SeatTest):
    def test_이름_없는_칸은_pane_id로_따로_센다(self):
        b = seat.Board()
        t = b.tick([cond("idle"), ag(None, "blocked", pane="w1:p5"), ag(None, "blocked", pane="w1:p6")], B)
        self.assertEqual(titles(t), ["승인 대기", "승인 대기"])
        bodies = " ".join(n[1] for n in t.notifications)
        self.assertIn("w1:p5", bodies)
        self.assertIn("w1:p6", bodies)
        self.assertEqual(sorted(r["pane_id"] for r in t.rows), ["w1:p5", "w1:p6"])

    def test_모르는_상태는_unknown으로_본다(self):
        b = seat.Board()
        t = b.tick([cond("idle"), ag("a-verify", "sleeping"), ag("b-impl", None)], B)
        self.assertEqual(sorted((r["name"], r["status"]) for r in t.rows),
                         [("a-verify", "unknown"), ("b-impl", "unknown")])


class Given_지휘에_넣기가_실패할_때(SeatTest):
    def test_넣기가_거부되면_failed를_한_번만_쓰고_항목을_남긴다(self):
        b = seat.Board(timeout_s=60)
        b.tick([cond("idle"), ag("x-verify", "idle")], B)
        t = b.tick([cond("idle"), ag("x-verify", "idle")], B + 60)
        self.assertIsNotNone(t.prompt_line)
        recs = b.prompt_result(False, "agent_blocked", B + 60)
        self.assertEqual([(r["kind"], r["reason"]) for r in recs], [("failed", "agent_blocked")])
        self.assertEqual(recs[0]["entries"], [{"name": "x-verify", "state": "idle", "minutes": 1}])
        t = b.tick([cond("idle"), ag("x-verify", "idle")], B + 62)
        self.assertEqual(t.prompt_line, "[seat] timeout x-verify=idle/1m")
        self.assertEqual(b.prompt_result(False, "agent_blocked", B + 62), [])
        recs = b.prompt_result(True, "", B + 64)
        self.assertEqual([r["kind"] for r in recs], ["delivered"])

    def test_지휘가_없으면_skipped를_쓰고_항목을_남긴다(self):
        b = seat.Board(timeout_s=60)
        b.tick([ag("x-verify", "idle")], B)
        t = b.tick([ag("x-verify", "idle")], B + 60)
        self.assertIsNone(t.prompt_line)
        self.assertEqual([(r["kind"], r["reason"]) for r in t.records], [("skipped", "no conductor")])
        t = b.tick([ag("x-verify", "idle")], B + 62)
        self.assertEqual(t.records, [])
        t = b.tick([cond("idle"), ag("x-verify", "idle")], B + 64)
        self.assertEqual(t.prompt_line, "[seat] timeout x-verify=idle/1m")


class Given_상태가_바뀔_때(SeatTest):
    def test_blocked가_되면_알림을_한_번만_낸다(self):
        b = seat.Board()
        self.assertEqual(b.tick([cond("idle"), ag("x-verify", "working")], B).notifications, [])
        t = b.tick([cond("idle"), ag("x-verify", "blocked")], B + 2)
        self.assertEqual(titles(t), ["승인 대기"])
        self.assertIn("x-verify", t.notifications[0][1])
        self.assertEqual(b.tick([cond("idle"), ag("x-verify", "blocked")], B + 4).notifications, [])

    def test_blocked를_나갔다_다시_오면_다시_알린다(self):
        b = seat.Board()
        self.assertEqual(titles(b.tick([cond("idle"), ag("x-verify", "blocked")], B)), ["승인 대기"])
        self.assertEqual(b.tick([cond("idle"), ag("x-verify", "working")], B + 2).notifications, [])
        self.assertEqual(titles(b.tick([cond("idle"), ag("x-verify", "blocked")], B + 4)), ["승인 대기"])

    def test_같은_구간에서는_한_번만_깨운다(self):
        b = seat.Board(timeout_s=60)
        b.tick([cond("idle"), ag("x-verify", "idle")], B)
        t = b.tick([cond("idle"), ag("x-verify", "idle")], B + 60)
        self.assertIsNotNone(t.prompt_line)
        b.prompt_result(True, "", B + 60)
        for now in (B + 62, B + 120, B + 200):
            t = b.tick([cond("idle"), ag("x-verify", "idle")], now)
            self.assertIsNone(t.prompt_line)
            self.assertEqual(t.notifications, [])
            self.assertEqual(t.records, [])

    def test_working_시간_초과는_기록만_남긴다(self):
        b = seat.Board(timeout_s=60)
        b.tick([cond("idle"), ag("x-verify", "working")], B)
        t = b.tick([cond("idle"), ag("x-verify", "working")], B + 60)
        self.assertEqual(t.notifications, [])
        self.assertIsNone(t.prompt_line)
        self.assertEqual(len(t.records), 1)
        r = t.records[0]
        self.assertEqual((r["kind"], r["reason"]), ("logged", "working"))
        self.assertEqual(r["entries"], [{"name": "x-verify", "state": "working", "minutes": 1}])
        at = datetime.fromisoformat(r["at"])
        self.assertIsNotNone(at.tzinfo, "at은 로컬 시간대가 붙은 ISO 8601")
        self.assertEqual(int(at.timestamp()), B + 60)
        self.assertEqual(b.tick([cond("idle"), ag("x-verify", "working")], B + 61).records, [])

    def test_지휘가_working이면_미루고_쉬면_모아_넣는다(self):
        b = seat.Board(timeout_s=60)
        b.tick([cond("working"), ag("x-verify", "idle")], B)
        b.tick([cond("working"), ag("x-verify", "idle"), ag("y-impl", "idle")], B + 30)
        t = b.tick([cond("working"), ag("x-verify", "idle"), ag("y-impl", "idle")], B + 60)
        self.assertIsNone(t.prompt_line)
        self.assertEqual([(r["kind"], r["reason"]) for r in t.records], [("deferred", "conductor working")])
        t = b.tick([cond("working"), ag("x-verify", "idle"), ag("y-impl", "idle")], B + 90)
        self.assertEqual([r["kind"] for r in t.records], ["deferred"])
        self.assertEqual(sorted(e["name"] for e in t.records[0]["entries"]), ["x-verify", "y-impl"])
        t = b.tick([cond("idle"), ag("x-verify", "idle"), ag("y-impl", "idle")], B + 100)
        self.assertEqual(t.prompt_line, "[seat] timeout x-verify=idle/1m y-impl=idle/1m")

    def test_지휘가_done이어도_넣는다(self):
        b = seat.Board(timeout_s=60)
        b.tick([cond("done"), ag("x-verify", "idle")], B)
        t = b.tick([cond("done"), ag("x-verify", "idle")], B + 60)
        self.assertEqual(t.prompt_line, "[seat] timeout x-verify=idle/1m")

    def test_미루는_사이_상태가_바뀐_항목은_뺀다(self):
        b = seat.Board(timeout_s=60)
        b.tick([cond("working"), ag("x-verify", "idle"), ag("y-impl", "idle")], B)
        t = b.tick([cond("working"), ag("x-verify", "idle"), ag("y-impl", "idle")], B + 60)
        self.assertEqual([r["kind"] for r in t.records], ["deferred"])
        b.tick([cond("working"), ag("x-verify", "working")], B + 70)  # x는 상태가 바뀌고 y는 사라짐
        t = b.tick([cond("idle"), ag("x-verify", "working")], B + 80)
        self.assertIsNone(t.prompt_line)

    def test_미룸은_같은_결과를_되풀이해_쓰지_않는다(self):
        b = seat.Board(timeout_s=60)
        b.tick([cond("blocked"), ag("x-verify", "idle")], B)
        t = b.tick([cond("blocked"), ag("x-verify", "idle")], B + 60)
        self.assertEqual([(r["kind"], r["reason"]) for r in t.records], [("deferred", "conductor blocked")])
        self.assertEqual(b.tick([cond("blocked"), ag("x-verify", "idle")], B + 62).records, [])
        self.assertEqual(b.tick([cond("blocked"), ag("x-verify", "idle")], B + 64).records, [])
        t = b.tick([cond("working"), ag("x-verify", "idle")], B + 66)
        self.assertEqual([(r["kind"], r["reason"]) for r in t.records], [("deferred", "conductor working")])

    def test_넣은_뒤에는_목록이_빈다(self):
        b = seat.Board(timeout_s=60)
        b.tick([cond("idle"), ag("x-verify", "idle")], B)
        b.tick([cond("idle"), ag("x-verify", "idle")], B + 60)
        recs = b.prompt_result(True, "", B + 60)
        self.assertEqual([r["kind"] for r in recs], ["delivered"])
        self.assertEqual(recs[0]["entries"], [{"name": "x-verify", "state": "idle", "minutes": 1}])
        t = b.tick([cond("idle"), ag("x-verify", "idle")], B + 62)
        self.assertIsNone(t.prompt_line)
        self.assertEqual(t.records, [])


class Given_두_트랙이_같이_넘을_때(SeatTest):
    def test_같은_때_두_트랙이_시간_초과면_한_줄에_이름순으로_넣는다(self):
        b = seat.Board(timeout_s=60)
        b.tick([cond("idle"), ag("b-impl", "idle"), ag("a-verify", "done")], B)
        t = b.tick([cond("idle"), ag("b-impl", "idle"), ag("a-verify", "done")], B + 60)
        self.assertEqual(t.prompt_line, "[seat] timeout a-verify=done/1m b-impl=idle/1m")
        self.assertEqual(titles(t), ["시간 초과", "시간 초과"])


class Given_그_밖(SeatTest):
    def test_깨우는_줄은_머리말과_이름_상태_분_꼴이다(self):
        line = seat.wake_line([("b-impl", "idle", 22), ("a-verify", "done", 16)])
        self.assertEqual(line, "[seat] timeout a-verify=done/16m b-impl=idle/22m")
        self.assertEqual(seat.TIMEOUT_STATES, ("idle", "done", "unknown"))  # blocked는 seat-fix step 1에서 뺐다
        self.assertEqual(seat.READY_STATES, ("idle", "done"))

    def test_지휘는_트랙_줄과_알림에서_빠진다(self):
        b = seat.Board(timeout_s=60)
        t = b.tick([cond("blocked")], B)
        self.assertEqual((t.notifications, t.rows), ([], []))
        self.assertEqual(t.conductor_status, "blocked")
        t = b.tick([cond("blocked")], B + 120)
        self.assertEqual((t.notifications, t.prompt_line, t.records, t.rows), ([], None, [], []))


if __name__ == "__main__":
    unittest.main()
