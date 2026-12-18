"""pbd step 3 — 사이드바 칸 이름을 「워크스페이스:세션 이름」으로 보인다.

herdr 에이전트 이름은 바꾸지 않는다(seat.py가 그 이름으로 칸을 찾는다). 보이는 이름만
`pane report-metadata --display-agent`로 보고한다. 값은 모두 가짜.
"""
from __future__ import annotations

import unittest

import seat
from test_guards import B, FakeHerdr, GuardTest, ag


class LabelHerdr(FakeHerdr):
    """워크스페이스 목록을 주고 report-metadata 부름을 모은다."""

    def __init__(self, agents, spaces=None):
        super().__init__(agents)
        self.spaces = spaces if spaces is not None else [
            {"workspace_id": "w1", "label": "seat"}, {"workspace_id": "w3", "label": "vault"}]
        self.meta = []

    def __call__(self, *args):
        if args[:2] == ("workspace", "list"):
            if self.spaces == "fail":
                raise seat.HerdrError("server_down", "없음")
            return {"workspaces": self.spaces}
        if args[:2] == ("pane", "report-metadata"):
            self.meta.append(args)
        return super().__call__(*args)

    def shown(self):
        """칸 → 마지막에 보고한 (보이는 이름, 토큰들)."""
        out = {}
        for a in self.meta:
            label = a[a.index("--display-agent") + 1]
            tokens = [a[i + 1] for i, x in enumerate(a) if x == "--token"]
            out[a[2]] = (label, tokens)
        return out


def titled(name, status, pane, title):
    d = ag(name, status, pane)
    if title is not None:
        d["terminal_title_stripped"] = title
    return d


class SidebarLabel(unittest.TestCase):
    def test_workspace_and_session(self):
        self.assertEqual(seat.sidebar_label("seat", "conductor-seat", None), "seat:conductor-seat")

    def test_no_session_name_uses_herdr_name_then_claude(self):
        self.assertEqual(seat.sidebar_label("vault", "", "a-verify"), "vault:a-verify")
        self.assertEqual(seat.sidebar_label("vault", None, None), "vault:claude")

    def test_no_workspace_label(self):
        self.assertEqual(seat.sidebar_label(None, "learn", None), "learn")

    def test_long_name_is_cut_to_sidebar_width(self):
        got = seat.sidebar_label("vault", "개발자 양분화 미래예측 raw 문서 아주 긴 제목", None)
        self.assertLessEqual(seat.display_width(got), seat.SIDEBAR_W)
        self.assertTrue(got.startswith("vault:개발자"), got)
        self.assertTrue(got.endswith("…"), got)

    def test_control_chars_removed(self):
        got = seat.sidebar_label("se\x1b[31mat", "a\u009bb", None)
        self.assertNotIn("\x1b", got)
        self.assertNotIn("\u009b", got)


class BoardReportsLabel(GuardTest):
    def test_every_claude_pane_gets_a_label_and_tracks_keep_tokens(self):
        self.ledger_start()
        h = LabelHerdr([titled(None, "idle", "w1:p1", "conductor-seat"),
                        titled("a-verify", "working", "w1:p2", "claude-dotfiles-a"),
                        titled(None, "done", "w3:p8", None)])
        loop = seat.BoardLoop(h, "conductor", 15)
        self.assertNotIn("상태판 오류", loop.once(B))
        shown = h.shown()
        self.assertEqual(shown["w1:p1"], ("seat:conductor-seat", []))  # 손으로 연 칸: 이름만
        self.assertEqual(shown["w3:p8"], ("vault:claude", []))  # 세션 이름 없는 칸
        label, tokens = shown["w1:p2"]  # 트랙 칸: 이름 + 단계 · 기다림
        self.assertEqual(label, "seat:claude-dotfiles-a")
        self.assertEqual(tokens, ["step=0분", "waiting="])

    def test_blocked_track_token_values(self):
        self.ledger_start()
        h = LabelHerdr([titled("a-verify", "blocked", "w1:p2", "x")])
        seat.BoardLoop(h, "conductor", 15).once(B)
        self.assertEqual(h.shown()["w1:p2"][1], ["step=0분", "waiting=승인 창"])

    def test_name_only_report_clears_track_tokens(self):
        # herdr는 같은 source의 토큰을 합친다(실측): 트랙이 닫힌 칸에 지난 단계가 남지 않게 지운다
        h = LabelHerdr([titled(None, "idle", "w1:p1", "learn")])
        seat.BoardLoop(h, "conductor", 15).once(B)
        args = h.meta[0]
        self.assertEqual([args[i + 1] for i, x in enumerate(args) if x == "--clear-token"], ["step", "waiting"])

    def test_herdr_names_are_not_renamed(self):
        self.ledger_start()
        h = LabelHerdr([titled("a-verify", "working", "w1:p2", "x")])
        seat.BoardLoop(h, "conductor", 15).once(B)
        self.assertFalse([a for a in h.meta if "--agent" in a])
        self.assertTrue(h.meta and all("--ttl-ms" in a for a in h.meta))

    def test_same_label_not_reported_again_within_refresh(self):
        h = LabelHerdr([titled(None, "idle", "w1:p1", "learn")])
        loop = seat.BoardLoop(h, "conductor", 15)
        loop.once(B)
        loop.once(B + 2)
        self.assertEqual(len(h.meta), 1)
        h.agents = [titled(None, "idle", "w1:p1", "learn2")]
        loop.once(B + 4)
        self.assertEqual(h.shown()["w1:p1"][0], "seat:learn2")

    def test_workspace_list_failure_shows_session_only(self):
        h = LabelHerdr([titled(None, "idle", "w1:p1", "learn")], spaces="fail")
        text = seat.BoardLoop(h, "conductor", 15).once(B)
        self.assertNotIn("상태판 오류", text)
        self.assertEqual(h.shown()["w1:p1"][0], "learn")


if __name__ == "__main__":
    unittest.main()
