"""Step 4 · 10 — `seat up` · `seat track` 통합 테스트 (AC-4 · AC-5 · AC-6 · AC-12 · AC-14 · AC-15 · AC-30).

테스트마다 이름 붙인 헤드리스 herdr 세션을 새로 띄우고 가짜 claude를 쓴다(test_support).
herdr · cc가 없으면 건너뛴다. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from test_support import HerdrSession, clean_env, run_seat

SAMPLE = {
    "numStartups": 3,
    "projects": {"/tmp/fake/one": {"allowedTools": [], "hasTrustDialogAccepted": True, "lastCost": 0.1}},
    "userID": "xxxx",
}
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
BACKUP = re.compile(r"^claude\.json\.\d{8}-\d{6}$")


def dumps2(obj) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False)


class SessionTest(unittest.TestCase):
    """테스트마다 새 세션. 신뢰 파일은 가짜 샘플로 둔다."""

    def setUp(self):
        self.s = HerdrSession(self)
        self.s.claude_json.write_text(dumps2(SAMPLE), encoding="utf-8")
        os.chmod(self.s.claude_json, 0o644)

    def up(self):
        r = self.s.seat("up", "--cwd", str(self.s.work))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def track(self, track, role, *extra, cwd=None):
        return self.s.seat("track", track, "--role", role, "--cwd", str(cwd or self.s.work), *extra)


class Given_빈_세션에서_up(SessionTest):
    def test_up은_지휘와_뒤_탭만_만든다(self):
        self.up()
        self.assertEqual([w["label"] for w in self.s.workspaces()], ["seat"])
        self.assertEqual([t["label"] for t in self.s.tabs()], ["지휘", "뒤"], "트랙 탭은 트랙을 열 때 생긴다")
        command_panes = self.s.panes_in("지휘")
        self.assertEqual(len(command_panes), 3)
        conductor = self.s.agent("conductor-seat")
        self.assertIsNotNone(conductor)
        self.assertIn(conductor["pane_id"], [p["pane_id"] for p in command_panes])

    def test_seat_up은_지휘_왼쪽_오른쪽_위_상태판_아래_보는_칸이다(self):
        """seat-read AC-25: 지휘(왼쪽 높이 전체 · 폭 0.5) | 오른쪽 위 상태판 0.25 · 아래 보는 칸 0.75."""
        r = self.up()
        conductor = self.s.agent("conductor-seat")["pane_id"]
        layout = self.s.herdr("pane", "layout", "--pane", conductor)["result"]["layout"]
        area = layout["area"]
        rects = {p["pane_id"]: p["rect"] for p in layout["panes"]}
        self.assertEqual(len(rects), 3, layout)
        left = rects.pop(conductor)
        self.assertEqual((left["x"], left["y"], left["height"]), (area["x"], area["y"], area["height"]), layout)
        self.assertLessEqual(abs(left["width"] - area["width"] * 0.5), 1, layout)
        right = sorted(((k, v) for k, v in rects.items() if v["x"] > left["x"]), key=lambda kv: kv[1]["y"])
        self.assertEqual(len(right), 2, layout)
        (board_id, board), (view_id, view) = right
        self.assertEqual(board["x"], view["x"], layout)
        self.assertEqual(board["width"], view["width"], layout)
        self.assertEqual(board["y"], area["y"], layout)
        self.assertGreater(view["y"], board["y"], layout)
        column = board["height"] + view["height"]
        self.assertLessEqual(abs(board["height"] - column * 0.25), 1, layout)
        self.assertEqual(r.stdout.strip().splitlines()[-1],
                         f"seat 준비: 지휘 {conductor} · 상태판 {board_id} · 보는 칸 {view_id}")

    def test_seat가_이미_있으면_칸을_더_만들지_않는다(self):
        self.up()
        before = len(self.s.panes())
        r = self.s.seat("up", "--cwd", str(self.s.work))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(len(self.s.workspaces()), 1)
        self.assertEqual(len(self.s.panes()), before)
        self.assertEqual(len(self.s.panes_in("지휘")), 3)

    def test_up은_장부에_지휘_시작_줄을_쓴다(self):
        self.up()
        starts = [l for l in self.s.ledger() if l.get("kind") == "start" and l.get("role") == "conductor"]
        self.assertEqual(len(starts), 1)
        line = starts[0]
        self.assertEqual((line["name"], line["track"], line["cwd"]),
                         ("conductor-seat", None, os.path.realpath(str(self.s.work))))
        self.assertRegex(line["session_id"], UUID)
        self.assertEqual(line["pane_id"], self.s.agent("conductor-seat")["pane_id"])
        self.assertIsNotNone(datetime.fromisoformat(line["started_at"]).tzinfo)

    def test_up은_claude_세션_이름을_herdr_이름과_같은_conductor_seat로_준다(self):
        r = self.s.seat("up", "--cwd", str(self.s.work), "--", "--model", "haiku")
        self.assertEqual(r.returncode, 0, r.stderr)
        sid = next(l["session_id"] for l in self.s.ledger() if l.get("role") == "conductor")
        self.assertIn(f"claude --session-id {sid} -n conductor-seat --model haiku", self.s.fake_lines())

    def test_conductor를_주면_herdr_이름과_claude_세션_이름이_그_값이다(self):
        r = self.s.seat("up", "--cwd", str(self.s.work), "--conductor", "boss")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIsNotNone(self.s.agent("boss"))
        self.assertIsNone(self.s.agent("conductor-seat"))
        sid = next(l["session_id"] for l in self.s.ledger() if l.get("role") == "conductor")
        self.assertEqual(next(l["name"] for l in self.s.ledger() if l.get("role") == "conductor"), "boss")
        self.assertIn(f"claude --session-id {sid} -n boss", self.s.fake_lines())


class Given_claude_인자에_이름을_직접_줄_때(SessionTest):
    def test_n이나_name을_직접_주면_아무것도_만들지_않고_2다(self):
        for extra in (["-n", "x"], ["--name", "x"], ["--name=x"]):
            with self.subTest(extra=extra):
                r = self.s.seat("up", "--cwd", str(self.s.work), "--", *extra)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("--conductor", r.stderr)
                self.assertEqual(self.s.workspaces(), [])
                self.assertEqual(self.s.fake_lines(), [])


class Given_seat가_떠_있을_때_track(SessionTest):
    def setUp(self):
        super().setUp()
        self.up()

    def labels(self) -> list:
        return [t["label"] for t in self.s.tabs()]

    def test_검증은_트랙_이름의_새_탭에_칸_하나로_뜬다(self):
        back = len(self.s.panes_in("뒤"))
        r = self.track("a", "verify")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.labels(), ["지휘", "뒤", "a"])
        panes = self.s.panes_in("a")
        self.assertEqual(len(panes), 1, "새 탭의 첫 칸에 띄우고 더 나누지 않는다")
        agent = self.s.agent("a-verify")
        self.assertIsNotNone(agent)
        self.assertEqual((agent["tab_id"], agent["pane_id"]), (self.s.tab_id("a"), panes[0]["pane_id"]))
        self.assertEqual(len(self.s.panes_in("뒤")), back, "뒤 탭은 그대로")

    def test_구현은_같은_트랙_탭의_검증_칸_오른쪽_반에_뜬다(self):
        self.assertEqual(self.track("a", "verify").returncode, 0)
        back = len(self.s.panes_in("뒤"))
        r = self.track("a", "impl")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.labels(), ["지휘", "뒤", "a"], "구현은 탭을 더 만들지 않는다")
        verify, impl = self.s.agent("a-verify"), self.s.agent("a-impl")
        self.assertEqual((impl["tab_id"], verify["tab_id"]), (self.s.tab_id("a"), self.s.tab_id("a")))
        layout = self.s.herdr("pane", "layout", "--pane", verify["pane_id"])["result"]["layout"]
        area = layout["area"]
        rects = {p["pane_id"]: p["rect"] for p in layout["panes"]}
        self.assertEqual(len(rects), 2, layout)
        v, i = rects[verify["pane_id"]], rects[impl["pane_id"]]
        self.assertEqual(v["x"], area["x"], layout)
        self.assertGreater(i["x"], v["x"], layout)
        self.assertLessEqual(abs(i["width"] - area["width"] * 0.5), 1, layout)
        self.assertEqual((v["height"], i["height"]), (area["height"], area["height"]), layout)
        self.assertEqual(len(self.s.panes_in("뒤")), back, "뒤 탭은 그대로")

    def test_검증_탭이_없으면_구현은_칸을_만들지_않고_2다(self):
        before_panes, before_tabs = len(self.s.panes()), self.labels()
        r = self.track("a", "impl")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("「a」 탭이 없다", r.stderr)
        self.assertEqual((len(self.s.panes()), self.labels()), (before_panes, before_tabs))
        self.assertIsNone(self.s.agent("a-impl"))

    def test_트랙이_둘이면_탭이_둘이고_연_순서로_붙는다(self):
        for name in ("b", "a"):
            r = self.track(name, "verify")
            self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.labels(), ["지휘", "뒤", "b", "a"])
        self.assertEqual((len(self.s.panes_in("b")), len(self.s.panes_in("a"))), (1, 1))
        self.assertEqual(self.s.agent("b-verify")["tab_id"], self.s.tab_id("b"))
        self.assertEqual(self.s.agent("a-verify")["tab_id"], self.s.tab_id("a"))

    def test_형식에_안_맞는_이름은_칸을_만들지_않고_2다(self):
        before = len(self.s.panes())
        for bad in ("Bad", "1abc", "a" * 40, "a b"):
            with self.subTest(track=bad):
                r = self.track(bad, "verify")
                self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(len(self.s.panes()), before)

    def test_role이_둘_밖이면_2다(self):
        before = len(self.s.panes())
        r = self.track("a", "conductor")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(len(self.s.panes()), before)

    def test_이미_있는_이름이면_2다(self):
        self.assertEqual(self.track("a", "verify").returncode, 0)
        before, tabs = len(self.s.panes()), [t["label"] for t in self.s.tabs()]
        r = self.track("a", "verify")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(len(self.s.panes()), before)
        self.assertEqual([t["label"] for t in self.s.tabs()], tabs, "탭도 만들지 않는다")

    def test_구현이_있어도_n을_impl2로_주면_같은_트랙_탭에_둘째_구현_칸이_뜬다(self):
        """sdd 나눔 모드 병렬 갈래: 하네스 ADR-038의 `-impl2` 이름(2026-12-18 재현)."""
        self.assertEqual(self.track("a", "verify", "--", "-n", "a-verify").returncode, 0)
        self.assertEqual(self.track("a", "impl", "--", "-n", "a-impl").returncode, 0)
        tabs = self.labels()
        r = self.track("a", "impl", "--", "-n", "a-impl2")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.labels(), tabs, "탭을 더 만들지 않는다")
        self.assertEqual(len(self.s.panes_in("a")), 3)
        first, second = self.s.agent("a-impl"), self.s.agent("a-impl2")
        self.assertIsNotNone(first, "첫째 구현 칸은 그대로")
        self.assertIsNotNone(second)
        self.assertEqual(second["tab_id"], self.s.tab_id("a"))
        start = next(l for l in self.s.ledger() if l.get("kind") == "start" and l.get("name") == "a-impl2")
        self.assertEqual((start["track"], start["role"]), ("a", "impl"))

    def test_n을_같은_구현_이름으로_다시_주면_칸을_만들지_않고_2다(self):
        self.assertEqual(self.track("a", "verify").returncode, 0)
        self.assertEqual(self.track("a", "impl", "--", "-n", "a-impl2").returncode, 0)
        before = len(self.s.panes())
        r = self.track("a", "impl", "--", "-n", "a-impl2")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("a-impl2 에이전트가 이미 있다", r.stderr)
        self.assertEqual(len(self.s.panes()), before)

    def test_track은_신뢰_값_한_칸만_쓰고_백업을_남긴다(self):
        original = self.s.claude_json.read_text(encoding="utf-8")
        r = self.track("a", "verify")
        self.assertEqual(r.returncode, 0, r.stderr)
        folder = os.path.realpath(str(self.s.work))
        expected = json.loads(original)
        expected["projects"][folder] = {"hasTrustDialogAccepted": True}
        self.assertEqual(self.s.claude_json.read_text(encoding="utf-8"), dumps2(expected))
        self.assertEqual(stat.S_IMODE(os.stat(self.s.claude_json).st_mode), 0o644, "원본 권한 그대로")
        backups = sorted((self.s.state / "backup").iterdir())
        self.assertEqual(len(backups), 1)
        self.assertRegex(backups[0].name, BACKUP)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), original)
        self.assertEqual(stat.S_IMODE(os.stat(backups[0]).st_mode), 0o600)
        # 이미 신뢰인 폴더면 쓰지도 백업하지도 않는다
        r = self.track("b", "verify")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(list((self.s.state / "backup").iterdir())), 1)
        self.assertEqual(self.s.claude_json.read_text(encoding="utf-8"), dumps2(expected))

    def test_claude_json이_깨졌으면_파일을_그대로_두고_칸은_띄우고_4다(self):
        self.s.claude_json.write_text("{broken", encoding="utf-8")
        r = self.track("a", "verify")
        self.assertEqual(r.returncode, 4, r.stderr)
        self.assertEqual(self.s.claude_json.read_text(encoding="utf-8"), "{broken")
        backup = self.s.state / "backup"
        self.assertEqual(list(backup.iterdir()) if backup.exists() else [], [])
        self.assertIsNotNone(self.s.agent("a-verify"))

    def test_track은_장부에_시작_줄을_쓴다(self):
        r = self.track("a", "verify")
        self.assertEqual(r.returncode, 0, r.stderr)
        starts = [l for l in self.s.ledger() if l.get("kind") == "start" and l.get("name") == "a-verify"]
        self.assertEqual(len(starts), 1)
        line = starts[0]
        self.assertEqual(set(line), {"kind", "name", "track", "role", "session_id", "cwd", "pane_id", "started_at"})
        self.assertEqual((line["track"], line["role"], line["cwd"]),
                         ("a", "verify", os.path.realpath(str(self.s.work))))
        self.assertRegex(line["session_id"], UUID)
        self.assertEqual(line["pane_id"], self.s.agent("a-verify")["pane_id"])
        self.assertIsNotNone(datetime.fromisoformat(line["started_at"]).tzinfo)

    def test_track은_session_id를_claude에_넘긴다(self):
        r = self.track("a", "verify", "--", "--model", "haiku")
        self.assertEqual(r.returncode, 0, r.stderr)
        sid = next(l["session_id"] for l in self.s.ledger() if l.get("name") == "a-verify")
        self.assertIn(f"claude --session-id {sid} --model haiku", self.s.fake_lines())


class Given_seat가_없는_세션(unittest.TestCase):
    def test_seat_없이_track을_부르면_2다(self):
        s = HerdrSession(self)
        r = s.seat("track", "a", "--role", "verify", "--cwd", str(s.work))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(s.workspaces(), [])
        self.assertIsNone(s.agent("a-verify"))


class Given_herdr_칸_밖(unittest.TestCase):
    def test_herdr_칸_밖에서_session_없이_부르면_herdr를_부르지_않고_2다(self):
        tmp = Path(tempfile.mkdtemp(prefix="seat-nosession-")).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        log = tmp / "herdr-calls.log"
        fake = tmp / "herdr"
        fake.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\nexit 1\n')
        fake.chmod(0o755)
        env = clean_env({"PATH": f"{tmp}:{os.environ.get('PATH', '')}",
                         "SEAT_STATE_DIR": str(tmp / "state"), "SEAT_CLAUDE_JSON": str(tmp / "claude.json")})
        for args in (["track", "a", "--role", "verify", "--cwd", str(tmp)], ["up", "--cwd", str(tmp)]):
            with self.subTest(args=args[0]):
                r = run_seat(args, env=env)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertTrue(r.stderr.strip(), "이유를 stderr에 쓴다")
        self.assertFalse(log.exists(), "herdr를 한 번도 부르지 않는다")
        self.assertFalse((tmp / "claude.json").exists())


if __name__ == "__main__":
    unittest.main()
