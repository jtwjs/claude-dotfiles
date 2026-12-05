"""seat-panel Step 7 — 상태판 바퀴가 Inbox로 답 대기 · 「결정 대기」 알림 · board.json 새 꼴을 만든다.

AC-18 · AC-19 · AC-20 · AC-21 · AC-37, ADR-003 board.json 꼴. `seat up`이 띄운 상태판을 그대로 쓴다.
Inbox는 가짜 폴더(SEAT_INBOX_DIR, plannotator 0.29.18 꼴), gh는 가짜(test_support.FakeGh), 레포는 시험 git 레포.
herdr · cc · git이 없으면 건너뛴다. 값 · 글은 모두 지어낸 것. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from test_board_herdr import FAST, LONG, BoardTest
from test_inbox_read import msg, project_text, pull, q
from test_support import GIT, FakeGh, HerdrSession, git, make_repo

QUICK = ("--timeout-min", "0.05")  # 3초
TH = "msg_T1aaaa"


def iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def blocked_index(blocked: bool) -> str:
    return json.dumps({"steps": [{"step": 1, "name": "inbox-read", "status": "completed"},
                                 {"step": 2, "name": "wait-lrn", "status": "blocked" if blocked else "pending",
                                  **({"blocked_reason": "lrn 머지 대기"} if blocked else {})}]})


class InboxBoardTest(BoardTest):
    """트랙 worktree = 시험 레포(origin 있음, 브랜치 feature/alpha). 지휘 설정 레포 = 그 레포."""

    def setUp(self):
        if GIT is None:
            self.skipTest("git이 없다")
        self.base = Path(tempfile.mkdtemp(prefix="seat-inbox7-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.base), True)
        self.gh = FakeGh(self.base)
        self.inbox = self.base / "inbox"
        self.s = HerdrSession(self, extra_env=dict(self.gh.env(), SEAT_INBOX_DIR=str(self.inbox)))
        self.s.claude_json.write_text(json.dumps({"projects": {}}, indent=2), encoding="utf-8")
        upstream = make_repo(self.base, "upstream")
        git(self.base, "clone", "-q", str(upstream), str(self.s.work))
        git(self.s.work, "checkout", "-q", "-b", "feature/alpha")
        self.repo = os.path.realpath(str(self.s.work))
        self.s.conductor_conf.write_text(json.dumps({"seat": str(self.base / "seat"), "repos": [self.repo]}),
                                         encoding="utf-8")
        self.pdir = self.inbox / "projects" / "work-abc123"

    # ── Inbox 가짜 자료 ────────────────────────────────────
    def inbox_files(self, messages=(), questions=(), pulls=(), url=True) -> None:
        self.pdir.mkdir(parents=True, exist_ok=True)
        (self.pdir / "project.json").write_text(project_text(name="work", root=self.repo) + "\n", encoding="utf-8")
        for name, rows in (("messages.jsonl", messages), ("questions.jsonl", questions), ("pulls.jsonl", pulls)):
            (self.pdir / name).write_text("".join(r + "\n" for r in rows), encoding="utf-8")
        if url:
            (self.inbox / "inbox.json").write_text(
                json.dumps({"url": "http://localhost:4321/", "token": "TOKEN-SECRET", "pid": 1}), encoding="utf-8")

    def append(self, name: str, row: str) -> None:
        with open(self.pdir / name, "a", encoding="utf-8") as f:
            f.write(row + "\n")

    def thread_msg(self, name="alpha · 결과 채점", attachments=()) -> str:
        return msg(2, TH, TH, created=iso(time.time() - 60), thread_name=name, attachments=attachments)

    def model(self) -> dict:
        try:
            return json.loads((self.s.state / "board.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def wait_model(self, pred, timeout=15):
        return self.s.wait_for(lambda: (lambda m: m if m and pred(m) else None)(self.model()), timeout=timeout)

    def decision_notes(self) -> list:
        return [n for n in self.notes() if n["title"] == "결정 대기"]


class Given_빈_값과_경계(InboxBoardTest):
    def test_Inbox가_없으면_경고하고_답_대기는_없다(self):
        self.up(*QUICK, *FAST, "--gh-interval", "300")
        self.track()
        lines = self.s.wait_for(self.wake_lines, timeout=15)
        self.assertTrue(lines, self.s.fake_lines())
        self.assertRegex(lines[0], r"^IN: \[seat\] timeout alpha-verify=idle/\d+m$")
        self.assertTrue(self.s.wait_for(lambda: "Inbox 없음" in self.board_text(), timeout=10), self.board_text())
        m = self.model()
        self.assertEqual(m["inbox"], {"ok": False, "url": None})
        self.assertEqual(m["finn"], [])


class Given_비정상_입력(InboxBoardTest):
    def test_못_이은_스레드의_열린_질문은_깨움을_막지_않는다(self):
        self.inbox_files(messages=[self.thread_msg(name="규칙 전 이름")],
                         questions=[q(3, f"{TH}:q1", TH, at=iso(time.time() - 30))])
        self.up(*QUICK, *FAST, "--gh-interval", "300")
        self.track()
        lines = self.s.wait_for(self.wake_lines, timeout=15)
        self.assertTrue(lines, self.s.fake_lines())
        m = self.model()
        self.assertEqual([(t["id"], t["track"]) for t in m["threads"]], [(TH, None)])
        qs = [f for f in m["finn"] if f["kind"] == "question"]
        self.assertEqual([(f["thread"], f["track"], f["project"]) for f in qs], [(TH, None, "work")])
        self.assertNotIn("답 대기", self.track_line("alpha") or "", self.board_text())


class Given_실패_경로(InboxBoardTest):
    def test_Inbox_줄이_깨졌으면_개수_경고와_함께_나머지를_쓴다(self):
        self.inbox_files(messages=[self.thread_msg()],
                         questions=["{반쯤 쓴 줄", q(3, f"{TH}:q1", TH, at=iso(time.time() - 30))])
        self.up(*LONG, *FAST, "--gh-interval", "300")
        self.track()
        m = self.wait_model(lambda m: any(f["kind"] == "question" and f.get("track") == "alpha"
                                          for f in m.get("finn", [])))  # 트랙이 열린 뒤 바퀴를 기다린다
        self.assertIsNotNone(m, self.model())
        self.assertIn("Inbox 1줄 못 읽음", m["warnings"])
        self.assertTrue(self.s.wait_for(lambda: "Inbox 1줄 못 읽음" in self.board_text(), timeout=10),
                        self.board_text())
        self.assertEqual([f["track"] for f in m["finn"] if f["kind"] == "question"], ["alpha"])


class Given_상태가_바뀐_뒤(InboxBoardTest):
    def test_트랙_스레드에_열린_질문이_있으면_깨우지_않고_닫히면_닫힌_시각부터_다시_센다(self):
        self.inbox_files(messages=[self.thread_msg()], questions=[q(3, f"{TH}:q1", TH, at=iso(time.time() - 30))])
        self.up(*QUICK, *FAST, "--gh-interval", "300")
        pane = self.track()
        time.sleep(7)  # 시간 초과 3초의 두 배를 넘겨도 깨우지 않는다
        self.assertEqual(self.wake_lines(), [], self.s.fake_lines())
        self.assertIn("답 대기", self.track_line("alpha") or "", self.board_text())
        tokens = self.s.herdr("pane", "get", pane)["result"]["pane"].get("tokens") or {}
        self.assertEqual(tokens.get("waiting"), "답 대기", "사이드바 waiting 토큰도 답 대기")
        self.append("questions.jsonl", q(9, f"{TH}:q1", TH, at=iso(time.time()), set_aside={"at": iso(time.time())}))
        closed = time.time()
        lines = self.s.wait_for(self.wake_lines, timeout=15)
        self.assertEqual(len(lines), 1, self.s.fake_lines())
        self.assertRegex(lines[0], r"^IN: \[seat\] timeout alpha-verify=idle/\d+m$")
        self.assertGreaterEqual(time.time() - closed, 2.0, "닫힌 시각부터 다시 센다")

    def test_blocked_step_트랙은_깨우지_않고_풀리면_그때부터_다시_센다(self):
        index = self.s.work / "phases" / "panel" / "index.json"
        index.parent.mkdir(parents=True)
        index.write_text(blocked_index(True), encoding="utf-8")
        self.up(*QUICK, *FAST, "--gh-interval", "300")
        self.track()
        self.assertTrue(self.s.wait_for(lambda: "⏸ lrn 머지 대기" in self.board_text(), timeout=10),
                        self.board_text())
        time.sleep(7)
        self.assertEqual(self.wake_lines(), [], self.s.fake_lines())
        index.write_text(blocked_index(False), encoding="utf-8")
        freed = time.time()
        lines = self.s.wait_for(self.wake_lines, timeout=15)
        self.assertEqual(len(lines), 1, self.s.fake_lines())
        self.assertGreaterEqual(time.time() - freed, 2.0, "풀린 바퀴부터 다시 센다")
        self.assertNotIn("⏸", self.board_text())

    def test_Stopped_새_질문은_둘째_바퀴부터_결정_대기_알림_한_번이다(self):
        self.inbox_files(messages=[self.thread_msg()],
                         questions=[q(3, f"{TH}:q0", TH, at=iso(time.time() - 30), stopped={"r": 1})])
        self.up(*LONG, *FAST, "--gh-interval", "300")
        self.track()
        self.assertIsNotNone(self.wait_model(lambda m: any(f["kind"] == "question" for f in m.get("finn", []))))
        time.sleep(1.5)
        self.assertEqual(self.decision_notes(), [], "첫 바퀴에 이미 있던 질문으로 울리지 않는다")
        self.append("questions.jsonl", q(4, f"{TH}:q1", TH, at=iso(time.time()), stopped={"r": 1},
                                         prompt="멈추는 새 질문"))
        self.append("questions.jsonl", q(5, f"{TH}:q2", TH, at=iso(time.time()), prompt="보통 새 질문"))
        notes = self.s.wait_for(self.decision_notes, timeout=10)
        self.assertEqual(len(notes), 1, self.notes())
        self.assertIn("멈추는 새 질문", notes[0]["body"])
        self.assertIn("alpha · 결과 채점", notes[0]["body"])
        self.assertIn("work", notes[0]["body"])
        time.sleep(2)
        self.assertEqual(len(self.decision_notes()), 1, self.notes())


class Given_그_밖(InboxBoardTest):
    def test_board_json에_새_칸이_있고_토큰은_없다(self):
        now = time.time()
        wt = self.repo
        self.inbox_files(
            messages=[self.thread_msg(attachments=[f"{wt}/docs/f/DESIGN-DOC.md"])],
            questions=[q(3, f"{TH}:q1", TH, at=iso(now - 30), prompt="무엇을 고르나"),
                       q(4, f"{TH}:q2", TH, at=iso(now - 20), answer={"key": "A", "selected": ["A"]}, revision=1,
                         sent_revision=1, picked_at=iso(now - 10))],
            pulls=[pull(5, TH, "o/work#7", state="open", head="feature/alpha", title="패널 칸"),
                   pull(6, TH, "o/work#6", state="merged", head="feature/alpha", title="지난 PR")])
        self.up(*LONG, *FAST, "--gh-interval", "300")
        self.track()
        m = self.wait_model(lambda m: any(t.get("name") == "alpha-verify" and t.get("thread") for t in m.get("tracks", [])))
        self.assertIsNotNone(m, self.model())
        self.assertEqual(m["projects"], ["work"])
        t = next(t for t in m["tracks"] if t["name"] == "alpha-verify")
        self.assertEqual((t["project"], t["thread"], t["step"], t["blocked"]), ("work", TH, "", []))
        self.assertEqual(m["threads"], [{"id": TH, "project": "work", "name": "alpha · 결과 채점", "track": "alpha",
                                         "last_at": m["threads"][0]["last_at"]}])
        kinds = sorted(f["kind"] for f in m["finn"])
        self.assertEqual(kinds, ["doc", "merge", "question"])
        for f in m["finn"]:
            self.assertEqual((f["project"], f["thread"], f["track"]), ("work", TH, "alpha"), f)
        qf = next(f for f in m["finn"] if f["kind"] == "question")
        self.assertEqual((qf["prompt"], qf["stopped"]), ("무엇을 고르나", False))
        self.assertAlmostEqual(qf["since"], now - 30, delta=2)
        self.assertEqual(next(f for f in m["finn"] if f["kind"] == "doc")["name"], "DESIGN-DOC.md")
        mf = next(f for f in m["finn"] if f["kind"] == "merge")
        self.assertEqual((mf["ref"], mf["title"]), ("o/work#7", "패널 칸"))
        self.assertEqual(m["done_today"]["decisions"], 1)
        self.assertEqual(m["inbox"], {"ok": True, "url": "http://localhost:4321/"})
        text = (self.s.state / "board.json").read_text(encoding="utf-8")
        self.assertNotIn("TOKEN-SECRET", text)
        self.assertFalse(any(f.get("kind") == "pr" for f in m["finn"]), "gh 열린 PR 항목은 없다")


class Given_gh_추가_칸(InboxBoardTest):
    def test_board_json에_최근_일과_볼트_릴리스_칸이_있다(self):
        """seat-panel step 8: 최근 일(시작 · 머지) · 오늘 머지 수 · 볼트 · 하네스 · dotfiles 칸."""
        now = time.time()
        self.gh.answer_merged_list("work", [{"number": 9, "title": "패널 칸", "mergedAt": iso(now - 60)[:-5] + "Z"},
                                            {"number": 8, "title": "옛 PR", "mergedAt": "2020-01-01T00:00:00Z"}])
        (self.s.tmp / "installed_plugins.json").write_text(
            json.dumps({"plugins": {"claude-harness@jtwjs-plugins": [{"version": "0.57.0"}]}}), encoding="utf-8")
        self.up(*LONG, *FAST, "--gh-interval", "300")
        self.track()
        m = self.wait_model(lambda m: any("머지 work#9" in r.get("text", "") for r in m.get("recent") or [])
                            and any("시작 alpha 검증" == r.get("text") for r in m.get("recent") or []))
        self.assertIsNotNone(m, self.model())
        texts = [r["text"] for r in m["recent"]]
        self.assertFalse(any("conductor" in t for t in texts), "지휘 칸 시작은 최근 일에 없다")
        self.assertIn("머지 work#9 패널 칸", texts)
        self.assertEqual(m["done_today"]["merges"], 1, "오늘 머지만 센다")
        self.assertEqual(m["vault"], {"ahead": None}, "지휘 설정에 볼트가 없다")
        self.assertEqual(m["harness"], {"unreleased": None, "installed": "0.57.0"})
        self.assertEqual(m["dotfiles"], {"behind": None})

if __name__ == "__main__":
    import unittest
    unittest.main()
