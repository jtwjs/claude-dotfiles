"""Step 9 — 지휘 칸 입력창 초안(ADR-001 결정 6): 넣기 전에 입력 줄을 읽어 글이 있으면 미룬다.

화면 예시는 검증 세션이 진짜 Claude Code 2.1 칸을 herdr `pane read --format ansi`로 읽은 꼴을 줄여 옮겼다
(경로 · 계정 · 사용량 값은 가짜). herdr 없이 돈다. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import unittest

from test_guards import B, FakeHerdr, GuardTest, ag, cond, seat

RULE = "─" * 60
NBSP = "\xa0"
DIM_HINT = f"❯{NBSP}\x1b[0m\x1b[2mTry \"edit <filepath> to…\"\x1b[0m"  # 빈 입력창(실측 꼴)
STATUS = ["   Model: Haiku 5.5  Thinking: medium", "  ⏵⏵ auto mode on (shift+tab to cycle)"]
HEAD = [" ▐▛███▛█   Claude Code v2.1.0", "▝▜██████▀  Haiku 5.5", ""]


def screen(*box_lines, head=HEAD, tail=STATUS):
    """가로줄 · 입력 칸 · 가로줄 · 상태 줄로 된 Claude 화면."""
    return "\n".join(list(head) + [RULE] + list(box_lines) + [RULE] + list(tail)) + "\n"


EMPTY = screen(DIM_HINT)
DRAFT = screen(f"❯{NBSP}초안 글 abc")
SHELL = "sh-3.2$ claude --model haiku\n^Csh-3.2$ \n"


class ScreenHerdr(FakeHerdr):
    """화면 읽기(`pane read` · `agent read`)에 지금 화면 글을 돌려준다."""

    def __init__(self, agents=None, screen_text=EMPTY):
        super().__init__(agents)
        self.screen = screen_text
        self.read_error = False

    def text(self, *args):
        if "read" in args[:2]:
            if self.read_error:
                raise seat.HerdrError("pane_not_found", "가짜 실패")
            return self.screen
        raise AssertionError(f"모르는 글 명령 {args}")


# ── 입력 줄 판정 (입출력 없음) ─────────────────────────────────

class Given_지휘_화면(GuardTest):
    def test_흐린_안내_문구만_있으면_입력창이_비었다(self):
        self.assertEqual(seat.input_state(EMPTY), "empty")

    def test_안내_문구도_없으면_입력창이_비었다(self):
        self.assertEqual(seat.input_state(screen(f"❯{NBSP}")), "empty")
        self.assertEqual(seat.input_state(screen("❯ ")), "empty")

    def test_입력창에_글이_있으면_초안이다(self):
        self.assertEqual(seat.input_state(DRAFT), "draft")

    def test_여러_줄_초안의_둘째_줄에만_글이_있어도_초안이다(self):
        self.assertEqual(seat.input_state(screen(f"❯{NBSP}", "  둘째 줄에 쓴 지시")), "draft")

    def test_입력_줄을_못_찾으면_모름이다(self):
        self.assertEqual(seat.input_state(SHELL), "unknown")
        self.assertEqual(seat.input_state(""), "unknown")

    def test_가로줄_아래가_아닌_화살표_줄은_입력_줄이_아니다(self):
        menu = "\n".join(HEAD + ["Do you want to proceed?", "❯ 1. Yes", "  2. No", ""])  # 승인 창 메뉴
        self.assertEqual(seat.input_state(menu), "unknown")

    def test_마지막_입력_줄을_본다(self):
        old = "\n".join([RULE, f"❯{NBSP}예전에 보낸 지시", RULE, "● 응답 글", ""])
        self.assertEqual(seat.input_state(old + EMPTY), "empty")
        self.assertEqual(seat.input_state(screen(DIM_HINT) + DRAFT), "draft")


# ── 상태판 루프: 넣기 전에 입력 줄을 본다 ────────────────────────

class Given_시간_초과로_깨울_때(GuardTest):
    def setUp(self):
        super().setUp()
        self.ledger_start()

    def loop_with(self, screen_text):
        h = ScreenHerdr([cond("idle"), ag("a-verify", "idle", "w1:p2")], screen_text)
        loop = seat.BoardLoop(h, "conductor", 15)
        loop.once(B)
        return h, loop

    def wake(self):
        p = self.state / "wake.jsonl"
        return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    def notes(self):
        p = self.root / "notify.jsonl"
        return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    def test_지휘_입력창에_초안이_있으면_넣지_않고_미룬다(self):
        h, loop = self.loop_with(DRAFT)
        loop.once(B + 900)
        self.assertEqual(h.prompts, [])
        self.assertEqual([(w["kind"], w["reason"]) for w in self.wake()], [("deferred", "conductor typing")])
        self.assertTrue([n for n in self.notes() if n["title"] == "시간 초과"], self.notes())
        loop.once(B + 902)  # 초안이 그대로면 기록을 되풀이하지 않는다
        self.assertEqual(len(self.wake()), 1, self.wake())

    def test_초안으로_미루면_머리줄에_보인다(self):  # Step 10(리뷰 2회차): 판정이 틀려 계속 미뤄도 사람이 알게
        h, loop = self.loop_with(DRAFT)
        self.assertIn("지휘 입력 중 · 깨우기 미룸", loop.once(B + 900))
        self.assertIn("지휘 입력 중 · 깨우기 미룸", loop.once(B + 902))
        h.screen = EMPTY
        self.assertNotIn("지휘 입력 중", loop.once(B + 904))
        self.assertEqual(h.prompts, ["[seat] timeout a-verify=idle/15m"])

    def test_초안이_사라지면_다음_바퀴에_넣는다(self):
        h, loop = self.loop_with(DRAFT)
        loop.once(B + 900)
        h.screen = EMPTY
        loop.once(B + 902)
        self.assertEqual(h.prompts, ["[seat] timeout a-verify=idle/15m"])
        self.assertEqual([w["kind"] for w in self.wake()], ["deferred", "delivered"])

    def test_지휘_입력_줄을_못_읽으면_넣지_않고_머리줄에_경고한다(self):
        h, loop = self.loop_with(SHELL)
        text = loop.once(B + 900)
        self.assertEqual(h.prompts, [])
        self.assertIn("지휘 입력 줄을 못 읽음", text)
        self.assertEqual([(w["kind"], w["reason"]) for w in self.wake()], [("deferred", "conductor input unknown")])

    def test_화면_읽기가_실패해도_넣지_않는다(self):
        h, loop = self.loop_with(EMPTY)
        h.read_error = True
        text = loop.once(B + 900)
        self.assertEqual(h.prompts, [])
        self.assertIn("지휘 입력 줄을 못 읽음", text)


# ── Step 11: 색 코드 안의 숫자는 흐림이 아니다 (리뷰 2회차 · 2026-12-05 실측) ─────────
# 실측 줄은 검증 세션이 진짜 Claude Code 2.1 haiku 칸(사용자 승인 4번째)에서 `agent read --format ansi`로 읽은 그대로다.

REAL_RULE = "\x1b[0m\x1b[38;2;136;136;136m" + "─" * 60 + "\x1b[0m"  # 실측 가로줄(회색 24비트 글자색)
REAL_SLASH = f"❯{NBSP}\x1b[0m\x1b[38;2;153;204;255m/model\x1b[0m"  # 실측: /model을 치고 보내지 않음
REAL_ULTRATHINK = (f"❯{NBSP}\x1b[0m" + "".join(
    f"\x1b[38;2;{c}m{ch}\x1b[0m" for c, ch in zip(
        ["235;95;87", "245;139;87", "250;195;95", "145;200;130", "130;170;220",
         "155;130;200", "200;130;180", "235;95;87", "245;139;87", "250;195;95"], "ultrathink")))  # 실측(뒤 글은 뺌)
REAL_AFTER_RESPONSE = f"❯{NBSP}"  # 실측: 응답 뒤 idle, 2초 · 8초 뒤 모두 제안 글 없음


def real_screen(*box_lines):
    return "\n".join(list(HEAD) + [REAL_RULE] + list(box_lines) + [REAL_RULE] + list(STATUS)) + "\n"


class Given_색이_입혀진_입력창(GuardTest):
    def test_응답_뒤_빈_입력창은_비었다(self):
        self.assertEqual(seat.input_state(real_screen(REAL_AFTER_RESPONSE)), "empty")

    def test_실측_회색_가로줄_사이의_입력창도_판정한다(self):
        self.assertEqual(seat.input_state(real_screen(DIM_HINT)), "empty")
        self.assertEqual(seat.input_state(real_screen(f"❯{NBSP}초안 글 abc")), "draft")

    def test_색_코드_안의_2는_흐림이_아니다(self):
        for line in (REAL_SLASH,
                     f"❯{NBSP}\x1b[38;5;2m/model\x1b[0m",  # 256색
                     f"❯{NBSP}\x1b[48;2;55;55;55m글\x1b[0m"):  # 24비트 배경색
            self.assertEqual(seat.input_state(real_screen(line)), "draft", repr(line))

    def test_색으로_칠한_ultrathink만_있어도_초안이다(self):
        self.assertEqual(seat.input_state(real_screen(REAL_ULTRATHINK)), "draft")

    def test_콜론으로_쓴_색_코드도_흐림이_아니다(self):
        for sgr in ("38:2::177:185:249", "38:2:177:185:249"):  # 색 공간 칸이 빈 꼴 · 없는 꼴
            self.assertEqual(seat.input_state(real_screen(f"❯{NBSP}\x1b[{sgr}mx\x1b[0m")), "draft", sgr)

    def test_색_코드_안의_0은_흐림을_끄지_않는다(self):
        self.assertEqual(seat.input_state(real_screen(f"❯{NBSP}\x1b[2;38;2;100;0;0mTry \"edit\"\x1b[0m")), "empty")

    def test_콜론_묶음_뒤의_값도_제대로_읽는다(self):  # Step 12(리뷰 3회차): 콜론 묶음은 통째로 한 파라미터
        typed = f"❯{NBSP}\x1b[2mTry \x1b[48:2:2:5:22;2;0mtyped\x1b[0m"  # 흐림 → (배경색 · 흐림 · 끔) → 친 글
        hint = f"❯{NBSP}\x1b[38:2::1:2:3;2mTry \"edit\"\x1b[0m"  # (글자색 · 흐림) → 안내 문구
        self.assertEqual(seat.input_state(real_screen(typed)), "draft")
        self.assertEqual(seat.input_state(real_screen(hint)), "empty")


if __name__ == "__main__":
    unittest.main()
