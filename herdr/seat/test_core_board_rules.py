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
        late = b.tick(agents("blocked"), B + TIMEOUT, tracks={TRACK}, waiting={TRACK})
        self.assertIsNotNone(late.prompt_line, "승인 창의 시간 초과는 질문 대기와 다른 일이라 그대로 깨운다")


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
