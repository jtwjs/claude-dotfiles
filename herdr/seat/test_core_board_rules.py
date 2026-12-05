"""Step 3 — 상태판 판정 규칙(입출력 없음).

AC-5(검사 수) · AC-10(지울 후보 판정) · AC-22(질문 대기 시간 초과 예외) · AC-26(새 질문 고르기) · AC-27(헛깨움 판정).
시각 · 내용은 인자로 고정한다. 값 · 경로 · id는 모두 가짜. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import unittest
from datetime import datetime, timezone

try:
    import seat
except ImportError:  # 구현 전(RED)에는 테스트마다 실패로 보이게 한다
    seat = None

B = 1_700_000_000.0
TIMEOUT = 900.0
TRACK = "demo-verify"


def utc(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def agents(track_state="idle", conductor_state="idle"):
    return [
        {"name": "c", "pane_id": "w1:p1", "agent_status": conductor_state},
        {"name": TRACK, "pane_id": "w1:p2", "agent_status": track_state},
    ]


def tool_line(epoch, name, command=None, sidechain=False):
    block = {"type": "tool_use", "id": "t", "name": name, "input": {"command": command} if command else {}}
    return json.dumps({"type": "assistant", "timestamp": utc(epoch), "isSidechain": sidechain,
                       "message": {"id": f"m{epoch}", "stop_reason": "tool_use", "content": [block],
                                   "usage": {"output_tokens": 1}}})


def end_line(epoch):
    return json.dumps({"type": "assistant", "timestamp": utc(epoch), "isSidechain": False,
                       "message": {"id": f"e{epoch}", "stop_reason": "end_turn",
                                   "content": [{"type": "text", "text": "끝"}], "usage": {"output_tokens": 1}}})


def events_of(*lines):
    out = []
    for line in lines:
        out += seat.transcript_events(line)
    return out


class 질문_대기_시간_초과_예외(unittest.TestCase):
    """Board.tick(waiting, restarts)."""

    def board(self):
        return seat.Board("c", timeout_s=TIMEOUT)

    def test_열린_질문의_트랙은_idle_20분이어도_깨우지_않는다(self):
        b = self.board()
        b.tick(agents(), B, tracks={TRACK}, waiting={TRACK})
        t = b.tick(agents(), B + 1200, tracks={TRACK}, waiting={TRACK})
        self.assertIsNone(t.prompt_line)
        self.assertEqual([n for n in t.notifications if n[0] == "시간 초과"], [])
        row = next(r for r in t.rows if r["name"] == TRACK)
        self.assertIs(row["waiting"], True)

    def test_답을_적고_14분_뒤에는_깨우지_않고_15분이면_깨운다(self):
        b = self.board()
        closed = B + 1200
        b.tick(agents(), B, tracks={TRACK}, waiting={TRACK})
        b.tick(agents(), closed - 1, tracks={TRACK}, waiting={TRACK})
        t14 = b.tick(agents(), closed + 14 * 60, tracks={TRACK}, waiting=set(), restarts={TRACK: closed})
        self.assertIsNone(t14.prompt_line)
        t15 = b.tick(agents(), closed + 15 * 60, tracks={TRACK}, waiting=set(), restarts={TRACK: closed})
        self.assertIsNotNone(t15.prompt_line)
        self.assertTrue(t15.prompt_line.startswith(f"[seat] timeout {TRACK}=idle/"), t15.prompt_line)
        row = next(r for r in t15.rows if r["name"] == TRACK)
        self.assertIs(row["waiting"], False)

    def test_답_대기여도_blocked_알림은_그대로_난다(self):
        b = self.board()
        t = b.tick(agents("blocked"), B, tracks={TRACK}, waiting={TRACK})
        self.assertIn("승인 대기", [n[0] for n in t.notifications])


class 승인_창은_시간_초과로_깨우지_않는다(unittest.TestCase):
    """seat-fix step 1 — 승인 창은 지휘가 풀 수 없다. 사용자에게는 승인 대기 알림이 이미 나간다."""

    def test_blocked_20분이어도_지휘를_깨우지_않고_기록만_한_번_남긴다(self):
        b = seat.Board("c", timeout_s=TIMEOUT)
        first = b.tick(agents("blocked"), B, tracks={TRACK})
        self.assertEqual([n[0] for n in first.notifications], ["승인 대기"])
        late = b.tick(agents("blocked"), B + TIMEOUT, tracks={TRACK})
        self.assertIsNone(late.prompt_line)
        self.assertEqual(late.notifications, [])
        self.assertEqual([(r["kind"], r["reason"]) for r in late.records], [("logged", "blocked")])
        later = b.tick(agents("blocked"), B + 1200, tracks={TRACK})
        self.assertEqual((later.prompt_line, later.records), (None, []))

    def test_승인_창을_나와_idle로_15분이면_깨운다(self):
        b = seat.Board("c", timeout_s=TIMEOUT)
        b.tick(agents("blocked"), B, tracks={TRACK})
        b.tick(agents("idle"), B + 1200, tracks={TRACK})
        t = b.tick(agents("idle"), B + 1200 + TIMEOUT, tracks={TRACK})
        self.assertTrue((t.prompt_line or "").startswith(f"[seat] timeout {TRACK}=idle/"), t.prompt_line)


IMPL = "demo-impl"


def pair(verify_state, impl_state):
    return [{"name": "c", "pane_id": "w1:p1", "agent_status": "idle"},
            {"name": TRACK, "pane_id": "w1:p2", "agent_status": verify_state},
            {"name": IMPL, "pane_id": "w1:p3", "agent_status": impl_state}]


class 같은_트랙_다른_칸이_일하는_동안(unittest.TestCase):
    """seat-fix step 1 — Board.tick(track_of). 검증 칸이 판정하는 동안 구현 칸은 기다리는 것이다."""

    TRACKS = {TRACK, IMPL}
    TRACK_OF = {TRACK: "demo", IMPL: "demo"}

    def tick(self, b, verify_state, impl_state, at, track_of=TRACK_OF):
        return b.tick(pair(verify_state, impl_state), at, tracks=self.TRACKS, track_of=track_of)

    def test_검증_칸이_working이면_구현_칸_idle_20분이어도_깨우지_않는다(self):
        b = seat.Board("c", timeout_s=TIMEOUT)
        self.tick(b, "working", "idle", B)
        t = self.tick(b, "working", "idle", B + 1200)
        self.assertIsNone(t.prompt_line)
        self.assertEqual([n for n in t.notifications if n[0] == "시간 초과"], [])

    def test_검증_칸이_그친_뒤_14분은_조용하고_15분이면_깨운다(self):
        b = seat.Board("c", timeout_s=TIMEOUT)
        self.tick(b, "working", "done", B)
        self.tick(b, "working", "done", B + 1200)
        stop = B + 1210
        self.tick(b, "idle", "done", stop)
        t14 = self.tick(b, "idle", "done", stop + 14 * 60)
        self.assertIsNone(t14.prompt_line)
        t15 = self.tick(b, "idle", "done", stop + TIMEOUT)
        self.assertEqual(t15.prompt_line, f"[seat] timeout {IMPL}=done/35m {TRACK}=idle/15m")

    def test_시간_초과를_세운_뒤_다른_칸이_일하면_그친_때부터_다시_잰다(self):
        b = seat.Board("c", timeout_s=TIMEOUT)
        self.tick(b, "idle", "idle", B)
        t = self.tick(b, "idle", "idle", B + TIMEOUT)
        self.assertIsNotNone(t.prompt_line)
        b.prompt_result(True, "", B + TIMEOUT)
        self.tick(b, "working", "idle", B + 1000)
        self.tick(b, "idle", "idle", B + 1100)
        self.assertIsNone(self.tick(b, "idle", "idle", B + 1100 + TIMEOUT - 1).prompt_line)
        again = self.tick(b, "idle", "idle", B + 1100 + TIMEOUT)
        self.assertTrue((again.prompt_line or "").startswith(f"[seat] timeout {IMPL}=idle/"), again.prompt_line)

    def test_두_칸이_모두_멈추면_지금처럼_15분에_깨운다(self):
        b = seat.Board("c", timeout_s=TIMEOUT)
        self.tick(b, "idle", "done", B)
        t = self.tick(b, "idle", "done", B + TIMEOUT)
        self.assertEqual(t.prompt_line, f"[seat] timeout {IMPL}=done/15m {TRACK}=idle/15m")

    def test_다른_트랙의_칸이_일하는_것은_상관없다(self):
        b = seat.Board("c", timeout_s=TIMEOUT)
        other = {TRACK: "demo", IMPL: "other"}
        self.tick(b, "working", "idle", B, track_of=other)
        t = self.tick(b, "working", "idle", B + TIMEOUT, track_of=other)
        self.assertEqual(t.prompt_line, f"[seat] timeout {IMPL}=idle/15m")

    def test_track_of가_없으면_지금_동작_그대로다(self):
        b = seat.Board("c", timeout_s=TIMEOUT)
        self.tick(b, "working", "idle", B, track_of=None)
        t = self.tick(b, "working", "idle", B + TIMEOUT, track_of=None)
        self.assertEqual(t.prompt_line, f"[seat] timeout {IMPL}=idle/15m")

    def test_다른_칸이_working에_걸려도_그_칸이_15분을_넘으면_그때부터_다시_재서_깨운다(self):
        b = seat.Board("c", timeout_s=TIMEOUT)
        self.tick(b, "working", "idle", B)
        self.assertIsNone(self.tick(b, "working", "idle", B + TIMEOUT).prompt_line)
        self.assertIsNone(self.tick(b, "working", "idle", B + 2 * TIMEOUT - 1).prompt_line)
        t = self.tick(b, "working", "idle", B + 2 * TIMEOUT)
        self.assertEqual(t.prompt_line, f"[seat] timeout {IMPL}=idle/30m")

    def test_다른_칸이_working이어도_자기가_working이면_15분에_기록만_남긴다(self):
        b = seat.Board("c", timeout_s=TIMEOUT)
        self.tick(b, "working", "working", B)
        t = self.tick(b, "working", "working", B + TIMEOUT)
        self.assertIsNone(t.prompt_line)
        self.assertEqual(sorted(r["kind"] for r in t.records), ["logged", "logged"])


class 새_질문_고르기(unittest.TestCase):
    """new_alerts."""

    Q1 = {"label": "F1", "blocks": True, "track": "t", "title": "가"}
    Q2 = {"label": "F2", "blocks": True, "track": "t", "title": "나"}
    Q3 = {"label": "F3", "blocks": False, "track": "t", "title": "다"}

    def test_상태판_첫_바퀴에는_열린_질문으로_울리지_않는다(self):
        alerts, seen = seat.new_alerts(set(), [self.Q1, self.Q3], first=True)
        self.assertEqual(alerts, [])
        self.assertEqual(seen, {"F1", "F3"})

    def test_트랙을_멈추는_새_질문만_한_번_고른다(self):
        alerts, seen = seat.new_alerts({"F1"}, [self.Q1, self.Q2, self.Q3], first=False)
        self.assertEqual([q["label"] for q in alerts], ["F2"])
        self.assertTrue({"F1", "F2", "F3"} <= seen)
        again, _ = seat.new_alerts(seen, [self.Q1, self.Q2, self.Q3], first=False)
        self.assertEqual(again, [])


class 헛깨움_판정(unittest.TestCase):
    """transcript_events · wake_verdicts."""

    def test_JSON이_아닌_대화_기록_줄은_빈_목록이다(self):
        self.assertEqual(seat.transcript_events("{반쯤"), [])
        self.assertEqual(seat.transcript_events(json.dumps({"type": "user", "timestamp": utc(B)})), [])

    def test_곁가지_대화_줄은_세지_않는다(self):
        self.assertEqual(seat.transcript_events(tool_line(B, "SendMessage", sidechain=True)), [])

    def test_대화_기록_줄에서_도구와_응답_끝을_읽는다(self):
        tool = seat.transcript_events(tool_line(B, "Bash", "python3 ~/.config/herdr/seat/seat.py ask --track demo"))
        self.assertEqual(len(tool), 1)
        self.assertEqual((tool[0]["kind"], tool[0]["name"]), ("tool", "Bash"))
        self.assertIn("seat.py ask", tool[0]["command"])
        self.assertAlmostEqual(tool[0]["at"], B, places=0)
        end = seat.transcript_events(end_line(B + 5))
        self.assertEqual([e["kind"] for e in end], ["end"])

    def test_SendMessage를_부른_깨움은_할_일_있음_글만_답한_깨움은_헛깨움이다(self):
        w1, w2, w3, w4 = B, B + 100, B + 200, B + 300
        ev = events_of(
            tool_line(w1 + 1, "SendMessage"), end_line(w1 + 2),
            end_line(w2 + 1),
            tool_line(w3 + 1, "Bash", "git status"), end_line(w3 + 2),
            tool_line(w4 + 1, "Bash", "herdr pane close w2:pD"), end_line(w4 + 2),
        )
        self.assertEqual(seat.wake_verdicts([w1, w2, w3, w4], ev, True), {"today": 4, "idle": 2, "unknown": 0})

    def test_깨움_앞의_도구는_세지_않는다(self):
        ev = events_of(tool_line(B - 10, "SendMessage"), end_line(B - 5), end_line(B + 3))
        self.assertEqual(seat.wake_verdicts([B], ev, True), {"today": 1, "idle": 1, "unknown": 0})

    def test_seat_track을_부른_깨움은_할_일_있음이다(self):
        ev = events_of(tool_line(B + 1, "Bash", "python3 ~/.config/herdr/seat/seat.py track demo --role impl"),
                       end_line(B + 2))
        self.assertEqual(seat.wake_verdicts([B], ev, True), {"today": 1, "idle": 0, "unknown": 0})

    def test_대화_기록을_못_읽으면_판정_못_함으로_센다(self):
        self.assertEqual(seat.wake_verdicts([B, B + 100], [], False), {"today": 2, "idle": 0, "unknown": 2})

    def test_응답_끝이_아직_없으면_판정_못_함이다(self):
        ev = events_of(tool_line(B + 1, "Bash", "ls"))
        self.assertEqual(seat.wake_verdicts([B], ev, True), {"today": 1, "idle": 0, "unknown": 1})

    def test_오늘_깨움이_없으면_셋_다_0이다(self):
        ev = events_of(tool_line(B + 1, "SendMessage"), end_line(B + 2))
        self.assertEqual(seat.wake_verdicts([], ev, True), {"today": 0, "idle": 0, "unknown": 0})


PORCELAIN = """worktree /tmp/r/repo
HEAD 1111111111111111111111111111111111111111
branch refs/heads/main

