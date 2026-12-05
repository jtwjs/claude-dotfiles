"""Step 12 — 보는 칸 앱 틀(직접 그리는 화면 · 탭 둘 · Finn 차례 목록 · 근거로 가기). AC-16 · AC-17 · AC-18 · AC-20.

`seat.py view`를 pty에서 띄우고 화면 글로 판정한다. board.json · 질문 파일 · 설계서는 임시 폴더에 가짜로 쓴다.
HOME도 임시 폴더로 둔다(`~` 경로 풀기를 보면서 사용자 홈을 읽지 않게). 마지막 테스트만 이름 붙인 herdr 세션을 쓴다.
파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import tempfile
import time
import unittest
from pathlib import Path

from test_board_herdr import BoardTest
from test_support import ViewPty, clean_env


def ask(label, title, options, recommend, reason, track="claude-dotfiles-seat-view", doc=None, blocks=False):
    row = {"type": "ask", "label": label, "at": "2026-12-05T20:00:00+09:00", "track": track, "repo": "claude-dotfiles",
           "title": title, "question": title + "?", "options": [{"key": k, "text": t} for k, t in options],
           "recommend": recommend, "reason": reason, "blocks": blocks}
    if doc is not None:
        row["doc"] = doc
    return row


def q_item(label, title, track="claude-dotfiles-seat-view", blocks=False):
    return {"kind": "question", "label": label, "track": track, "title": title, "blocks": blocks}


class ViewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="seat-view-test-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.home = self.tmp / "home"
        self.state = self.tmp / "state"
        self.home.mkdir()
        self.state.mkdir()
        self.env = clean_env({
            "HOME": str(self.home),
            "SEAT_STATE_DIR": str(self.state),
            "SEAT_CLAUDE_JSON": str(self.tmp / "claude.json"),
            "SEAT_CLAUDE_PROJECTS": str(self.tmp / "projects"),
            "SEAT_NOTIFY_LOG": str(self.tmp / "notify.jsonl"),
            "SEAT_CONDUCTOR_CONF": str(self.tmp / "conductor.json"),
            "TERM": "xterm-256color",
        })

    # ── 준비 ────────────────────────────────────────────────
    def board(self, finn=(), tracks=(), at=None) -> None:
        model = {"at": time.time() if at is None else at, "conductor": {"name": "conductor-seat", "state": "idle"},
                 "wakes": {"today": 0, "idle": 0, "unknown": 0}, "output_today": None, "warnings": [],
                 "repo_prefixes": ["claude-dotfiles"], "finn": list(finn), "tracks": list(tracks),
                 "cleanup": {"worktrees": [], "verify": [0, 2]}, "gh": {"ok": True, "last_ok": time.time()}}
        tmp = self.state / ".board-test.json"
        tmp.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.state / "board.json")

    def questions(self, *rows) -> None:
        with open(self.state / "questions.jsonl", "a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def worktree(self, name, doc_text=None, under_home=False) -> Path:
        wt = (self.home if under_home else self.tmp) / name
        wt.mkdir(parents=True)
        if doc_text is not None:
            d = wt / "docs" / "feat-2026-12-05"
            d.mkdir(parents=True)
            (d / "DESIGN-DOC.md").write_text(doc_text, encoding="utf-8")
        return wt

    def track(self, wt: Path, name="claude-dotfiles-seat-view-verify", track="claude-dotfiles-seat-view") -> dict:
        return {"name": name, "track": track, "role": "verify", "state": "idle", "phase": "▓▓░░░ 1/2 step-b",
                "waiting": False, "minutes": 1, "worktree": str(wt)}

    def view(self, **kw) -> ViewPty:
        return ViewPty(self, self.env, **kw)

    def header(self, v: ViewPty) -> str:
        lines = v.text().splitlines()
        return lines[0] if lines else ""

    def snapshot(self, *paths) -> dict:
        out = {}
        for p in paths:
            for f in sorted(Path(p).rglob("*")) if Path(p).is_dir() else [Path(p)]:
                if f.is_file():
                    out[str(f)] = (hashlib.sha256(f.read_bytes()).hexdigest(), f.stat().st_mtime_ns)
                else:
                    out[str(f)] = "dir"
        return out


class Given_빈_값과_경계(ViewTest):
    def test_board_json이_없으면_상태판_기록_없음을_보인다(self):
        v = self.view()
        self.assertIsNotNone(v.wait_text("상태판 기록 없음"), v.text())
        self.assertIn("[Finn 차례]", self.header(v))

    def test_열린_트랙에_설계서가_없으면_없음을_보인다(self):
        wt = self.worktree("wt-no-doc")
        self.board(tracks=[self.track(wt)])
        v = self.view()
        self.assertIsNotNone(v.wait_text("[Finn 차례]"), v.text())
        v.send("tab")
        self.assertIsNotNone(v.wait_text("열린 트랙 설계서 없음"), v.text())


class Given_비정상_입력(ViewTest):
    def test_질문에_설계서_경로가_없으면_Enter에_근거_설계서_없음이다(self):
        self.questions(ask("F1", "글꼴 고르기", [("A", "디투코딩"), ("B", "기본 글꼴")], "A", "한글이 고르다"))
        self.board(finn=[q_item("F1", "글꼴 고르기")])
        v = self.view()
        self.assertIsNotNone(v.wait_text("글꼴 고르기"), v.text())
        v.send("enter")
        self.assertIsNotNone(v.wait_text("근거 설계서 없음"), v.text())


class Given_실패_경로(ViewTest):
    def test_보는_칸이_끝나면_터미널_모드와_대체_화면을_되돌린다(self):
        for how in ("q", "SIGTERM"):
            with self.subTest(how=how):
                v = self.view()
                self.assertIsNotNone(v.wait_text("Finn 차례"), v.text())
                self.assertIn(b"\x1b[?1049h", v.raw)
                self.assertNotEqual(v.termios.tcgetattr(v.slave), v.attrs_before, "도는 동안은 원시 모드")
                if how == "q":
                    v.send("q")
                else:
                    v.proc.send_signal(signal.SIGTERM)
                self.assertIsNotNone(v.wait_exit(), "끝나지 않았다")
                self.assertIn(b"\x1b[?1049l", v.raw)
                self.assertIn(b"\x1b[?25h", v.raw, "커서를 다시 보인다")
                self.assertEqual(v.termios.tcgetattr(v.slave), v.attrs_before)


class Given_상태가_바뀐_뒤(ViewTest):
    def test_Tab을_누르면_Finn_차례와_설계서_탭이_바뀐다(self):
        wt = self.worktree("wt-a", "# 알파 설계서\n\n## 1. 한 줄 요약\n알파 본문 줄\n")
        self.board(tracks=[self.track(wt)])
        v = self.view()
        self.assertIsNotNone(v.wait_text("[Finn 차례]"), v.text())
        self.assertNotIn("[설계서]", self.header(v))
        v.send("tab")
        self.assertIsNotNone(v.wait_text("[설계서]"), v.text())
        head = self.header(v)
        self.assertNotIn("[Finn 차례]", head)
        self.assertIn("Finn 차례", head)
        self.assertIn("DESIGN-DOC.md", head)
        self.assertIsNotNone(v.wait_text("알파 본문 줄"), v.text())
        v.send("tab")
        self.assertIsNotNone(v.wait_for(lambda t: t.splitlines()[0].find("[Finn 차례]") >= 0), v.text())

    def test_질문을_고르고_Enter면_그_질문의_설계서가_열린다(self):
        mine = self.worktree("wt-mine", "# 내 설계서\n\n## 3. 전체 구조\n질문 근거 줄\n", under_home=True)
        other = self.worktree("wt-other", "# 다른 트랙 설계서\n\n다른 본문 줄\n")
        doc = "~/wt-mine/docs/feat-2026-12-05/DESIGN-DOC.md"  # 질문 파일에는 홈이 ~로 적힌다
        self.questions(ask("F2", "설계서 그리기", [("A", "표준 라이브러리"), ("B", "다른 길")], "A", "설치가 없다",
                           doc=doc))
        self.board(finn=[q_item("F2", "설계서 그리기")], tracks=[self.track(other)])
        self.assertTrue((mine / "docs").is_dir())
        v = self.view()
        self.assertIsNotNone(v.wait_text("설계서 그리기"), v.text())
        v.send("enter")
        self.assertIsNotNone(v.wait_text("질문 근거 줄"), v.text())
        self.assertIn("[설계서]", self.header(v))
        self.assertIn("DESIGN-DOC.md", self.header(v))
        self.assertNotIn("다른 본문 줄", v.text())
        v.send("esc")
        self.assertIsNotNone(v.wait_for(lambda t: "[Finn 차례]" in t.splitlines()[0]), v.text())

    def test_새로_들어온_질문에_새_표시가_있다(self):
        f1 = ask("F1", "처음 질문", [("A", "가"), ("B", "나")], "A", "이유 하나")
        self.questions(f1)
        self.board(finn=[q_item("F1", "처음 질문")])
        v = self.view()
        self.assertIsNotNone(v.wait_text("처음 질문"), v.text())
        self.questions(ask("F2", "나중 질문", [("A", "다"), ("B", "라")], "B", "이유 둘"))
        self.board(finn=[q_item("F1", "처음 질문"), q_item("F2", "나중 질문")])
        self.assertIsNotNone(v.wait_text("나중 질문"), v.text())
        self.assertTrue(v.line("나중 질문").rstrip().endswith("새"), v.text())
        self.assertFalse(v.line("처음 질문").rstrip().endswith("새"), v.text())
        v.send("down")
        got = v.wait_for(lambda t: "●" in (v.line("나중 질문") or "") and not v.line("나중 질문").rstrip().endswith("새"))
        self.assertIsNotNone(got, v.text())


class Given_다른_쓰기가_섞였을_때(ViewTest):
    def test_보는_칸이_도는_동안_질문_파일에_줄이_붙어도_다시_읽는다(self):
        (self.state / "questions.jsonl").write_text("", encoding="utf-8")
        self.board(finn=[q_item("F2", "나중에 적힌 질문")])
        v = self.view()
        self.assertIsNotNone(v.wait_text("나중에 적힌 질문"), v.text())
        v.pump(1.5)
        self.assertNotIn("옵션알파", v.text())
        self.questions(ask("F2", "나중에 적힌 질문", [("A", "옵션알파"), ("B", "옵션베타")], "A", "다시 읽기"))
        self.assertIsNotNone(v.wait_text("옵션알파", timeout=6), v.text())  # 키를 누르지 않았다


class Given_그_밖(ViewTest):
    def test_트랙을_멈춘_질문이_맨_위이고_고르면_선택지_추천_이유가_펼쳐진다(self):
        self.questions(
            ask("F3", "릴리스 할까요", [("A", "지금"), ("B", "다음 주")], "B", "기다릴 것이 있다",
                track="claude-dotfiles-harness-x"),
            ask("F2", "설계서 그리기", [("A", "표준 라이브러리로 직접"), ("B", "리치 설치"), ("C", "글로우 설치")], "A",
                "설치 단계가 늘지 않는다", blocks=True))
        self.board(finn=[
            {"kind": "pr", "repo": "claude-harness", "number": 186, "title": "정리 줄"},
            {"kind": "blocked", "name": "claude-dotfiles-seat-view-impl", "minutes": 4},
            q_item("F3", "릴리스 할까요", track="claude-dotfiles-harness-x"),
            q_item("F2", "설계서 그리기", blocks=True),
        ])
        v = self.view()
        self.assertIsNotNone(v.wait_text("답: 지휘 채팅에 「F2 A」"), v.text())
        rows = v.text().splitlines()
        idx = lambda word: next(i for i, l in enumerate(rows) if word in l)
        f2 = rows[idx("설계서 그리기")]
        self.assertIn("●", f2)
        self.assertIn("F2", f2)
        self.assertIn("⛔", f2)
        self.assertIn("seat-view", f2)
        self.assertNotIn("claude-dotfiles-seat-view", f2, "짧은 트랙 이름")
        self.assertLess(idx("설계서 그리기"), idx("릴리스 할까요"))
        self.assertLess(idx("릴리스 할까요"), idx("claude-dotfiles-seat-view-impl"))
        self.assertLess(idx("claude-dotfiles-seat-view-impl"), idx("#186"))
        rec = v.line("표준 라이브러리로 직접")
        self.assertIsNotNone(rec, v.text())
        self.assertIn("← 추천", rec)
        self.assertNotIn("← 추천", v.line("리치 설치") or "")
        self.assertIsNotNone(v.line("이유: 설치 단계가 늘지 않는다"), v.text())

    def test_어떤_키를_눌러도_질문_파일과_설계서가_그대로다(self):
        wt = self.worktree("wt-ro", "# 읽기 전용\n\n" + "\n".join(f"줄 {i}" for i in range(80)) + "\n")
        doc = str(wt / "docs" / "feat-2026-12-05" / "DESIGN-DOC.md")
        self.questions(ask("F1", "읽기만 하나", [("A", "예"), ("B", "아니오")], "A", "쓰지 않는다", doc=doc))
        self.board(finn=[q_item("F1", "읽기만 하나")], tracks=[self.track(wt)])
        before = self.snapshot(self.state, wt)
        v = self.view()
        self.assertIsNotNone(v.wait_text("읽기만 하나"), v.text())
        v.send("down", "up", "j", "k", "enter", "pgdn", "space", "pgup", "down", "left", "right", "esc",
               "tab", "pgdn", "tab", "enter", "esc")
        v.pump(1.5)
        v.send("q")
        self.assertIsNotNone(v.wait_exit(), "끝나지 않았다")
        self.assertEqual(self.snapshot(self.state, wt), before)


class Given_seat_up(BoardTest):
    def view_pane(self) -> str:
        cp = self.conductor_pane()
        layout = self.s.herdr("pane", "layout", "--pane", cp)["result"]["layout"]
        return max((p for p in layout["panes"] if p["pane_id"] != cp), key=lambda p: p["rect"]["y"])["pane_id"]

    def test_seat_up이_아래_칸에_보는_칸을_띄운다(self):
        self.up()
        pane = self.view_pane()
        got = self.s.wait_for(lambda: "Finn 차례" in self.s.read_pane(pane), timeout=15)
        self.assertTrue(got, self.s.read_pane(pane))


if __name__ == "__main__":
    unittest.main()
