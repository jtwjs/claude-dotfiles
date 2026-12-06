"""seat-panel Step 14 — 리뷰 1회차 🟡 셋: 왼쪽 상태판 바깥 글 거르기 · 꼴 틀린 Inbox 레코드 · 첫 바퀴 알림.

herdr는 부르지 않는다(가짜 herdr · 임시 상태 폴더 · 임시 Inbox). gh 조회는 가짜로 바꾼다. 값 · 글은 모두 지어낸 것.
파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import seat
from test_board_left import DEMO_I, DEMO_V, lines_of, model
from test_guards import FakeHerdr, GuardTest
from test_inbox_read import line, msg, project_text, q

EVIL = "\x1b]52;c;ZXZpbA==\x07 \x9b2J \x1b]0;pwned\x07\nline2\x1b[2J"


class Given_비정상_입력(unittest.TestCase):
    def test_왼쪽_상태판의_사유와_단계_글도_제어_신호를_거른다(self):
        tracks = [dict(DEMO_V, phase="▓▓░ 2/3 step" + EVIL, blocked=["사유" + EVIL]), dict(DEMO_I)]
        text = seat.render_board(model(tracks=tracks), 80)
        for bad in ("\x1b]", "\x9b", "\x07", "\x1b[2J", "pwned\x07"):
            self.assertNotIn(bad, text)
        lines = lines_of(model(tracks=tracks), 80)
        k = next(i for i, l in enumerate(lines) if "⏸" in l)
        self.assertTrue(lines[k].startswith("   ⏸ 사유"), lines[k])
        self.assertTrue(lines[k + 1].startswith("정리"), "사유 안 줄바꿈이 줄 배치를 깨지 않는다")
        self.assertFalse(any(l.startswith("line2") for l in lines), lines)


class Given_실패_경로(unittest.TestCase):
    def test_꼴이_틀린_Inbox_레코드는_그_프로젝트만_건너뛴다(self):
        th = "msg_T1aaaa"
        bads = {
            "author가 글": [msg(2, "msg_B1bbbb", "msg_B1bbbb").replace('"author": {"kind": "agent", "name": "Claude Code"}',
                                                                     '"author": "agent"')],
            "메시지 id가 목록": [line(2, "message", "msg_B2bbbb", {"id": ["x"], "thread_id": "msg_B2bbbb",
                                                                "author": {"kind": "agent"}})],
            "보낸 할 일 결과가 글": [msg(2, "msg_B3bbbb", "msg_B3bbbb"),
                                q(3, "msg_B3bbbb:q1", "msg_B3bbbb", kind="action", action_result="done", revision=1,
                                  sent_revision=1).replace("\n", "")],
        }
        for case, lines in bads.items():
            with self.subTest(case=case):
                root = Path(tempfile.mkdtemp(prefix="seat-inbox-")).resolve()
                self.addCleanup(shutil.rmtree, str(root), True)
                good = root / "projects" / "good-aaa111"
                good.mkdir(parents=True)
                (good / "project.json").write_text(project_text(name="good") + "\n", encoding="utf-8")
                (good / "messages.jsonl").write_text(msg(2, th, th, thread_name="alpha · 주제") + "\n", encoding="utf-8")
                (good / "questions.jsonl").write_text(q(3, f"{th}:q1", th) + "\n", encoding="utf-8")
                bad = root / "projects" / "bad-bbb222"
                bad.mkdir(parents=True)
                (bad / "project.json").write_text(project_text(name="bad", root="/tmp/x/bad") + "\n", encoding="utf-8")
                msgs = [l for l in lines if '"kind": "message"' in l]
                qs = [l for l in lines if '"kind": "question"' in l]
                (bad / "messages.jsonl").write_text("".join(l + "\n" for l in msgs), encoding="utf-8")
                (bad / "questions.jsonl").write_text("".join(l + "\n" for l in qs), encoding="utf-8")
                got = seat.inbox_load(str(root), {})  # 예외가 밖으로 나오지 않는다
                self.assertTrue(got["ok"])
                self.assertEqual([p["project"]["name"] for p in got["projects"]], ["good"])
                self.assertGreaterEqual(got["bad"], 1, "건너뛴 프로젝트는 못 읽은 줄로 센다")
                self.assertEqual(len(got["projects"][0]["threads"][0]["open"]), 1)


GH_OK = {"ok": True, "last_ok": 0.0, "candidates": [], "merged": [], "harness": {"unreleased": None},
         "dotfiles": {"behind": None}, "vault": {"ahead": None}}
TH = "msg_D1dddd"


class Given_상태가_바뀐_뒤(GuardTest):
    def notes(self):
        p = self.root / "notify.jsonl"
        return [json.loads(l)["body"] for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    def write_inbox(self, repo: Path, prompts):
        d = self.root / "inbox" / "projects" / "work-abc123"
        d.mkdir(parents=True, exist_ok=True)
        (d / "project.json").write_text(project_text(name="work", root=str(repo)) + "\n", encoding="utf-8")
        (d / "messages.jsonl").write_text(msg(2, TH, TH, thread_name="결정 스레드") + "\n", encoding="utf-8")
        (d / "questions.jsonl").write_text(
            "".join(q(3 + i, f"{TH}:q{i}", TH, prompt=p, stopped="멈춤") + "\n" for i, p in enumerate(prompts)),
            encoding="utf-8")

    def write_conf(self, repo: Path):
        (self.root / "conductor.json").write_text(json.dumps({"repos": [str(repo)]}), encoding="utf-8")

    def test_Inbox가_첫_바퀴에_없었으면_보인_첫_바퀴는_알리지_않는다(self):
        """첫 바퀴에 Inbox나 지휘 설정이 없었으면, 처음 보인 바퀴의 이미 있던 Stopped 질문으로 울리지 않는다."""
        for missing in ("Inbox", "지휘 설정"):
            with self.subTest(missing=missing):
                for p in ("inbox", "conductor.json", "notify.jsonl"):
                    target = self.root / p
                    if target.is_dir():
                        shutil.rmtree(target)
                    elif target.exists():
                        target.unlink()
                repo = Path(os.path.realpath(self.root / "work"))
                repo.mkdir(exist_ok=True)
                if missing == "Inbox":
                    self.write_conf(repo)
                else:
                    self.write_inbox(repo, ["옛 질문 0", "옛 질문 1"])
                with mock.patch.object(seat, "gh_scan", lambda conf, prev, now: dict(GH_OK, last_ok=now)):
                    loop = seat.BoardLoop(FakeHerdr([{"name": "conductor", "agent_status": "idle",
                                                      "pane_id": "p0"}]), "conductor", 15)
                    loop.once(1000.0)
                    self.write_conf(repo)
                    self.write_inbox(repo, ["옛 질문 0", "옛 질문 1"])
                    loop.once(1005.0)
                    self.assertEqual([n for n in self.notes() if "질문" in n], [], "처음 보인 바퀴는 채우기만")
                    self.write_inbox(repo, ["옛 질문 0", "옛 질문 1", "새 질문 2"])
                    loop.once(1010.0)
                    got = [n for n in self.notes() if "질문" in n]
                    self.assertEqual(len(got), 1, got)
                    self.assertIn("새 질문 2", got[0])


if __name__ == "__main__":
    unittest.main()