worktree /tmp/r/repo-feat
HEAD 2222222222222222222222222222222222222222
branch refs/heads/feature/x
locked 다른 세션이 씀

worktree /tmp/r/repo-det
HEAD 3333333333333333333333333333333333333333
detached
"""


def wt(path, head, branch, locked=False, main=False):
    return {"path": path, "head": head, "branch": branch, "locked": locked, "main": main}


class 지울_후보_판정(unittest.TestCase):
    """parse_worktrees · cleanup_candidates."""

    def test_worktree_목록_글을_읽는다(self):
        got = seat.parse_worktrees(PORCELAIN)
        self.assertEqual([w["path"] for w in got], ["/tmp/r/repo", "/tmp/r/repo-feat", "/tmp/r/repo-det"])
        self.assertEqual([w["main"] for w in got], [True, False, False])
        self.assertEqual([w["branch"] for w in got], ["main", "feature/x", None])
        self.assertEqual([w["locked"] for w in got], [False, True, False])
        self.assertEqual(got[1]["head"], "2" * 40)

    def test_조건_넷이_다_맞는_worktree만_지울_후보다(self):
        wts = [
            wt("/r/repo", "a" * 40, "main", main=True),
            wt("/r/ok", "1" * 40, "f/ok"),
            wt("/r/dirty", "2" * 40, "f/dirty"),
            wt("/r/moved", "3" * 40, "f/moved"),
            wt("/r/locked", "4" * 40, "f/locked", locked=True),
            wt("/r/open", "5" * 40, "f/open"),
            wt("/r/det", "6" * 40, None),
        ]
        merged = {"f/ok": "1" * 40, "f/dirty": "2" * 40, "f/moved": "9" * 40, "f/locked": "4" * 40}
        got = seat.cleanup_candidates(wts, merged, {"/r/dirty"}, "/seat")
        self.assertEqual([w["path"] for w in got], ["/r/ok"])

    def test_주_worktree와_지휘_자리_폴더는_늘_빠진다(self):
        wts = [wt("/r/repo", "a" * 40, "main", main=True), wt("/seat", "b" * 40, "f/seat")]
        merged = {"main": "a" * 40, "f/seat": "b" * 40}
        self.assertEqual(seat.cleanup_candidates(wts, merged, set(), "/seat"), [])


HARNESS = json.dumps({"verify": {
    "format": "true",
    "lint": "bash -n sync.sh",
    "test": "python3 -m unittest discover -s herdr/seat",
    "$step": {"test": "ignored {since}"},
}})


class 검사_수(unittest.TestCase):
    """verify_cmds_of · verify_running — 하네스 verify_busy.py와 같은 규칙."""

    def test_harness_json이_없거나_깨지면_늘_세는_명령_셋만이다(self):
        always = ["pnpm verify", "pnpm run verify", "npm run verify"]
        self.assertEqual(seat.verify_cmds_of(None), always)
        self.assertEqual(seat.verify_cmds_of("{깨짐"), always)

    def test_앱별_verify와_달러_키를_하네스처럼_읽는다(self):
        cmds = seat.verify_cmds_of(json.dumps({"verify": {"apps/web": {"test": "pnpm test", "$step": {}},
                                                          "$comment": "x"}}))
        self.assertIn("pnpm test", cmds)
        self.assertFalse(any("ignored" in c for c in cmds))
        self.assertIn("python3 -m unittest discover -s herdr/seat", seat.verify_cmds_of(HARNESS))
        self.assertNotIn("ignored {since}", seat.verify_cmds_of(HARNESS))

    def test_검사_수는_하네스_규칙과_같게_조상_중복을_뺀다(self):
        cmds = seat.verify_cmds_of(HARNESS)
        rows = [
            (100, 1, "/bin/zsh -c 'python3 -m unittest discover -s herdr/seat -p test_*.py'"),
            (101, 100, "python3 -m unittest discover -s herdr/seat -p test_*.py"),
            (200, 1, "pnpm verify"),
            (300, 1, "rg 'pnpm verify' docs"),
            (400, 1, "echo pnpm verify"),
            (500, 1, "/bin/sh -c 'make build || true'"),
        ]
        self.assertEqual(seat.verify_running(rows, cmds), 2)

    def test_검사가_없으면_0이다(self):
        self.assertEqual(seat.verify_running([(1, 0, "/sbin/launchd")], seat.verify_cmds_of(HARNESS)), 0)


if __name__ == "__main__":
    unittest.main()
