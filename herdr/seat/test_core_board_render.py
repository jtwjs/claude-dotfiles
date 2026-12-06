"""Step 2 — 새 상태판 그리기와 단계 읽기(입출력 없음). seat-read step 1: 상태판 그리기를 열 맞춘 표로 다시 쓴다.

AC-3 · AC-4 · AC-5 · AC-6의 그리기 부분. 모형은 설계서 「10. 상세 설계」 `board.json` 꼴. 값은 모두 가짜.
파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import copy
import json
import re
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
    """색 신호를 지운 맨글 줄(seat-read: 상태판에 굵게 · 흐리게 · 빨강이 들어간다)."""
    return [re.sub(r"\x1b\[[0-9;]*m", "", l) for l in seat.render_board(m, width).rstrip("\n").split("\n")]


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


SGR = re.compile(r"\x1b\[[0-9;]*m")


def raw_lines_of(m, width=80):
    """색 신호가 든 그대로의 줄."""
    return seat.render_board(m, width).rstrip("\n").split("\n")


def cols(line: str, *words) -> list:
    """맨글 줄에서 각 낱말이 시작하는 칸 위치(한글 2칸)."""
    out = []
    for w in words:
        i = line.index(w)
        out.append(width_of(line[:i]))
    return out


def track_row(lines, name, role="검증"):
    """트랙 표에서 이름 · 칸이 맞는 줄."""
    return next(l for l in lines if l.split()[:2] == [name, role])


class 상태판_그리기(unittest.TestCase):
    """render_board — seat-read AC-1 ~ AC-8."""

    def test_머리_줄_왼쪽에_지휘_깨움_헛깨움_출력_오른쪽_끝에_기준_시각(self):
        head = lines_of(model())[0]
        self.assertTrue(head.startswith("지휘 쉼 · 깨움 6 · 헛깨움 2 · 출력 " + seat.fmt_tokens(182000)), head)
        self.assertTrue(head.endswith(hhmm(AT) + " 기준"), head)
        self.assertEqual(width_of(head), 80, "기준 시각은 칸 오른쪽 끝에 붙는다")
        self.assertNotIn("판정 못 함", head)
        self.assertNotIn("(헛", head)
        head2 = " ".join(lines_of(model(wakes={"today": 3, "idle": 1, "unknown": 1}), 120)[:2])
        self.assertIn("판정 못 함 1", head2)
        self.assertEqual(lines_of(model())[1], "", "머리 다음은 빈 줄")

    def test_지휘_상태말을_바꿔_보인다(self):
        for state, word in (("working", "지휘 일함"), ("blocked", "지휘 승인 창"), ("unknown", "지휘 ?"), ("done", "지휘 쉼")):
            self.assertIn(word, lines_of(model(conductor={"name": "c", "state": state}), 120)[0], state)
        self.assertIn("지휘 없음", lines_of(model(conductor=None), 120)[0])

    def test_기준_시각이_없으면_머리_오른쪽을_뺀다(self):
        head = lines_of(model(at=None))[0]
        self.assertNotIn("기준", head)
        self.assertTrue(head.startswith("지휘 쉼 · 깨움 6"), head)

    def test_트랙_표_열이_이름_길이와_상관없이_맞는다(self):
        tracks = [dict(MODEL["tracks"][0]),
                  {"track": "claude-dotfiles-longername", "role": "impl", "state": "idle", "phase": "설계 중",
                   "waiting": False, "minutes": 12},
                  {"track": "claude-harness-r", "role": "verify", "state": "working", "phase": "░░░░░ 0/4 x",
                   "waiting": False, "minutes": 0}]
        lines = lines_of(model(tracks=tracks))
        header = next(l for l in lines if l.startswith("트랙"))
        self.assertEqual(header.split(), ["트랙", "칸", "상태", "단계", "머문", "시간"])
        rows = [track_row(lines, "demo"), track_row(lines, "longername", "구현"), track_row(lines, "r")]
        want = cols(header, "칸", "상태", "단계", "머문")
        self.assertEqual(cols(rows[0], "검증", "쓰는 중", "▓▓▓░░", "3분"), want, rows[0])
        self.assertEqual(cols(rows[1], "구현", "쉼", "설계 중", "12분"), want, rows[1])
        self.assertEqual(cols(rows[2], "검증", "쓰는 중", "░░░░░", "0분"), want, rows[2])
        self.assertIn("3/5 step-c", rows[0])
        self.assertNotIn("claude-dotfiles-demo", rows[0])

    def test_상태마다_상태말이_다르고_기호가_없다(self):
        for state, word in (("working", "쓰는 중"), ("idle", "쉼"), ("done", "쉼"), ("blocked", "🔴 승인 창"),
                            ("unknown", "?")):
            with self.subTest(state=state):
                tracks = [dict(MODEL["tracks"][0], state=state)]
                lines = lines_of(model(tracks=tracks))
                row = track_row(lines, "demo")
                self.assertIn(" " + word + " ", row + " ", row)
                for mark in ("▶", "✓", "!", "·"):
                    self.assertNotIn(mark, row, row)

    def test_답_대기는_상태_열에_쓰고_단계는_그대로다(self):
        tracks = [dict(MODEL["tracks"][0], state="idle", waiting=True, minutes=12)]
        row = track_row(lines_of(model(tracks=tracks)), "demo")
        self.assertIn("답 대기", row)
        self.assertIn("3/5 step-c", row)
        self.assertNotIn("쉼", row)
        self.assertTrue(row.rstrip().endswith(" 12분"), row)
        blocked = [dict(MODEL["tracks"][0], state="blocked", waiting=True)]
        row = track_row(lines_of(model(tracks=blocked)), "demo")
        self.assertIn("🔴 승인 창", row, "승인 창이 답 대기보다 먼저다")
        self.assertNotIn("답 대기", row)

    def test_모르는_상태와_칸은_물음표와_대시다(self):
        tracks = [{"track": "claude-dotfiles-demo", "role": None, "state": "weird", "waiting": False, "minutes": 1}]
        lines = lines_of(model(tracks=tracks))
        row = next(l for l in lines if l.startswith("demo"))
        self.assertEqual(row.split()[:4], ["demo", "-", "?", "-"], row)

    def test_열린_트랙이_없으면_열린_트랙_없음_한_줄이다(self):
        lines = lines_of(model(tracks=[]))
        self.assertIn("열린 트랙 없음", lines)
        self.assertFalse(any(l.startswith("트랙") for l in lines), "트랙이 없으면 열 머리도 없다")
        self.assertTrue(lines[-1].startswith("정리"), lines)

    def test_정리_줄에_지울_worktree와_검사_도는_중_상한이_있다(self):
        line = next(l for l in lines_of(model()) if l.startswith("정리"))
        self.assertEqual(line, "정리 지울 worktree 1 · 검사 도는 중 1 (상한 2)")
        none = next(l for l in lines_of(model(cleanup={"worktrees": [], "verify": [0, 2]})) if l.startswith("정리"))
        self.assertEqual(none, "정리 지울 worktree 없음 · 검사 도는 중 0 (상한 2)")

    def test_지휘_설정이_없으면_정리_줄이_설정_없음이다(self):
        line = next(l for l in lines_of(model(cleanup=None)) if l.startswith("정리"))
        self.assertEqual(line, "정리 지휘 설정 없음")

    def test_너비_40칸과_80칸에서_어느_줄도_넘지_않는다(self):
        tracks = [dict(MODEL["tracks"][0], phase="▓▓▓░░ 3/5 아주-긴-step-이름-이어짐-더-이어짐-그리고-또-이어짐"),
                  dict(MODEL["tracks"][0], role="impl", state="blocked", blocked=["아주 긴 기다림 사유 " * 6])]
        m = model(tracks=tracks, warnings=["Inbox 2줄 못 읽음", "사이드바 보고 실패"])
        for width in (40, 80):
            with self.subTest(width=width):
                lines = lines_of(m, width)
                for l in lines:
                    self.assertLessEqual(width_of(l), width, l)
                self.assertTrue(any(l.endswith("…") for l in lines))
                row = track_row(lines, "demo", "구현")
                self.assertTrue(row.rstrip().endswith(" 3분"), "단계를 줄여도 머문 시간은 남는다: " + row)

    def test_머리는_굵게_열_머리와_시각은_흐리게_승인_창은_빨강이다(self):
        tracks = [dict(MODEL["tracks"][0], state="blocked")]
        raw = raw_lines_of(model(tracks=tracks))
        self.assertIn("\x1b[1m지휘", raw[0])
        self.assertIn("\x1b[2m" + hhmm(AT) + " 기준", raw[0])
        header = next(l for l in raw if SGR.sub("", l).startswith("트랙"))
        self.assertTrue(header.startswith("\x1b[2m"), repr(header))
        row = next(l for l in raw if "승인 창" in l and "demo" in l)
        self.assertIn("\x1b[31m🔴 승인 창", row)
        for l in raw:
            for seq in re.findall(r"\x1b\[[0-9;]*m", l):
                self.assertIn(seq, ("\x1b[0m", "\x1b[1m", "\x1b[2m", "\x1b[31m"), "색 신호는 넷만")


class 상태판_화면_글(unittest.TestCase):
    """board_frame — seat-read AC-9의 코어 부분."""

    def test_상태판_화면_글은_화면_지우기_없이_줄마다_쓰고_칸_높이에서_자른다(self):
        text = "가\n나\n다\n라\n"
        out = seat.board_frame(text, 3)
        self.assertNotIn("\x1b[2J", out)
        self.assertNotIn("\x1b[3J", out)
        for i, word in enumerate(("가", "나", "다"), 1):
            self.assertIn(f"\x1b[{i};1H\x1b[2K{word}", out)
        self.assertNotIn("라", out, "칸 높이를 넘는 줄은 쓰지 않는다")
        self.assertNotIn("\x1b[J", out, "seat-read 리뷰: 칸을 다 채우면 아래 지우기를 붙이지 않는다(마지막 줄이 지워진다)")
        self.assertTrue(out.endswith("다\x1b[0m"), repr(out[-20:]))
        full = seat.board_frame("가\n나\n다\n", 3)
        self.assertNotIn("\x1b[J", full, "줄 수 = 칸 높이여도 마지막 줄을 지우지 않는다")
        short = seat.board_frame("가\n", 5)
        self.assertTrue(short.endswith("\x1b[2;1H\x1b[J"), "남은 아래를 지운다: " + repr(short))
        self.assertEqual(seat.board_frame("", 5), "\x1b[1;1H\x1b[J")


class 좁은_칸(unittest.TestCase):
    """seat-read 리뷰 1회차 W2: 긴 트랙 이름 하나가 상태 · 머문 시간 열을 밀어내지 않는다."""

    def test_긴_트랙_이름이_있어도_너비_40에서_상태와_머문_시간이_보인다(self):
        m = model(tracks=[
            {"name": "seat-read-impl", "track": "seat-read", "role": "impl", "state": "blocked", "phase": "설계 중", "minutes": 3},
            {"name": "x-verify", "track": "claude-dotfiles-harness-doctor", "role": "verify", "state": "working",
             "phase": "설계 중", "minutes": 12},
        ], repo_prefixes=[])
        lines = [re.sub(r"\x1b\[[0-9;]*m", "", l) for l in seat.render_board(m, 40).split("\n")]
        rows = [l for l in lines if l.startswith(("seat-read", "claude-do"))]
        self.assertEqual(len(rows), 2, lines)
        for l in rows:
            self.assertLessEqual(width_of(l), 40, l)
        self.assertIn("🔴 승인 창", rows[0])
        self.assertTrue(rows[0].rstrip().endswith("3분"), rows[0])
        self.assertIn("쓰는 중", rows[1])
        self.assertTrue(rows[1].rstrip().endswith("12분"), rows[1])


if __name__ == "__main__":
    unittest.main()
