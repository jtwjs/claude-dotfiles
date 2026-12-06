"""seat-panel Step 4 — Inbox 자료 파일을 읽기만으로 읽는다 (AC-9 · AC-10 · AC-11 · AC-12).

가짜 자료는 plannotator 0.29.18 꼴(줄마다 v · seq · at · kind · id · record)만 쓴다. 값 · 글은 모두 지어낸 것.
질문 상태 규칙은 plannotator inboxQuestionState 그대로(step4.md). 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import seat

PRJ = "prj_demo01"


def ep(ts: str) -> float:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()


def T(sec: int) -> str:
    return f"2026-12-06T00:{sec // 60:02d}:{sec % 60:02d}.000Z"


def line(seq, kind, rid, record, at=None) -> str:
    return json.dumps({"v": 1, "seq": seq, "at": at or T(seq), "kind": kind, "id": rid, "record": record},
                      ensure_ascii=False)


def project_text(name="demo", root="/tmp/x/demo") -> str:
    return line(1, "project", PRJ, {"id": PRJ, "key": "k", "name": name, "root": root, "created_at": T(1)})


def msg(seq, mid, thread, author="agent", created=None, resolved=None, attachments=(), thread_name=None,
        subject="제목") -> str:
    rec = {"id": mid, "project_id": PRJ, "thread_id": thread, "reply_to": None if mid == thread else thread,
           "author": {"kind": author, "name": "Claude Code" if author == "agent" else "사람"},
           "subject": subject, "body": "본문", "created_at": created or T(seq), "resolved_at": resolved,
           "thread_name": thread_name,
           "attachments": [{"id": f"att_{i}", "path": p, "named_path": None, "name": os.path.basename(p),
                            "kind": "markdown" if p.endswith(".md") else "html", "sent_sha256": "0", "size": 1,
                            "sent_at": T(seq), "sent_mtime": T(seq)} for i, p in enumerate(attachments)]}
    return line(seq, "message", mid, rec)


def qrec(qid, mid, **kw) -> dict:
    rec = {"id": qid, "project_id": PRJ, "message_id": mid, "key": qid.split(":")[-1], "position": 0,
           "kind": "single", "prompt": f"{qid} 무엇을 고르나", "parsed": {}, "stopped": None, "holds_up": [],
           "asked_by_agent_id": "a", "answer": None, "revision": 0, "sent_revision": 0, "picked_by": None,
           "picked_at": None, "sent_reply_id": None}
    rec.update(kw)
    return rec


def q(seq, qid, mid, at=None, **kw) -> str:
    return line(seq, "question", qid, qrec(qid, mid, **kw), at=at)


def pull(seq, thread, ref, state="open", head="feature/alpha", title="제목") -> str:
    rid = f"{thread}:{ref}"
    return line(seq, "thread_pull", rid, {"id": rid, "project_id": PRJ, "thread_id": thread, "pull": ref,
                                          "url": "https://github.com/o/r/pull/1", "added_by": {},
                                          "added_at": T(seq), "state": state, "title": title, "base": "main",
                                          "head": head, "read_at": None})


ANSWER = {"key": "A", "selected": ["A"]}


class Given_빈_값과_경계(unittest.TestCase):
    def test_Inbox_폴더가_없으면_ok_거짓이다(self):
        tmp = Path(tempfile.mkdtemp(prefix="seat-inbox-")).resolve()
        self.addCleanup(shutil.rmtree, str(tmp), True)
        empty = {"ok": False, "url": None, "projects": [], "bad": 0}
        self.assertEqual(seat.inbox_load(str(tmp / "없음"), {}), empty)
        self.assertEqual(seat.inbox_load(str(tmp), {}), empty, "projects 폴더가 없다")
        self.assertEqual(seat.inbox_project("", [], [], []), (None, [], 0))
        with mock.patch.dict(os.environ, {"SEAT_INBOX_DIR": str(tmp / "다른곳")}):
            self.assertEqual(seat._inbox_dir(), str(tmp / "다른곳"))
        with mock.patch.dict(os.environ, {"HOME": str(tmp)}):
            os.environ.pop("SEAT_INBOX_DIR", None)
            self.assertEqual(seat._inbox_dir(), os.path.join(str(tmp), ".plannotator", "inbox"))


class Given_비정상_입력(unittest.TestCase):
    def test_깨진_줄은_세고_다른_줄은_읽는다(self):
        messages = [msg(2, "msg_T1aaaa", "msg_T1aaaa", thread_name="alpha · 주제"), "{반쯤 쓴 줄"]
        questions = [q(3, "msg_T1aaaa:q1", "msg_T1aaaa"), "[1, 2]", json.dumps({"v": 1, "seq": 4}),
                     json.dumps({"v": 1, "seq": 5, "record": {"prompt": "id 없음"}}),
                     q(6, "msg_ZZzzzz:q1", "msg_ZZzzzz")]  # 모르는 메시지의 질문은 버린다(깨진 줄 아님)
        project, threads, bad = seat.inbox_project(project_text(), messages, questions, ["�깨짐"])
        self.assertEqual(project, {"name": "demo", "root": "/tmp/x/demo"})
        self.assertEqual(bad, 5)
        self.assertEqual([t["id"] for t in threads], ["msg_T1aaaa"])
        self.assertEqual([o["id"] for o in threads[0]["open"]], ["msg_T1aaaa:q1"])
        project, threads, _ = seat.inbox_project("{깨진 프로젝트", messages, questions, [])
        self.assertIsNone(project)
        self.assertEqual(len(threads), 1, "프로젝트 글이 깨져도 스레드는 낸다")


class Given_실패_경로(unittest.TestCase):
    def test_닫힘_규칙마다_사람_몫이_아니다(self):
        st = seat.inbox_question_state
        cases = [
            (dict(superseded_by={"id": "x"}), False, "superseded"),
            (dict(answered_in_reply={"id": "r"}), False, "answered_in_reply"),
            (dict(kind="action", action_result={"by": "agent"}), False, "closed"),
            ({}, True, "closed"),
            (dict(set_aside={"at": T(9)}), False, "closed"),
            (dict(kind="action"), False, "open"),
            (dict(kind="action", action_result={"by": "person"}, revision=1, sent_revision=1), False, "sent"),
            (dict(kind="action", action_result={"by": "person"}, revision=1, sent_revision=0), False, "picked"),
            ({}, False, "open"),
            (dict(answer=ANSWER, revision=2, sent_revision=2), False, "sent"),
            (dict(answer=ANSWER, revision=1, sent_revision=0), False, "picked"),
            (dict(answer=ANSWER, revision=0, sent_revision=0), False, "picked"),
            (dict(superseded_by={"id": "x"}, answer=None), True, "superseded"),
        ]
        for kw, archived, want in cases:
            with self.subTest(kw=kw, archived=archived):
                self.assertEqual(st(qrec("msg_T1aaaa:q", "msg_T1aaaa", **kw), archived), want)
        th = "msg_T1aaaa"
        questions = [
            q(3, f"{th}:a", th, superseded_by={"id": "x"}),
            q(4, f"{th}:b", th, answered_in_reply={"id": "r"}),
            q(5, f"{th}:c", th, set_aside={"at": T(5)}),
            q(6, f"{th}:d", th, answer=ANSWER, revision=1, sent_revision=1, picked_at=T(6)),
            q(7, f"{th}:e", th, answer=ANSWER, revision=1, sent_revision=0, picked_at=T(7)),
            q(8, f"{th}:f", th, stopped={"reason": "멈춤"}),
        ]
        _, threads, _ = seat.inbox_project(project_text(), [msg(2, th, th)], questions, [])
        t = threads[0]
        self.assertEqual([o["id"] for o in t["open"]], [f"{th}:e", f"{th}:f"])
        self.assertEqual([o["stopped"] for o in t["open"]], [False, True])
        self.assertEqual(t["closed_at"], ep(T(6)), "닫힌 질문(a~d)의 마지막 줄 시각 중 최대")
        self.assertEqual(t["picked"], [ep(T(6))], "사람 몫이 아닌 질문 중 고른 시각이 있는 것")


class Given_상태가_바뀐_뒤(unittest.TestCase):
    def test_같은_id는_seq가_가장_큰_줄이고_보관_뒤_새_질문만_사람_몫이다(self):
        th = "msg_T1aaaa"
        wt = "/tmp/x/demo-alpha"
        messages = [
            msg(2, th, th, created=T(2), thread_name="alpha · 주제", attachments=[f"{wt}/docs/f/OLD.md"]),
            msg(10, th, th, created=T(2), resolved=T(10), thread_name="alpha · 주제",
                attachments=[f"{wt}/docs/f/OLD.md"]),
            msg(11, "msg_P1pppp", th, author="person", created=T(11)),
            msg(12, "msg_M2mmmm", th, created=T(12), attachments=[f"{wt}/docs/f/DESIGN.md", "/tmp/y/view.html"]),
        ]
        questions = [
            q(3, f"{th}:q1", th, at=T(3)),
            q(9, f"{th}:q1", th, answer=ANSWER, revision=1, sent_revision=1, picked_at=T(8)),
            q(4, f"{th}:q2", th, at=T(4)),                       # 보관 전 열린 질문 → 보관으로 닫힘
            q(13, "msg_M2mmmm:q3", "msg_M2mmmm", at=T(13), stopped={"r": 1}),
            q(14, "msg_M2mmmm:q3", "msg_M2mmmm", at=T(14), stopped={"r": 1}),  # 같은 id, 나중 줄
        ]
        pulls = [pull(15, th, "o/r#7", state="open"), pull(16, th, "o/r#7", state="merged")]
        _, threads, bad = seat.inbox_project(project_text(), messages, questions, pulls)
        self.assertEqual(bad, 0)
        t = threads[0]
        self.assertEqual(t["id"], th)
        self.assertEqual(t["name"], "alpha · 주제")
        self.assertEqual(t["last_at"], ep(T(12)))
        self.assertEqual(t["open"], [{"id": "msg_M2mmmm:q3", "prompt": "msg_M2mmmm:q3 무엇을 고르나",
                                      "since": ep(T(13)), "stopped": True}], "since는 그 id 첫 줄 at")
        self.assertEqual(t["closed_at"], ep(T(10)), "q2는 보관 줄 시각에 닫힘")
        self.assertEqual(t["picked"], [ep(T(8))])
        self.assertEqual(t["doc"], {"name": "DESIGN.md", "open": 1}, "사람 답장 뒤 에이전트 메시지의 마크다운 첨부")
        self.assertEqual(t["pulls"], [{"ref": "o/r#7", "title": "제목", "state": "merged", "head": "feature/alpha"}])
        self.assertEqual(sorted(t["paths"]), sorted([f"{wt}/docs/f/OLD.md", f"{wt}/docs/f/DESIGN.md",
                                                     "/tmp/y/view.html"]))
        unarchived = messages + [msg(17, th, th, created=T(2), resolved=None, thread_name="alpha · 주제")]
        _, threads, _ = seat.inbox_project(project_text(), unarchived, questions, pulls)
        self.assertEqual(sorted(o["id"] for o in threads[0]["open"]), sorted([f"{th}:q2", "msg_M2mmmm:q3"]),
                         "보관이 풀리면(마지막 줄 resolved_at 없음) 보관으로 닫힌 질문이 다시 사람 몫")
        self.assertIsNone(seat.inbox_project(project_text(), [msg(2, th, th, subject="")], [], [])[1][0]["doc"])
        self.assertEqual(seat.inbox_project(project_text(), [msg(2, th, th, subject="제목만")], [], [])[1][0]["name"],
                         "제목만", "thread_name이 없으면 subject")


class Given_다른_쓰기가_섞였을_때(unittest.TestCase):
    def test_파일이_안_바뀌면_다시_읽지_않고_바뀌면_다시_읽는다(self):
        root = Path(tempfile.mkdtemp(prefix="seat-inbox-")).resolve()
        self.addCleanup(shutil.rmtree, str(root), True)
        d = root / "projects" / "demo-abc123"
        d.mkdir(parents=True)
        th = "msg_T1aaaa"
        (d / "project.json").write_text(project_text() + "\n", encoding="utf-8")
        (d / "messages.jsonl").write_text(msg(2, th, th, thread_name="alpha · 주제") + "\n", encoding="utf-8")
        (d / "questions.jsonl").write_text(q(3, f"{th}:q1", th) + "\n", encoding="utf-8")
        (root / "inbox.json").write_text(json.dumps({"url": "http://localhost:4321/", "token": "TOKEN-SECRET",
                                                     "pid": 1}), encoding="utf-8")
        before = {p: p.stat().st_mtime_ns for p in root.rglob("*")}
        cache: dict = {}
        with mock.patch.object(seat, "inbox_project", wraps=seat.inbox_project) as spy:
            got = seat.inbox_load(str(root), cache)
            self.assertEqual(spy.call_count, 1)
            self.assertTrue(got["ok"])
            self.assertEqual(got["url"], "http://localhost:4321/")
            self.assertNotIn("TOKEN-SECRET", json.dumps(got, ensure_ascii=False), "토큰은 돌려주지 않는다")
            self.assertEqual(got["bad"], 0)
            self.assertEqual([(p["dir"], p["project"]["name"]) for p in got["projects"]], [("demo-abc123", "demo")])
            self.assertEqual(len(got["projects"][0]["threads"][0]["open"]), 1)
            again = seat.inbox_load(str(root), cache)
            self.assertEqual(spy.call_count, 1, "네 파일이 그대로면 다시 읽지 않는다")
            self.assertEqual(again["projects"], got["projects"])
            with open(d / "questions.jsonl", "a", encoding="utf-8") as f:
                f.write(q(4, f"{th}:q1", th, set_aside={"at": T(4)}) + "\n")
            third = seat.inbox_load(str(root), cache)
            self.assertEqual(spy.call_count, 2, "바뀐 바퀴에만 다시 읽는다")
            self.assertEqual(third["projects"][0]["threads"][0]["open"], [])
        for p, m in before.items():
            if p.name != "questions.jsonl":
                self.assertEqual(p.stat().st_mtime_ns, m, f"{p.name}을 바꾸면 안 된다")
        self.assertEqual(sorted(p.name for p in root.rglob("*")),
                         sorted(["projects", "demo-abc123", "project.json", "messages.jsonl", "questions.jsonl",
                                 "inbox.json"]), "Inbox 폴더에 아무것도 만들지 않는다")


if __name__ == "__main__":
    unittest.main()
