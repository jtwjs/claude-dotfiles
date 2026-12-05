"""Step 6 — 상태판 바퀴가 질문 파일 · gh · 단계를 읽어 새 꼴로 그리고 board.json을 쓴다 (AC-3 · AC-9 · AC-22 · AC-26).

`seat up`이 띄운 상태판을 그대로 쓴다. 질문은 지휘처럼 `seat.py ask`로 쓴다. gh는 가짜(test_support.FakeGh).
herdr · cc가 없으면 건너뛴다. 값 · 경로는 모두 가짜. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from test_board_herdr import FAST, BoardTest
from test_support import GIT, SEAT_PY, FakeGh, HerdrSession, clean_env, make_repo, run_seat

QUICK = ("--timeout-min", "0.05")  # 3초
LONG = ("--timeout-min", "15")


class QuestionBoardTest(BoardTest):
    def ask(self, title, track="alpha", blocks=False):
        args = ["ask", "--track", track, "--repo", "demo", "--title", title, "--question", "무엇을 고르나",
                "--option", "A", "가", "--option", "B", "나", "--recommend", "A", "--reason", "가가 낫다"]
        if blocks:
            args.append("--blocks")
        r = run_seat(args, clean_env(self.s.seat_env), timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def answer(self, label, key="A"):
        r = run_seat(["answer", label, key], clean_env(self.s.seat_env), timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)

    def decision_notes(self) -> list:
        return [n for n in self.notes() if n["title"] == "결정 대기"]

    def wait_text(self, word, timeout=10):
        return self.s.wait_for(lambda: (lambda t: t if word in t else "")(self.board_text()), timeout=timeout)


class Given_질문이_없을_때(QuestionBoardTest):
    def test_Finn_차례가_없으면_없음_한_줄이다(self):
        self.up(*LONG, *FAST)
        text = self.wait_text("Finn 차례")
        lines = text.splitlines()
        self.assertIn("Finn 차례 없음", lines, text)
        self.assertFalse(any(l.startswith("Finn 차례 0") for l in lines), text)

    def test_상태판이_board_json을_쓴다(self):
        self.up(*LONG, *FAST)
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


class Given_질문을_쓸_때(QuestionBoardTest):
    def test_질문_파일에_못_읽는_줄이_있으면_머리_줄에_개수가_있다(self):
        self.ask("하나")
        with open(self.s.state / "questions.jsonl", "a", encoding="utf-8") as f:
            f.write("{반쯤 쓴 줄\n")
        self.up(*LONG, *FAST)
        text = self.wait_text("질문 파일 1줄 못 읽음")
        self.assertIn("질문 파일 1줄 못 읽음", text, self.board_text())
        self.assertTrue(any("F1" in l for l in text.splitlines()), text)

    def test_열린_질문의_트랙은_시간_초과로_깨우지_않고_답하면_다시_센다(self):
        label = self.ask("설계서 그리기", blocks=True)
        self.up(*QUICK, *FAST)
        self.track()
        time.sleep(7)  # 시간 초과 3초의 두 배를 넘겨도 깨우지 않는다
        self.assertEqual(self.wake_lines(), [], self.s.fake_lines())
        self.assertEqual([n for n in self.notes() if n["title"] == "시간 초과"], [], self.notes())
        self.assertIn("답 대기", self.track_line("alpha") or "", self.board_text())
        self.answer(label)
        lines = self.s.wait_for(self.wake_lines, timeout=15)
        self.assertEqual(len(lines), 1, self.s.fake_lines())
        self.assertRegex(lines[0], r"^IN: \[seat\] timeout alpha-verify=idle/\d+m$")

    def test_트랙을_멈추는_새_질문만_알림이_한_번_난다(self):
        self.up(*LONG, *FAST)
        self.assertTrue(self.wait_text("Finn 차례"), "첫 바퀴가 돌아야 한다")
        self.ask("멈추는 질문", blocks=True)
        self.ask("보통 질문")
        notes = self.s.wait_for(self.decision_notes, timeout=10)
        self.assertEqual(len(notes), 1, self.notes())
        self.assertIn("F1", notes[0]["body"])
        self.assertIn("멈추는 질문", notes[0]["body"])
        time.sleep(2)
        self.assertEqual(len(self.decision_notes()), 1, self.notes())

    def test_상태판을_다시_켜도_이미_있던_질문으로_울리지_않는다(self):
        self.ask("이미 있던 질문", blocks=True)
        self.up(*LONG, *FAST)
        self.assertTrue(self.wait_text("F1"), self.board_text())
        time.sleep(2)
        self.assertEqual(self.decision_notes(), [], self.notes())
        env = clean_env(self.s.seat_env)
        second = subprocess.Popen([sys.executable, str(SEAT_PY), "board", "--session", self.s.name, *FAST],
                                  env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: second.poll() is None and second.kill())
        time.sleep(3)
        self.assertIsNone(second.poll(), "두 번째 상태판이 돌고 있어야 한다")
        second.terminate()
        second.wait(timeout=5)
        self.assertEqual(self.decision_notes(), [], self.notes())


class Given_지휘_설정과_gh가_있을_때(QuestionBoardTest):
    def setUp(self):
        if GIT is None:
            self.skipTest("git이 없다")
        self.base = Path(tempfile.mkdtemp(prefix="seat-q6-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.base), True)
        self.gh = FakeGh(self.base)
        self.repo = make_repo(self.base, "demo")
        self.gh.answer_open("demo", [{"number": 186, "title": "정리 줄", "isDraft": False, "headRefName": "f/x"}])
        self.s = HerdrSession(self, extra_env=self.gh.env())
        self.s.claude_json.write_text(json.dumps({"projects": {}}, indent=2), encoding="utf-8")
        self.s.conductor_conf.write_text(json.dumps({"seat": str(self.s.work), "repos": [str(self.repo)]}),
                                         encoding="utf-8")

    def test_blocked_질문_PR이_Finn_차례에_한_줄씩_있다(self):
        self.up(*LONG, *FAST, "--gh-interval", "300")
        pane = self.track()
        self.ask("설계서 그리기", blocks=True)
        self.s.report(pane, "blocked")
        text = self.wait_text("Finn 차례 3", timeout=15)
        lines = text.splitlines()
        self.assertIn("Finn 차례 3", lines, self.board_text())
        q = next(i for i, l in enumerate(lines) if "F1" in l)
        b = next(i for i, l in enumerate(lines) if "승인" in l and "alpha-verify" in l)
        p = next(i for i, l in enumerate(lines) if "PR" in l and "demo#186" in l)
        self.assertIn("⛔", lines[q])
        self.assertIn("정리 줄", lines[p])
        self.assertLess(q, b)
        self.assertLess(b, p)
        self.assertTrue([c for c in self.gh.calls() if c["args"][:2] == ["pr", "list"]], "가짜 gh가 불려야 한다")
