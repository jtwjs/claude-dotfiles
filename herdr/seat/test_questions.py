"""Step 1 — 질문 파일과 지휘가 쓰는 명령(ask · answer · withdraw · label).

AC-13 · AC-14. 상태 폴더는 테스트마다 임시 폴더(`SEAT_STATE_DIR`). herdr를 부르지 않는다.
값 · 경로는 모두 가짜. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from test_support import clean_env, run_seat

try:
    import seat
except ImportError:  # 구현 전(RED)에는 테스트마다 실패로 보이게 한다
    seat = None


def ask_args(title="설계서 그리기", track="claude-dotfiles-demo", doc=None, blocks=False,
             options=(("A", "표준 라이브러리", "설치가 없다"), ("B", "rich")), recommend="A"):
    args = ["ask", "--track", track, "--repo", "claude-dotfiles", "--title", title,
            "--question", "글 서식을 무엇으로 입히나", "--recommend", recommend, "--reason", "설치가 늘지 않는다"]
    for opt in options:
        args += ["--option", *opt]
    if doc:
        args += ["--doc", doc]
    if blocks:
        args.append("--blocks")
    return args


class StateDirCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="seat-q-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.dir), True)
        self.env = clean_env({"SEAT_STATE_DIR": str(self.dir)})
        self.qfile = self.dir / "questions.jsonl"

    def seat(self, *args):
        return run_seat(list(args), self.env, timeout=30)

    def lines(self):
        if not self.qfile.exists():
            return []
        return [json.loads(x) for x in self.qfile.read_text(encoding="utf-8").splitlines() if x.strip()]

    def snapshot(self):
        return self.qfile.read_bytes() if self.qfile.exists() else None


class 질문_파일_코어(unittest.TestCase):
    """입출력 없는 함수: questions_state · open_questions · next_label · validate_ask."""

    def test_질문_파일이_없으면_열린_질문이_0이고_첫_이름표는_F1이다(self):
        state = seat.questions_state([])
        self.assertEqual(seat.open_questions(state), [])
        self.assertEqual(seat.next_label(state), "F1")
        self.assertEqual(state["bad"], 0)

    def test_닫힌_질문_번호도_다시_쓰지_않는다(self):
        lines = [
            json.dumps({"type": "ask", "label": "F1", "track": "t", "title": "a"}),
            json.dumps({"type": "ask", "label": "F2", "track": "t", "title": "b"}),
            json.dumps({"type": "answer", "label": "F2", "choice": "A"}),
        ]
        state = seat.questions_state(lines)
        self.assertEqual(seat.next_label(state), "F3")
        self.assertEqual([q["label"] for q in seat.open_questions(state)], ["F1"])

    def test_못_읽는_줄은_건너뛰고_개수를_센다(self):
        lines = [
            json.dumps({"type": "ask", "label": "F1", "track": "t", "title": "a"}),
            "{반쯤 쓴 줄",
            json.dumps({"label": "F9"}),  # type 없음
            json.dumps({"type": "ask", "track": "t"}),  # label 없음
        ]
        state = seat.questions_state(lines)
        self.assertEqual(state["bad"], 3)
        self.assertEqual([q["label"] for q in seat.open_questions(state)], ["F1"])
        self.assertEqual(seat.next_label(state), "F2")

    def test_물린_질문은_닫힌다(self):
        lines = [
            json.dumps({"type": "ask", "label": "F1", "track": "t", "title": "a"}),
            json.dumps({"type": "withdraw", "label": "F1", "reason": "트랙이 정함"}),
        ]
        state = seat.questions_state(lines)
        self.assertEqual(seat.open_questions(state), [])
        self.assertEqual(state["closed"]["F1"]["type"], "withdraw")

    def test_validate_ask는_틀린_입력에_이유를_낸다(self):
        good = {"track": "t", "repo": "r", "title": "제목", "question": "물음",
                "options": [{"key": "A", "text": "가"}, {"key": "B", "text": "나"}], "recommend": "A"}
        self.assertIsNone(seat.validate_ask(good))
        for bad in (
            dict(good, title=""),
            dict(good, options=[{"key": "A", "text": "가"}]),
            dict(good, options=[{"key": "A", "text": "가"}, {"key": "A", "text": "나"}]),
            dict(good, recommend="Z"),
            dict(good, track=""),
        ):
            self.assertIsInstance(seat.validate_ask(bad), str, bad)


class 질문_쓰기와_답_적기(StateDirCase):
    """seat.py ask · answer · withdraw · label 명령."""

    def test_질문_둘을_쓰고_하나에_답하면_열린_질문은_하나다(self):
        r1 = self.seat(*ask_args(title="첫 질문"))
        r2 = self.seat(*ask_args(title="둘째 질문", blocks=True))
        self.assertEqual((r1.returncode, r1.stdout.strip()), (0, "F1"), r1.stderr)
        self.assertEqual((r2.returncode, r2.stdout.strip()), (0, "F2"), r2.stderr)
        r3 = self.seat("answer", "F1", "A", "--reason", "추천대로", "--by", "AI 추천 수용")
        self.assertEqual(r3.returncode, 0, r3.stderr)

        rows = self.lines()
        self.assertEqual([r["type"] for r in rows], ["ask", "ask", "answer"])
        first, second, answer = rows
        self.assertEqual(first["label"], "F1")
        self.assertEqual(first["options"][0], {"key": "A", "text": "표준 라이브러리", "effect": "설치가 없다"})
        self.assertNotIn("effect", first["options"][1])
        self.assertIs(first["blocks"], False)
        self.assertIs(second["blocks"], True)
        self.assertEqual((answer["label"], answer["choice"], answer["by"]), ("F1", "A", "AI 추천 수용"))
        for row in rows:
            self.assertIn("at", row)
        state = seat.questions_state(self.qfile.read_text(encoding="utf-8").splitlines())
        self.assertEqual([q["label"] for q in seat.open_questions(state)], ["F2"])

    def test_형식이_틀린_질문_쓰기는_종료_2이고_파일이_그대로다(self):
        ok = self.seat(*ask_args())
        self.assertEqual((ok.returncode, ok.stdout.strip()), (0, "F1"), ok.stderr)  # 명령이 없어서 나는 종료 2와 가른다
        before = self.snapshot()
        cases = [
            ask_args(title=""),
            ask_args(options=(("A", "하나뿐"),)),
            ask_args(recommend="Z"),
            ask_args(options=(("A", "가"), ("A", "나"))),
        ]
        for args in cases:
            r = self.seat(*args)
            self.assertEqual(r.returncode, 2, args)
            self.assertTrue(r.stderr.strip(), args)
            self.assertEqual(self.snapshot(), before, args)

    def test_닫힌_질문이나_없는_선택지에_답하면_종료_1이고_파일이_그대로다(self):
        self.seat(*ask_args(title="닫힐 질문"))
        self.seat(*ask_args(title="열린 질문"))
        self.assertEqual(self.seat("answer", "F1", "A").returncode, 0)
        before = self.snapshot()
        for args in (("answer", "F1", "A"), ("answer", "F2", "Z"), ("answer", "F7", "A"),
                     ("withdraw", "F1"), ("withdraw", "F7")):
            r = self.seat(*args)
            self.assertEqual(r.returncode, 1, args)
            self.assertTrue(r.stderr.strip(), args)
            self.assertEqual(self.snapshot(), before, args)

    def test_새_질문은_닫힌_번호_뒤를_잇는다(self):
        self.seat(*ask_args(title="하나"))
        self.seat(*ask_args(title="둘"))
        self.seat("answer", "F1", "A")
        r = self.seat(*ask_args(title="셋"))
        self.assertEqual(r.stdout.strip(), "F3")

    def test_이름표_풀기는_트랙_설계서_경로_선택지를_JSON으로_낸다(self):
        doc = os.path.join(os.path.expanduser("~"), "work", "demo", "docs", "x-2026-12-05", "DESIGN-DOC.md")
        self.seat(*ask_args(title="하나"))
        self.seat(*ask_args(title="둘", doc=doc, blocks=True))
        r = self.seat("label", "F2")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        self.assertEqual(got["label"], "F2")
        self.assertEqual(got["track"], "claude-dotfiles-demo")
        self.assertEqual(got["doc"], "~/work/demo/docs/x-2026-12-05/DESIGN-DOC.md")
        self.assertEqual([o["key"] for o in got["options"]], ["A", "B"])
        self.assertIs(got["blocks"], True)
        self.assertIs(got["open"], True)
        self.assertNotIn(os.path.expanduser("~"), self.qfile.read_text(encoding="utf-8"))

    def test_모르는_이름표를_풀면_종료_1이다(self):
        r = self.seat("label", "F1")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stderr.strip())

    def test_herdr_칸_밖에서도_질문_명령은_돈다(self):
        env = dict(self.env)
        env.pop("HERDR_ENV", None)
        r = run_seat(ask_args(), env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "F1")


if __name__ == "__main__":
    unittest.main()
