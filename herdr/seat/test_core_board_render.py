"""Step 2 — 새 상태판 그리기와 단계 읽기(입출력 없음).

AC-3 · AC-4 · AC-5 · AC-6의 그리기 부분. 모형은 설계서 「10. 상세 설계」 `board.json` 꼴. 값은 모두 가짜.
파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import copy
import json
import unicodedata
import unittest
from datetime import datetime

try:
    import seat
except ImportError:  # 구현 전(RED)에는 테스트마다 실패로 보이게 한다
    seat = None

AT = 1_764_918_720.0
LAST_OK = 1_764_918_000.0

MODEL = {
    "at": AT,
    "conductor": {"name": "conductor-seat", "state": "idle"},
    "wakes": {"today": 6, "idle": 2, "unknown": 0},
    "output_today": 182000,
    "warnings": [],
    "repo_prefixes": ["claude-dotfiles", "claude-harness"],
    "finn": [
        {"kind": "pr", "repo": "claude-harness", "number": 186, "title": "정리 줄"},
        {"kind": "blocked", "name": "claude-dotfiles-demo-impl", "minutes": 4},
        {"kind": "question", "label": "F2", "track": "claude-dotfiles-demo", "title": "설계서 그리기", "blocks": True},
    ],
    "tracks": [
        {"track": "claude-dotfiles-demo", "role": "verify", "state": "working", "phase": "▓▓▓░░ 3/5 step-c",
         "waiting": False, "minutes": 3},
    ],
    "cleanup": {"worktrees": [{"repo": "claude-harness", "path": "~/x/claude-harness-old"}], "verify": [1, 2]},
    "gh": {"ok": True, "last_ok": LAST_OK},
}


def model(**changes):
    m = copy.deepcopy(MODEL)
    m.update(changes)
    return m


def width_of(s: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in s)


def hhmm(epoch: float) -> str:
    return datetime.fromtimestamp(epoch).strftime("%H:%M")


def lines_of(m, width=80):
    return seat.render_board(m, width).rstrip("\n").split("\n")


def index_json(statuses, names=None):
    names = names or [f"step-{chr(ord('a') + i)}" for i in range(len(statuses))]
    return json.dumps({"steps": [{"step": i + 1, "name": n, "status": s}
                                 for i, (n, s) in enumerate(zip(names, statuses))]})


class 단계_읽기(unittest.TestCase):
    """parse_phase · phase_text · progress_bar."""

    def test_index_json이_없으면_단계가_대시다(self):
        self.assertEqual(seat.phase_text([]), "-")

    def test_step이_0개면_막대가_모두_빈칸이다(self):
        self.assertEqual(seat.progress_bar(0, 0), "░░░░░")
        got = seat.parse_phase(json.dumps({"steps": []}))
        self.assertEqual((got["done"], got["total"]), (0, 0))

    def test_깨진_index_json만_있으면_단계_물음표다(self):
        self.assertIsNone(seat.parse_phase("{반쯤"))
        self.assertIsNone(seat.parse_phase(json.dumps({"steps": "x"})))
        self.assertEqual(seat.phase_text([(10.0, "{반쯤")]), "단계 ?")

    def test_5개_중_3개_완료면_첫_미완료_step이_지금_step이다(self):
        got = seat.parse_phase(index_json(["completed", "completed", "completed", "pending", "pending"]))
        self.assertEqual((got["done"], got["total"], got["current"], got["complete"]), (3, 5, "step-d", False))
        self.assertEqual(seat.progress_bar(3, 5), "▓▓▓░░")
        self.assertEqual(seat.phase_text([(1.0, index_json(["completed"] * 3 + ["pending"] * 2))]),
                         "▓▓▓░░ 3/5 step-d")

    def test_phase가_여럿이면_미완료_중_가장_늦게_고친_것을_고른다(self):
        done_newest = index_json(["completed", "completed"], ["old-a", "old-b"])
        open_mid = index_json(["completed", "pending"], ["mid-a", "mid-b"])
        open_old = index_json(["pending"], ["older-a"])
        self.assertIn("mid-b", seat.phase_text([(30.0, done_newest), (20.0, open_mid), (10.0, open_old)]))
        all_done = [(30.0, done_newest), (40.0, index_json(["completed"], ["last-a"]))]
        self.assertIn("last-a", seat.phase_text(all_done))
        self.assertIn("mid-b", seat.phase_text([(50.0, "{깨짐"), (20.0, open_mid)]))


class 사이드바_단계(unittest.TestCase):
    """sidebar_step(단계 글, 몇 분째) — 사이드바 $step 토큰. step 이름 대신 몇 분째(사용자 결정 2026-12-05, step 16).
    몇 분째는 상태판 트랙 줄의 「n분」과 같은 값을 받는다(두 화면이 다른 숫자를 보이지 않게)."""

    def test_사이드바_단계는_이름_대신_몇_분째다(self):
        self.assertEqual(seat.sidebar_step("▓▓▓▓░ 11/15 measure-viewer-tools", 3), "▓▓▓▓░ 11/15 3분")

    def test_이름이_빈_단계도_막대_숫자_뒤에_몇_분째다(self):
        self.assertEqual(seat.sidebar_step("▓▓▓▓▓ 15/15", 0), "▓▓▓▓▓ 15/15 0분")

    def test_단계가_없거나_못_읽으면_몇_분째만이다(self):
        self.assertEqual(seat.sidebar_step("-", 5), "5분")
        self.assertEqual(seat.sidebar_step("단계 ?", 5), "5분")

    def test_한_시간이_넘어도_상태판과_같은_분_수다(self):
        self.assertEqual(seat.sidebar_step("▓▓▓░░ 3/5 step-d", 75), "▓▓▓░░ 3/5 75분")
        board = copy.deepcopy(MODEL)
        board["tracks"] = [dict(board["tracks"][0], minutes=75)]
        self.assertIn("75분", seat.render_board(board, 60))

    def test_사이드바_단계는_기본_폭_26칸_안이다(self):
        got = seat.sidebar_step("▓▓▓▓▓ 120/120 " + "very-long-step-name-" * 3, 99999)
        self.assertLessEqual(seat.display_width(got), 26, got)


class 상태판_그리기(unittest.TestCase):
    """render_board."""

    def test_머리_줄에_시각_지휘_상태_깨움_헛_출력이_있다(self):
        head = lines_of(model())[0]
        self.assertIn(hhmm(AT), head)
        self.assertIn("지휘 쉼", head)
        self.assertIn("깨움 6(헛 2)", head)
        self.assertIn("출력 " + seat.fmt_tokens(182000), head)
        self.assertNotIn("판정 못 함", head)
        head2 = " ".join(lines_of(model(wakes={"today": 3, "idle": 1, "unknown": 1}), 120)[:2])
        self.assertIn("판정 못 함 1", head2)

    def test_지휘_상태말을_바꿔_보인다(self):
        for state, word in (("working", "지휘 일함"), ("blocked", "지휘 승인 창"), ("unknown", "지휘 ?"), ("done", "지휘 쉼")):
            self.assertIn(word, lines_of(model(conductor={"name": "c", "state": state}), 120)[0], state)
        self.assertIn("지휘 없음", lines_of(model(conductor=None), 120)[0])

    def test_Finn_차례에_승인_질문_PR이_한_줄씩_있고_질문_줄에_이름표가_있다(self):
        lines = lines_of(model())
        self.assertIn("Finn 차례 3", lines)
        q = next(i for i, l in enumerate(lines) if "F2" in l)
        b = next(i for i, l in enumerate(lines) if "승인" in l and "claude-dotfiles-demo-impl" in l)
        p = next(i for i, l in enumerate(lines) if "PR" in l and "claude-harness#186" in l)
        self.assertIn("⛔", lines[q])
        self.assertIn("demo", lines[q])
        self.assertIn("설계서 그리기", lines[q])
        self.assertIn("4분", lines[b])
        self.assertIn("정리 줄", lines[p])
        self.assertLess(q, b)
        self.assertLess(b, p)

    def test_멈추지_않는_질문은_승인_뒤에_온다(self):
        finn = MODEL["finn"] + [{"kind": "question", "label": "F3", "track": "claude-dotfiles-demo",
                                 "title": "보통 질문", "blocks": False}]
        lines = lines_of(model(finn=finn))
        b = next(i for i, l in enumerate(lines) if "승인" in l)
        f3 = next(i for i, l in enumerate(lines) if "F3" in l)
        p = next(i for i, l in enumerate(lines) if "claude-harness#186" in l)
        self.assertLess(b, f3)
        self.assertLess(f3, p)
        self.assertNotIn("⛔", lines[f3])

    def test_Finn_차례가_없으면_한_줄로_없음을_보인다(self):
        lines = lines_of(model(finn=[]))
        self.assertIn("Finn 차례 없음", lines)
        self.assertFalse(any(l.startswith("Finn 차례 0") for l in lines))

    def test_gh가_실패하면_PR_자리에_확인_실패와_마지막_성공_시각이_있다(self):
        lines = lines_of(model(gh={"ok": False, "last_ok": LAST_OK}))
        fail = [l for l in lines if "gh 확인 실패" in l]
        self.assertEqual(len(fail), 1)
        self.assertIn(hhmm(LAST_OK), fail[0])
        never = [l for l in lines_of(model(gh={"ok": False, "last_ok": None})) if "gh 확인 실패" in l]
        self.assertIn("-", never[0])

    def test_트랙_줄에_기호_이름_막대_3_5_step_분이_있다(self):
        line = next(l for l in lines_of(model()) if "▓▓▓░░" in l)
        for part in ("▶", "demo 검증", "3/5", "step-c", "3분"):
            self.assertIn(part, line)
        self.assertNotIn("claude-dotfiles-demo", line)

    def test_상태마다_기호가_다르다(self):
        for state, mark in (("idle", "·"), ("done", "✓"), ("blocked", "!"), ("unknown", "?")):
            tracks = [dict(MODEL["tracks"][0], state=state)]
            line = next(l for l in lines_of(model(tracks=tracks)) if "demo 검증" in l)
            self.assertTrue(line.lstrip().startswith(mark), (state, line))

    def test_답_대기_트랙은_단계_자리에_답_대기가_있다(self):
        tracks = [dict(MODEL["tracks"][0], state="idle", waiting=True, minutes=12)]
        line = next(l for l in lines_of(model(tracks=tracks)) if "demo 검증" in l)
        self.assertIn("3/5", line)
        self.assertIn("답 대기", line)
        self.assertNotIn("step-c", line)
        self.assertIn("12분", line)

    def test_정리_줄에_지울_worktree와_검사_수만_있다(self):
        line = next(l for l in lines_of(model()) if l.startswith("정리"))
        self.assertIn("지울 worktree 1", line)
        self.assertIn("검사 1/2", line)
        self.assertNotIn("릴리스", line)

    def test_지휘_설정이_없으면_정리_줄이_설정_없음이다(self):
        line = next(l for l in lines_of(model(cleanup=None)) if l.startswith("정리"))
        self.assertIn("지휘 설정 없음", line)

    def test_너비_40칸이면_어느_줄도_40칸을_넘지_않는다(self):
        long_title = "아주 긴 한글 제목이 칸을 넘어가도록 계속 이어진다 " * 3
        finn = [dict(f, title=long_title) if "title" in f else f for f in MODEL["finn"]]
        tracks = [dict(MODEL["tracks"][0], phase="▓▓▓░░ 3/5 아주-긴-step-이름-이어짐-더-이어짐")]
        m = model(finn=finn, tracks=tracks, warnings=["질문 파일 2줄 못 읽음", "사이드바 보고 실패"])
        lines = lines_of(m, 40)
        for l in lines:
            self.assertLessEqual(width_of(l), 40, l)
        self.assertTrue(any(l.endswith("…") for l in lines))


if __name__ == "__main__":
    unittest.main()
