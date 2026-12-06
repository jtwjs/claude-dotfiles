"""seat-panel Step 10 — 오른쪽 칸 앱: board.json으로 그리고 숫자 키로 그 줄 스레드를 연다 (AC-3 · AC-28 · AC-29).

`seat.py view`를 pty에서 띄우고 화면 글로 판정한다(옛 test_view_app 자리). board.json은 임시 폴더에 가짜로 쓴다.
plannotator · open은 가짜 실행 파일(받은 인자를 적는다)이고 진짜 브라우저 · Inbox를 건드리지 않는다. HOME도 임시 폴더.
마지막 클래스만 이름 붙인 herdr 세션을 쓴다. 값 · 글은 모두 지어낸 것. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import signal
import sys
import tempfile
import time
import unittest
from pathlib import Path

from test_board_herdr import BoardTest
from test_panel_render import MODEL
from test_support import ViewPty, clean_env

FAKE_PLANNOTATOR = """#!{python}
import json, os, sys
with open(os.environ["FAKE_PLANNOTATOR_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
if "--background" in sys.argv:
    import time
    time.sleep(float(os.environ.get("FAKE_INBOX_SLEEP", "0")))
    sys.stdout.write(os.environ.get("FAKE_INBOX_OUT", "http://localhost:4321/\\n"))
    sys.exit(int(os.environ.get("FAKE_INBOX_EXIT", "0")))
"""
FAKE_OPEN = """#!{python}
import json, os, sys
with open(os.environ["FAKE_OPEN_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
sys.exit(int(os.environ.get("FAKE_OPEN_EXIT", "0")))
"""


class PanelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="seat-panel-test-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.home = self.tmp / "home"
        self.state = self.tmp / "state"
        self.bin = self.tmp / "bin"
        for d in (self.home, self.state, self.bin):
            d.mkdir()
        for name, body in (("plannotator", FAKE_PLANNOTATOR), ("open", FAKE_OPEN)):
            exe = self.bin / name
            exe.write_text(body.format(python=sys.executable), encoding="utf-8")
            exe.chmod(0o755)
        self.log = self.tmp / "plannotator.log"
        self.open_log = self.tmp / "open.log"
        self.env = clean_env({
            "HOME": str(self.home),
            "PATH": str(self.bin),  # 진짜 plannotator가 PATH에 없다
            "FAKE_PLANNOTATOR_LOG": str(self.log),
            "FAKE_OPEN_LOG": str(self.open_log),
            "SEAT_STATE_DIR": str(self.state),
            "SEAT_CLAUDE_JSON": str(self.tmp / "claude.json"),
            "SEAT_CLAUDE_PROJECTS": str(self.tmp / "projects"),
            "SEAT_NOTIFY_LOG": str(self.tmp / "notify.jsonl"),
            "SEAT_CONDUCTOR_CONF": str(self.tmp / "conductor.json"),
            "SEAT_INBOX_DIR": str(self.tmp / "inbox"),
            "SEAT_PLUGINS_JSON": str(self.tmp / "installed_plugins.json"),
            "TERM": "xterm-256color",
        })

    def board(self, m=None, **changes) -> dict:
        m = copy.deepcopy(MODEL if m is None else m)
        m.update(copy.deepcopy(changes))
        shift = time.time() - m["at"]  # 모형 시각을 지금으로 옮긴다(몇 분째 글이 테스트 중에 안 바뀌게)
        m["at"] += shift
        for f in m.get("finn") or []:
            if isinstance(f.get("since"), (int, float)):
                f["since"] += shift
        for row in (m.get("threads") or []) + (m.get("recent") or []):
            for k in ("last_at", "at"):
                if isinstance(row.get(k), (int, float)):
                    row[k] += shift
        tmp = self.state / ".board-test.json"
        tmp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.state / "board.json")
        return m

    def view(self, **kw) -> ViewPty:
        return ViewPty(self, self.env, **kw)

    def calls(self) -> list:
        return [json.loads(l) for l in self.log.read_text(encoding="utf-8").splitlines()] if self.log.exists() else []

    def opens(self) -> list:
        if not self.open_log.exists():
            return []
        return [json.loads(l) for l in self.open_log.read_text(encoding="utf-8").splitlines()]

    def snapshot(self, *paths) -> dict:
        out = {}
        for p in paths:
            for f in sorted(Path(p).rglob("*")):
                if "Library/Caches" in str(f):
                    continue  # macOS 시스템 파이썬 3.9가 HOME 아래에 pycache를 쓴다(우리 쓰기 아님, 리뷰 1회차 실측)
                out[str(f)] = (hashlib.sha256(f.read_bytes()).hexdigest(), f.stat().st_mtime_ns) if f.is_file() else "d"
        return out


class Given_빈_값과_경계(PanelTest):
    def test_board_json이_없으면_상태판_기록_없음이다(self):
        v = self.view()
        self.assertIsNotNone(v.wait_text("상태판 기록 없음"), v.text())
        self.assertIn("내 차례", v.text(), "seat-read: 기록이 없을 때도 머리 낱말은 「내 차례」다")
        self.assertNotIn("Finn 차례", v.text())
        v.send("1")
        v.pump(1.0)
        self.assertEqual(self.calls(), [], "그릴 줄이 없으면 숫자 키도 아무것도 열지 않는다")


class Given_비정상_입력(PanelTest):
    def test_스레드_없는_줄의_숫자_키는_안내_한_줄이다(self):
        bad = "msg_bad id;rm"
        threads = [dict(t, id=bad) if t["id"] == "msg_X1xxxx" else t for t in MODEL["threads"]]
        finn = [dict(f, thread=bad) if f.get("thread") == "msg_X1xxxx" else f for f in MODEL["finn"]]
        self.board(threads=threads, finn=finn)
        v = self.view()
        self.assertIsNotNone(v.wait_text("결과 채점"), v.text())
        for key in ("9", "7", "4"):  # 없는 번호 · 숫자 키 줄 수 밖 · 꼴이 틀린 스레드 id(seat-read: 스레드 없는 줄엔 숫자가 없다)
            with self.subTest(key=key):
                v.send(key)
                self.assertIsNotNone(v.wait_text("열 스레드 없음"), v.text())
        v.pump(1.0)
        self.assertEqual(self.calls(), [])


class Given_실패_경로(PanelTest):
    def test_plannotator가_없으면_안내_한_줄이다(self):
        (self.bin / "plannotator").unlink()
        self.board()
        v = self.view()
        self.assertIsNotNone(v.wait_text("결과 채점"), v.text())
        v.send("1")
        self.assertIsNotNone(v.wait_text("못 엶 · plannotator 없음"), v.text())

    def test_열기에_실패하면_못_엶과_이유가_남는다(self):
        cases = (("exit", {"FAKE_INBOX_EXIT": "1"}, "못 엶 · Inbox 주소 없음", False),
                 ("다른 주소", {"FAKE_INBOX_OUT": "https://example.com/\n"}, "못 엶 · Inbox 주소 없음", False),
                 ("빈 출력", {"FAKE_INBOX_OUT": ""}, "못 엶 · Inbox 주소 없음", False),
                 ("Inbox 응답 없음", {"FAKE_INBOX_SLEEP": "7"}, "못 엶 · Inbox 응답 없음", False),
                 ("브라우저 실패", {"FAKE_OPEN_EXIT": "1"}, "못 엶 · 브라우저 실행 실패", True))
        self.board()
        for name, extra, word, opened in cases:
            with self.subTest(name=name):
                if self.open_log.exists():
                    self.open_log.unlink()
                v = ViewPty(self, dict(self.env, **extra))
                try:
                    self.assertIsNotNone(v.wait_text("결과 채점"), v.text())
                    v.send("1")
                    self.assertIsNotNone(v.wait_text(word, timeout=12), v.text())
                    v.pump(4.0)  # 성공 문구가 지워지는 시간보다 길게 기다린다
                    self.assertIn(word, v.text(), "실패 문구는 남는다")
                    self.assertEqual(bool(self.opens()), opened, "주소를 못 받으면 브라우저를 부르지 않는다")
                finally:
                    v.send("q")
                    v.wait_exit()

    def test_open이_없으면_못_엶과_이유다(self):
        (self.bin / "open").unlink()
        self.board()
        v = self.view()
        self.assertIsNotNone(v.wait_text("결과 채점"), v.text())
        v.send("1")
        self.assertIsNotNone(v.wait_text("못 엶 · open 없음"), v.text())
        self.assertEqual(self.calls(), [])

    def test_보는_칸이_끝나면_터미널_모드와_대체_화면을_되돌린다(self):
        for how in ("q", "SIGTERM"):
            with self.subTest(how=how):
                v = self.view()
                self.assertIsNotNone(v.wait_text("상태판 기록 없음"), v.text())
                self.assertIn(b"\x1b[?1049h", v.raw)
                self.assertNotEqual(v.attrs(), v.attrs_before, "도는 동안은 원시 모드")
                if how == "q":
                    v.send("q")
                else:
                    v.proc.send_signal(signal.SIGTERM)
                self.assertIsNotNone(v.wait_exit(), "끝나지 않았다")
                self.assertIn(b"\x1b[?1049l", v.raw)
                self.assertIn(b"\x1b[?25h", v.raw, "커서를 다시 보인다")
                self.assertEqual(v.attrs(), v.attrs_before)


class Given_상태가_바뀐_뒤(PanelTest):
    def test_숫자_키는_Inbox_주소를_받아_그_줄_스레드를_브라우저로_띄운다(self):
        self.board()
        v = self.view()
        self.assertIsNotNone(v.wait_text("결과 채점"), v.text())
        v.send("1")
        self.assertIsNotNone(v.wait_text("스레드 엶"), v.text())
        v.pump(1.0)
        self.assertIn("스레드 엶", v.text(), "곧바로 지우지 않는다")
        self.assertEqual(self.calls(), [["inbox", "--background"]], "탭을 여는 --open은 부르지 않는다")
        self.assertEqual(self.opens(), [["http://localhost:4321/#thread=msg_L1llll"]])
        self.assertIsNotNone(v.wait_for(lambda t: "스레드 엶" not in t, timeout=6), "연 뒤 몇 초 지나면 문구를 지운다")
        v.send("6")  # seat-read: 숫자 키는 급한 순 내 차례 줄 차례(6 = panel 머지 줄)
        self.assertIsNotNone(v.wait_for(lambda t: len(self.opens()) == 2, timeout=5), self.opens())
        self.assertEqual(self.opens()[1], ["http://localhost:4321/#thread=msg_P1pppp"])
        self.assertIsNone(v.proc.poll(), "열고 나면 칸은 계속 돈다(여는 동안은 최대 몇 초 멈춘다)")

    def test_Tab_Enter_화살표는_화면을_바꾸지_않는다(self):
        self.board()
        v = self.view()
        self.assertIsNotNone(v.wait_text("최근 일"), v.text())
        v.pump(1.5)
        before = v.text()
        v.send("tab", "enter", "up", "down", "left", "right", "esc", "pgdn", "space", "j", "k")
        v.pump(1.5)
        self.assertEqual(v.text(), before)
        self.assertEqual(self.calls(), [])


class Given_다른_쓰기가_섞였을_때(PanelTest):
    def test_칸이_도는_동안_board_json이_바뀌면_다시_그린다(self):
        self.board()
        v = self.view()
        self.assertIsNotNone(v.wait_text("결과 채점"), v.text())
        threads = [dict(t, name="lrn · 새 주제") if t["id"] == "msg_L1llll" else t for t in MODEL["threads"]]
        self.board(threads=threads)
        self.assertIsNotNone(v.wait_text("새 주제", timeout=6), v.text())  # 키를 누르지 않았다


class Given_그_밖(PanelTest):
    def test_어떤_키를_눌러도_상태_폴더가_그대로다(self):
        (self.state / "questions.jsonl").write_text('{"type": "ask", "label": "F1"}\n', encoding="utf-8")
        self.board()
        before = self.snapshot(self.state, self.home)
        v = self.view()
        self.assertIsNotNone(v.wait_text("결과 채점"), v.text())
        v.send("2", "9", "tab", "enter", "esc", "down")
        v.pump(1.0)
        v.send("q")
        self.assertIsNotNone(v.wait_exit(), "끝나지 않았다")
        self.assertEqual(self.snapshot(self.state, self.home), before)


class Given_seat_up(BoardTest):
    def view_pane(self) -> str:
        cp = self.conductor_pane()
        layout = self.s.herdr("pane", "layout", "--pane", cp)["result"]["layout"]
        return max((p for p in layout["panes"] if p["pane_id"] != cp), key=lambda p: p["rect"]["height"])["pane_id"]

    def test_seat_up이_오른쪽_칸을_띄운다(self):
        self.up()
        pane = self.view_pane()
        got = self.s.wait_for(lambda: "내 차례 0" in self.s.read_pane(pane), timeout=15)  # 새 칸에만 있는 줄
        self.assertTrue(got, self.s.read_pane(pane))


if __name__ == "__main__":
    unittest.main()
