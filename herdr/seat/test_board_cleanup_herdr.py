"""Step 7 — 칸 메타데이터(사이드바) · 지울 worktree 깨우기 · 헛깨움 판정 · gh 실패 (AC-2 · AC-7 · AC-11 · AC-12 · AC-27).

`seat up`이 띄운 상태판을 그대로 쓴다. gh는 가짜(test_support.FakeGh), git은 임시 레포 · worktree.
칸 메타데이터는 `pane get`의 tokens · revision으로 본다(빈 값은 tokens에서 빠진다, herdr 0.9.5 실측).
herdr · cc · git이 없으면 건너뛴다. 값 · 경로는 모두 가짜. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from test_board_herdr import FAST, BoardTest, local_midnight
from test_support import GIT, SEAT_PY, FakeGh, HerdrSession, add_worktree, clean_env, git, make_repo


class QuestionBoardTest(BoardTest):
    """옛 test_board_questions_herdr의 도우미 중 남은 것(seat-panel step 2가 질문 명령을 지웠다)."""

    def wait_text(self, word, timeout=10):
        return self.s.wait_for(lambda: (lambda t: t if word in t else "")(self.board_text()), timeout=timeout)

QUICK = ("--timeout-min", "0.05")  # 3초
LONG = ("--timeout-min", "15")
GH_FAST = ("--gh-interval", "1")


def utc(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def local_iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch).astimezone().isoformat(timespec="seconds")


def delivered(epoch: float, name: str = "alpha-verify") -> dict:
    return {"at": local_iso(epoch), "kind": "delivered", "entries": [{"name": name, "state": "idle", "minutes": 15}],
            "reason": ""}


def tool_line(epoch: float, name: str, command: str = "") -> str:
    block = {"type": "tool_use", "id": f"t{epoch}", "name": name, "input": {"command": command} if command else {}}
    return json.dumps({"type": "assistant", "timestamp": utc(epoch), "isSidechain": False,
                       "message": {"id": f"m{epoch}", "stop_reason": "tool_use", "content": [block],
                                   "usage": {"input_tokens": 1, "output_tokens": 1}}})


def end_line(epoch: float) -> str:
    return json.dumps({"type": "assistant", "timestamp": utc(epoch), "isSidechain": False,
                       "message": {"id": f"e{epoch}", "stop_reason": "end_turn",
                                   "content": [{"type": "text", "text": "끝"}],
                                   "usage": {"input_tokens": 1, "output_tokens": 1}}})


class Given_칸_메타데이터(QuestionBoardTest):
    def tokens(self, pane):
        return self.s.herdr("pane", "get", pane)["result"]["pane"].get("tokens") or {}

    def revision(self, pane):
        return self.s.herdr("pane", "get", pane)["result"]["pane"]["revision"]

    def test_칸마다_step과_waiting_토큰을_보고하고_blocked면_승인_창이다(self):
        if GIT is None:
            self.skipTest("git이 없다")
        # seat-panel step 3: 트랙 줄 단계는 그 브랜치가 바꾼 phase만 본다 → 일하는 폴더를 origin 있는 레포로
        upstream = make_repo(self.s.tmp, "upstream")
        git(self.s.tmp, "clone", "-q", str(upstream), str(self.s.work))
        git(self.s.work, "checkout", "-q", "-b", "f/demo")
        phase = self.s.work / "phases" / "demo"
        phase.mkdir(parents=True)
        (phase / "index.json").write_text(json.dumps({"steps": [
            {"step": 1, "name": "step-a", "status": "completed"}, {"step": 2, "name": "step-b", "status": "pending"}]}))
        self.up(*LONG, *FAST)
        alpha = self.track("alpha")
        self.s.report(alpha, "blocked")
        a = self.s.wait_for(lambda: (lambda t: t if t.get("waiting") == "승인 창" else None)(self.tokens(alpha)),
                            timeout=10)
        self.assertIsNotNone(a, self.tokens(alpha))
        # 사이드바 단계는 step 이름 대신 몇 분째(step 16). 몇 분째는 상태판 트랙 줄의 「n분」과 같다
        step = a.get("step", "")
        self.assertRegex(step, r"^▓▓░░░ 1/2 \d+분$")
        self.assertNotIn("step-b", step)
        line = self.s.wait_for(lambda: self.board_line("step-b"), timeout=10)
        self.assertIsNotNone(line, self.board_text())
        self.assertTrue(line.rstrip().endswith(" " + step.split(" ")[-1]), (line, step))

    def test_칸_메타데이터는_값이_같으면_다시_보고하지_않는다(self):
        self.up(*LONG, *FAST)
        alpha = self.track("alpha")
        self.assertTrue(self.s.wait_for(lambda: self.tokens(alpha).get("step"), timeout=10), self.tokens(alpha))
        self.assertNotIn("waiting", self.tokens(alpha), "기다리는 것이 없으면 waiting은 빈 값(tokens에서 빠짐)")
        time.sleep(1)
        r1 = self.revision(alpha)
        time.sleep(3)  # 0.5초 바퀴 여섯 번 — 값이 같고 30초가 안 지났다
        self.assertEqual(self.revision(alpha), r1)
        # 「답 대기」 waiting 토큰은 seat-panel step 7 test_board_inbox_herdr가 Inbox 질문으로 본다


class Given_오늘_깨움(QuestionBoardTest):
    def write_wakes(self, *records) -> None:
        self.s.state.mkdir(parents=True, exist_ok=True)
        with open(self.s.state / "wake.jsonl", "a", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def conductor_transcript(self) -> Path:
        sid = self.sid_of("conductor-seat")
        return self.transcript(sid)

    def head(self) -> str:
        lines = self.board_text().splitlines()
        return " ".join(lines[:2]) if lines else ""

    def test_오늘_깨움이_없으면_머리_줄이_깨움_0이다(self):
        """어제 깨움과 오늘 cleanup 깨움(wake 키 있음)은 세지 않는다. 지휘 대화 기록이 없어도 판정 못 함이 붙지 않는다.
        구현 전에도 통과하는 경계 지킴이다: cleanup 깨움까지 판정에 넣는 구현을 잡는다."""
        now = time.time()
        self.write_wakes(delivered(local_midnight(now) - 3600),
                         {"at": local_iso(now - 10), "kind": "delivered", "wake": "cleanup", "repo": "demo",
                          "path": "/tmp/x", "reason": ""})
        self.up(*LONG, *FAST)
        self.assertTrue(self.s.wait_for(lambda: "깨움 0 · 헛깨움 0" in self.head(), timeout=10), self.board_text())
        time.sleep(1.5)  # 바퀴 세 번
        self.assertIn("깨움 0 · 헛깨움 0", self.head(), self.board_text())
        self.assertNotIn("판정 못 함", self.head(), self.board_text())

    def test_머리_줄에_깨움_3_헛_1과_판정_못_함_1이_있다(self):
        self.up(*LONG, *FAST)
        self.assertTrue(self.s.wait_for(lambda: "깨움 0 · 헛깨움 0" in self.head(), timeout=10), self.board_text())
        now = time.time()
        w1, w2, w3 = now - 30, now - 20, now - 10
        self.conductor_transcript().write_text("\n".join([
            tool_line(w1 + 1, "SendMessage"), end_line(w1 + 2),  # 할 일 있음
            end_line(w2 + 1),  # 글로만 답함 → 헛깨움
            tool_line(w3 + 1, "Bash", "git status"),  # 응답 끝이 아직 없음 → 판정 못 함
        ]) + "\n", encoding="utf-8")
        self.write_wakes(delivered(w1), delivered(w2), delivered(w3))
        got = self.s.wait_for(lambda: (lambda h: h if "깨움 3 · 헛깨움 1" in h and "판정 못 함 1" in h else "")(self.head()),
                              timeout=10)
        self.assertTrue(got, self.board_text())

    def test_지휘_대화_기록이_없으면_판정_못_함으로_센다(self):
        now = time.time()
        self.write_wakes(delivered(now - 20), delivered(now - 10),
                         {"at": local_iso(now - 15), "kind": "delivered", "wake": "cleanup", "repo": "demo",
                          "path": "/tmp/x", "reason": ""})
        self.up(*LONG, *FAST)
        got = self.s.wait_for(lambda: (lambda h: h if "깨움 2 · 헛깨움 0" in h and "판정 못 함 2" in h else "")(self.head()),
                              timeout=10)
        self.assertTrue(got, self.board_text())


class CleanupBoardTest(QuestionBoardTest):
    """지울 후보 하나(demo-ok: 머지됨 · 깨끗함 · HEAD 같음 · 잠금 없음)가 있는 지휘 설정."""

    def setUp(self):
        if GIT is None:
            self.skipTest("git이 없다")
        self.base = Path(tempfile.mkdtemp(prefix="seat-q7-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.base), True)
        self.gh = FakeGh(self.base)
        self.repo = make_repo(self.base, "demo")
        self.wt = self.base / "demo-ok"
        self.head_sha = add_worktree(self.repo, self.wt, "f/ok")
        self.s = HerdrSession(self, extra_env=self.gh.env())
        self.s.claude_json.write_text(json.dumps({"projects": {}}, indent=2), encoding="utf-8")
        self.s.conductor_conf.write_text(json.dumps({"seat": str(self.s.work), "repos": [str(self.repo)]}),
                                         encoding="utf-8")

    def merge(self) -> None:
        self.gh.answer_merged("demo", "f/ok", [{"number": 7, "headRefOid": self.head_sha,
                                                "mergedAt": "2026-12-05T01:00:00Z"}])

    def cleanup_lines(self) -> list:
        return [l for l in self.s.fake_lines() if l.startswith("IN: [seat] cleanup")]

    def expected_line(self) -> str:
        return f"IN: [seat] cleanup demo={os.path.realpath(str(self.wt))}"

    def cleanup_records(self, kind) -> list:
        return [w for w in self.wake() if w.get("wake") == "cleanup" and w.get("kind") == kind]


class Given_지울_worktree(CleanupBoardTest):
    def test_새_지울_후보는_한_번만_깨운다_상태판을_다시_켜도(self):
        self.merge()
        self.up(*LONG, *FAST, *GH_FAST)
        lines = self.s.wait_for(self.cleanup_lines, timeout=15)
        self.assertEqual(lines, [self.expected_line()], self.s.fake_lines())
        rec = self.cleanup_records("delivered")
        self.assertEqual([(r["repo"], os.path.realpath(r["path"])) for r in rec],
                         [("demo", os.path.realpath(str(self.wt)))], self.wake())
        time.sleep(3)  # gh를 1초마다 다시 물어도 같은 후보로는 다시 깨우지 않는다
        self.assertEqual(len(self.cleanup_lines()), 1, self.s.fake_lines())
        env = clean_env(self.s.seat_env)
        second = subprocess.Popen([sys.executable, str(SEAT_PY), "board", "--session", self.s.name, *FAST, *GH_FAST],
                                  env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: second.poll() is None and second.kill())
        time.sleep(4)
        self.assertIsNone(second.poll(), "두 번째 상태판이 돌고 있어야 한다")
        second.terminate()
        second.wait(timeout=5)
        self.assertEqual(len(self.cleanup_lines()), 1, self.s.fake_lines())
        self.assertTrue(self.wt.is_dir(), "상태판은 worktree를 지우지 않는다")

    def test_지휘가_working이면_cleanup을_넣지_않고_미룸을_남긴다(self):
        self.up(*LONG, *FAST, *GH_FAST)
        self.s.report(self.conductor_pane(), "working")
        time.sleep(1)
        self.merge()  # 지휘가 일하는 중에 후보가 생긴다
        deferred = self.s.wait_for(lambda: self.cleanup_records("deferred"), timeout=15)
        self.assertTrue(deferred, self.wake())
        self.assertEqual(deferred[0]["reason"], "conductor working")
        self.assertEqual(self.cleanup_lines(), [])
        time.sleep(2)
        self.assertEqual(len(self.cleanup_records("deferred")), 1, "같은 이유가 이어지면 한 번만 쓴다")
        self.s.report(self.conductor_pane(), "idle")
        lines = self.s.wait_for(self.cleanup_lines, timeout=10)
        self.assertEqual(lines, [self.expected_line()], self.s.fake_lines())

    def test_스캔_뒤_바뀐_worktree면_cleanup을_넣지_않고_미룸을_남긴다(self):
        """후보를 찾은 뒤 넣기 전에 worktree에 파일이 생기면 넣지 않는다(step 15, 리뷰 지적).
        gh가 실패하는 동안은 지난 후보가 그대로 남아, 넣기 직전 다시 보는 것만이 막는다."""
        self.up(*LONG, *FAST, *GH_FAST)
        self.s.report(self.conductor_pane(), "working")
        self.merge()
        self.assertTrue(self.s.wait_for(lambda: self.cleanup_records("deferred"), timeout=15), self.wake())
        self.gh.set_mode("fail")  # 지난 후보가 남는다
        time.sleep(2)
        note = self.wt / "notes.md"
        note.write_text("아직 안 올린 글\n", encoding="utf-8")
        self.s.report(self.conductor_pane(), "idle")
        changed = self.s.wait_for(
            lambda: [w for w in self.cleanup_records("deferred") if w["reason"] == "worktree changed"], timeout=10)
        self.assertTrue(changed, self.wake())
        time.sleep(2)
        self.assertEqual(self.cleanup_lines(), [], self.s.fake_lines())
        self.assertEqual(len([w for w in self.cleanup_records("deferred") if w["reason"] == "worktree changed"]), 1)
        note.unlink()  # 다시 깨끗해지면 깨운다(깨운 집합에 넣지 않았다)
        lines = self.s.wait_for(self.cleanup_lines, timeout=10)
        self.assertEqual(lines, [self.expected_line()], self.s.fake_lines())

    def test_timeout과_cleanup이_겹치면_timeout을_먼저_넣는다(self):
        self.merge()
        self.up(*QUICK, *FAST, *GH_FAST)
        self.s.report(self.conductor_pane(), "working")
        # cleanup이 먼저 미뤄진 뒤 트랙을 띄운다(gh 응답 속도와 무관하게 둘이 함께 기다리게)
        self.assertTrue(self.s.wait_for(lambda: self.cleanup_records("deferred"), timeout=15), self.wake())
        self.track()
        timeout_deferred = self.s.wait_for(
            lambda: [w for w in self.wake() if w["kind"] == "deferred" and "wake" not in w], timeout=15)
        self.assertTrue(timeout_deferred, self.wake())
        self.s.report(self.conductor_pane(), "idle")
        got = self.s.wait_for(lambda: len([l for l in self.s.fake_lines() if l.startswith("IN: [seat]")]) >= 2,
                              timeout=15)
        ins = [l for l in self.s.fake_lines() if l.startswith("IN: [seat]")]
        self.assertTrue(got, ins)
        self.assertTrue(ins[0].startswith("IN: [seat] timeout alpha-verify=idle/"), ins)
        self.assertEqual(ins[1], self.expected_line(), ins)

    def test_gh가_실패하면_확인_실패와_마지막_성공_시각이_보이고_상태판이_돈다(self):
        # seat-panel: gh 실패 표시는 오른쪽 칸 몫이라 왼쪽 상태판 글 대신 board.json gh 칸으로 본다
        path = self.s.state / "board.json"

        def gh_state():
            try:
                return json.loads(path.read_text(encoding="utf-8")).get("gh") or {}
            except (OSError, ValueError):
                return {}
        self.up(*LONG, *FAST, *GH_FAST)
        ok = self.s.wait_for(lambda: (lambda g: g if g.get("ok") and g.get("last_ok") else None)(gh_state()),
                             timeout=15)
        self.assertTrue(ok, gh_state())
        self.gh.set_mode("fail")
        failed = self.s.wait_for(lambda: (lambda g: g if g.get("ok") is False else None)(gh_state()), timeout=10)
        self.assertTrue(failed, gh_state())
        self.assertIsNotNone(failed["last_ok"], "마지막 성공 시각은 남는다")
        self.assertLessEqual(failed["last_ok"], time.time())
        at1 = json.loads((self.s.state / "board.json").read_text(encoding="utf-8"))["at"]
        time.sleep(2)
        at2 = json.loads((self.s.state / "board.json").read_text(encoding="utf-8"))["at"]
        self.assertGreater(at2, at1, "gh가 실패해도 상태판은 계속 돈다")
