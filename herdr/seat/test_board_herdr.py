"""Step 5 — `seat board` 상태판 루프 통합 테스트 (AC-1 실행 · AC-7 · AC-8 · AC-9 · AC-10 · AC-11 · AC-13 · AC-16).

`seat up`이 상태판 칸에 띄운 board를 그대로 쓴다(상태판 칸은 세션 환경의 SEAT_*를 물려받는다).
알림은 SEAT_NOTIFY_LOG 파일로 받는다. 가짜 claude 상태는 `pane report-agent`로 바꾼다.
herdr · cc가 없으면 건너뛴다. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

from test_support import HERDR, REPO_HERDR_CONFIG, SEAT_PY, HerdrSession, clean_env, parse_json

FAST = ("--interval", "0.5")
LONG = ("--timeout-min", "15")


def utc(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def project_dir(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def asst_line(mid: str, out: int, epoch: float, sid: str) -> str:
    return json.dumps({"type": "assistant", "message": {"id": mid, "usage": {"input_tokens": 1, "output_tokens": out}},
                       "timestamp": utc(epoch), "sessionId": sid})


def local_midnight(now: float) -> float:
    d = datetime.fromtimestamp(now)
    return d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


class BoardTest(unittest.TestCase):
    def setUp(self):
        self.s = HerdrSession(self)
        self.s.claude_json.write_text(json.dumps({"projects": {}}, indent=2), encoding="utf-8")

    # ── 준비 ────────────────────────────────────────────────
    def up(self, *opts):
        r = self.s.seat("up", "--cwd", str(self.s.work), *opts)
        self.assertEqual(r.returncode, 0, r.stderr)

    def track(self, name="alpha", role="verify"):
        r = self.s.seat("track", name, "--role", role, "--cwd", str(self.s.work))
        self.assertEqual(r.returncode, 0, r.stderr)
        return self.s.agent(f"{name}-{role}")["pane_id"]

    def conductor_pane(self) -> str:
        return self.s.agent("conductor-seat")["pane_id"]

    def board_pane(self) -> str:
        """seat up이 상태판을 띄운 칸: 지휘 칸이 아닌 두 칸 중 낮은 쪽(보는 칸은 늘 더 높다)."""
        cp = self.conductor_pane()
        layout = self.s.herdr("pane", "layout", "--pane", cp)["result"]["layout"]
        return min((p for p in layout["panes"] if p["pane_id"] != cp), key=lambda p: p["rect"]["height"])["pane_id"]

    def board_text(self) -> str:
        return self.s.read_pane(self.board_pane())

    def board_line(self, word):
        """상태판 글에서 word가 든 줄(없으면 None)."""
        return next((l for l in self.board_text().splitlines() if word in l), None)

    def track_line(self, word):
        """상태판 트랙 표(열 머리 「트랙 칸 상태 …」 아래)에서 word가 든 줄(없으면 None)."""
        lines = self.board_text().splitlines()
        heads = [i for i, l in enumerate(lines) if l.split()[:3] == ["트랙", "칸", "상태"]]
        if not heads:
            return None
        return next((l for l in lines[heads[0] + 1:] if word in l), None)

    def jsonl(self, path: Path) -> list:
        return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()] if path.exists() else []

    def wake(self) -> list:
        return self.jsonl(self.s.state / "wake.jsonl")

    def notes(self) -> list:
        return self.jsonl(self.s.notify_log)

    def wake_lines(self) -> list:
        return [l for l in self.s.fake_lines() if l.startswith("IN: [seat] timeout")]

    def transcript(self, sid: str) -> Path:
        d = self.s.projects / project_dir(os.path.realpath(str(self.s.work)))
        d.mkdir(parents=True, exist_ok=True)
        return d / f"{sid}.jsonl"

    def sid_of(self, name: str) -> str:
        return next(l["session_id"] for l in self.s.ledger() if l.get("kind") == "start" and l.get("name") == name)


class Given_트랙이_없을_때(BoardTest):
    def test_트랙이_없어도_상태판이_머리줄을_그린다(self):
        self.up(*LONG, *FAST)
        text = self.s.wait_for(lambda: (lambda t: t if "지휘 쉼" in t else "")(self.board_text()), timeout=10)
        self.assertTrue(text, self.board_text())
        head = text.splitlines()[0]
        # 기준 시각은 칸 폭에 들어갈 때만 붙는다(시험 세션 상태판 칸은 좁을 수 있다)
        self.assertRegex(head, r"^지휘 쉼 · 깨움 0 · 헛깨움 0 · 출력 \?( · Inbox 없음)?( +\d\d:\d\d 기준)?$", text)
        self.assertIn("열린 트랙 없음", text)
        self.assertIn("정리 지휘 설정 없음", text)


class Given_대체_화면(BoardTest):
    """seat-read AC-9: 상태판은 대체 화면에서 그려 지난 기록에 같은 묶음을 쌓지 않는다."""

    def recent_text(self, pane: str) -> str:
        r = subprocess.run([HERDR, "--session", self.s.name, "pane", "read", pane, "--source", "recent",
                            "--lines", "500"], env=clean_env(), capture_output=True, text=True, timeout=30)
        data = parse_json(r.stdout)
        if isinstance(data, dict):
            res = data.get("result", data)
            return res if isinstance(res, str) else json.dumps(res, ensure_ascii=False)
        return r.stdout

    def test_상태판이_여러_바퀴_돌아도_지난_기록에_머리_줄이_한_번이다(self):
        self.up(*LONG, *FAST)
        pane = self.board_pane()
        self.assertTrue(self.s.wait_for(lambda: "지휘 쉼" in self.board_text(), timeout=10), self.board_text())
        time.sleep(3)  # 0.5초 바퀴 여섯 번
        recent = self.recent_text(pane)
        heads = [l for l in recent.splitlines() if l.startswith("지휘 ")]
        self.assertEqual(len(heads), 1, recent)
        self.assertEqual(sum(1 for l in recent.splitlines() if l.startswith("정리 ")), 1, recent)


class Given_레포_설정(unittest.TestCase):
    def test_레포_설정으로_띄운_세션은_herdr_알림이_꺼져_있다(self):
        s = HerdrSession(self, config_path=REPO_HERDR_CONFIG)
        res = s.herdr("notification", "show", "probe", "--body", "test", "--sound", "none")["result"]
        self.assertEqual((res.get("shown"), res.get("reason")), (False, "disabled"))


class Given_대화_기록이_없는_트랙(BoardTest):
    def test_대화_기록이_없으면_머리_줄_출력이_물음표다(self):
        self.up(*LONG, *FAST)
        self.track()
        line = self.s.wait_for(lambda: self.track_line("alpha"), timeout=10)
        self.assertIsNotNone(line, self.board_text())
        self.assertIn("출력 ?", self.board_text().splitlines()[0])


class Given_지휘가_일하는_중(BoardTest):
    def test_지휘가_working이면_미루고_쉬면_넣는다(self):
        self.up("--timeout-min", "0.05", *FAST)
        self.s.report(self.conductor_pane(), "working")
        self.track()
        deferred = self.s.wait_for(lambda: [w for w in self.wake() if w["kind"] == "deferred"], timeout=15)
        self.assertTrue(deferred, self.wake())
        self.assertEqual(deferred[0]["reason"], "conductor working")
        self.assertEqual(self.wake_lines(), [])
        self.s.report(self.conductor_pane(), "idle")
        lines = self.s.wait_for(self.wake_lines, timeout=10)
        self.assertEqual(len(lines), 1, self.s.fake_lines())
        self.assertTrue(lines[0].startswith("IN: [seat] timeout alpha-verify=idle/"), lines[0])
        self.assertTrue(self.s.wait_for(lambda: [w for w in self.wake() if w["kind"] == "delivered"], timeout=5))


class Given_트랙_상태가_바뀔_때(BoardTest):
    def test_트랙_상태가_바뀌면_3초_안에_상태판에_보인다(self):
        self.up(*LONG)  # 기본 간격(2초)
        pane = self.track()
        self.assertIsNotNone(self.s.wait_for(lambda: self.track_line("alpha"), timeout=10), self.board_text())
        self.s.report(pane, "blocked")
        t0 = time.time()
        line = self.s.wait_for(lambda: (lambda l: l if l and "🔴 승인 창" in l else None)(
            self.track_line("alpha")), timeout=5, interval=0.1)
        self.assertIsNotNone(line, self.board_text())
        self.assertLessEqual(time.time() - t0, 3.0)

    def test_blocked면_알림이_한_번만_난다(self):
        self.up(*LONG, *FAST)
        pane = self.track()
        self.s.report(pane, "blocked")
        first = self.s.wait_for(lambda: [n for n in self.notes() if n["title"] == "승인 대기"], timeout=10)
        self.assertEqual(len(first), 1, self.notes())
        self.assertIn("alpha-verify", first[0]["body"])
        time.sleep(2)
        self.assertEqual(len([n for n in self.notes() if n["title"] == "승인 대기"]), 1)
        # seat-panel: 승인 창 줄은 오른쪽 칸 몫이라 board.json finn 항목으로 본다
        model = json.loads((self.s.state / "board.json").read_text(encoding="utf-8"))
        blocked = [f for f in model["finn"] if f.get("kind") == "blocked"]
        self.assertEqual([f["name"] for f in blocked], ["alpha-verify"], model["finn"])
        self.assertIn("🔴 승인 창", self.track_line("alpha") or "", self.board_text())

    def test_idle_시간_초과면_지휘_칸에_한_줄이_들어간다(self):
        self.up("--timeout-min", "0.05", *FAST)
        self.track()
        lines = self.s.wait_for(self.wake_lines, timeout=15)
        self.assertTrue(lines, self.s.fake_lines())
        time.sleep(2)
        lines = self.wake_lines()
        self.assertEqual(len(lines), 1, lines)
        self.assertRegex(lines[0], r"^IN: \[seat\] timeout alpha-verify=idle/\d+m$")
        delivered = [w for w in self.wake() if w["kind"] == "delivered"]
        self.assertEqual(len(delivered), 1, self.wake())
        self.assertEqual([e["name"] for e in delivered[0]["entries"]], ["alpha-verify"])
        self.assertTrue([n for n in self.notes() if n["title"] == "시간 초과"], self.notes())

    def test_다른_워크스페이스의_claude는_지휘를_깨우지_않는다(self):
        other = self.s.herdr("workspace", "create", "--label", "other-project", "--cwd", str(self.s.work),
                             "--no-focus")["result"]
        op = other["root_pane"]["pane_id"]
        self.s.herdr("pane", "run", op, "claude")  # 장부에 없는 claude(가짜) — 사용자가 다른 일로 띄운 칸
        self.s.wait_for(lambda: [a for a in self.s.agents() if a.get("pane_id") == op], timeout=10)
        self.up("--timeout-min", "0.05", *FAST)
        self.track()
        lines = self.s.wait_for(self.wake_lines, timeout=15)
        self.assertTrue(lines, self.s.fake_lines())
        time.sleep(2)
        for line in self.wake_lines():
            self.assertRegex(line, r"^IN: \[seat\] timeout alpha-verify=idle/\d+m$")
        bodies = [n["body"] for n in self.notes()]
        self.assertEqual([b for b in bodies if op in b], [], bodies)

    def test_지휘_입력창에_초안이_있으면_초안과_깨우는_줄이_섞이지_않는다(self):
        self.up("--timeout-min", "0.05", *FAST)
        cp = self.conductor_pane()
        self.s.herdr("pane", "send-text", cp, "초안 글")  # 사용자가 치다 만 글(Enter 없음)
        self.track()
        deferred = self.s.wait_for(lambda: [w for w in self.wake() if w["kind"] == "deferred"
                                            and w["reason"] == "conductor typing"], timeout=15)
        self.assertTrue(deferred, self.wake())
        self.assertEqual(self.wake_lines(), [])
        self.s.herdr("pane", "send-keys", cp, "enter")  # 사용자가 초안을 보낸다 → 입력창이 빈다
        lines = self.s.wait_for(self.wake_lines, timeout=15)
        self.assertEqual(len(lines), 1, self.s.fake_lines())
        self.assertRegex(lines[0], r"^IN: \[seat\] timeout alpha-verify=idle/\d+m$")
        self.assertIn("IN: 초안 글", self.s.fake_lines())

    def test_working_시간_초과는_기록만_남는다(self):
        self.up("--timeout-min", "0.1", *FAST)
        pane = self.track()
        self.s.report(pane, "working")
        logged = self.s.wait_for(lambda: [w for w in self.wake() if w["kind"] == "logged"], timeout=20)
        self.assertTrue(logged, self.wake())
        self.assertEqual((logged[0]["reason"], logged[0]["entries"][0]["state"]), ("working", "working"))
        time.sleep(1)
        self.assertEqual(self.wake_lines(), [])
        self.assertEqual([n for n in self.notes() if n["title"] == "시간 초과"], [])

    def test_닫힌_트랙은_합계_줄이_한_번만_붙는다_상태판을_다시_켜도(self):
        self.up(*LONG, *FAST)
        pane = self.track()
        sid = self.sid_of("alpha-verify")
        now = time.time()
        self.transcript(sid).write_text("\n".join([asst_line("msg_A", 120, now, sid), asst_line("msg_A", 120, now, sid),
                                                   asst_line("msg_B", 30, now + 1, sid)]) + "\n", encoding="utf-8")
        self.s.herdr("pane", "close", pane)

        def closes():
            return [l for l in self.s.ledger() if l.get("kind") == "close" and l.get("session_id") == sid]
        first = self.s.wait_for(closes, timeout=10)
        self.assertEqual(len(first), 1, self.s.ledger())
        self.assertEqual((first[0]["name"], first[0]["output_tokens"]), ("alpha-verify", 150))
        # 상태판을 하나 더 켠다(다시 켠 것과 같다): 합계 줄이 또 붙지 않는다
        env = clean_env(self.s.seat_env)
        second = subprocess.Popen([sys.executable, str(SEAT_PY), "board", "--session", self.s.name, *FAST],
                                  env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: second.poll() is None and second.kill())
        time.sleep(3)
        self.assertIsNone(second.poll(), "두 번째 상태판이 돌고 있어야 한다")
        second.terminate()
        second.wait(timeout=5)
        self.assertEqual(len(closes()), 1, self.s.ledger())


class Given_대화_기록이_있을_때(BoardTest):
    def test_머리_줄에_지휘_오늘_출력이_보인다(self):
        self.up(*LONG, *FAST)
        self.track()
        now = time.time()
        csid = self.sid_of("conductor-seat")
        mid = local_midnight(now)
        self.transcript(csid).write_text("\n".join([asst_line("msg_Y", 500_000, mid - 10, csid),
                                                    asst_line("msg_D", 412_000, max(mid, now - 5), csid)]) + "\n",
                                         encoding="utf-8")
        head = self.s.wait_for(lambda: (lambda h: h if "출력 412k" in h else None)(
            (self.board_text().splitlines() or [""])[0]), timeout=10)
        self.assertIsNotNone(head, self.board_text())


class Given_board_json(BoardTest):
    LONG = ("--timeout-min", "15")

    def test_상태판이_board_json을_쓴다(self):
        self.up(*self.LONG, *FAST)
        self.track()
        path = self.s.state / "board.json"

        def has_track():
            try:
                m = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
            return m if any(t.get("name") == "alpha-verify" for t in m.get("tracks", [])) else None
        model = self.s.wait_for(has_track, timeout=10)
        self.assertIsNotNone(model, path.read_text(encoding="utf-8") if path.exists() else "board.json 없음")
        self.assertLess(abs(model["at"] - time.time()), 30)
        self.assertEqual(model["conductor"]["name"], "conductor-seat")
        self.assertEqual(sorted(model["wakes"]), ["idle", "today", "unknown"])
        self.assertEqual(model["finn"], [])
        self.assertIsNone(model["cleanup"], "지휘 설정이 없으면 정리는 None")
        track = next(t for t in model["tracks"] if t["name"] == "alpha-verify")
        self.assertEqual((track["track"], track["role"]), ("alpha", "verify"))
        self.assertEqual(os.path.realpath(track["worktree"]), os.path.realpath(str(self.s.work)))
        for _ in range(20):  # 바꿔 쓰는 중에도 늘 온전한 JSON이다(같은 폴더 임시 파일 → os.replace)
            json.loads(path.read_text(encoding="utf-8"))
            time.sleep(0.05)


if __name__ == "__main__":
    unittest.main()
