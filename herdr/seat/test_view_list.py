"""seat-list step 1 — 보는 칸 설계서 탭: 목록 먼저, Enter로 상세, Esc로 목록.

pty의 `seat.py view`에 가짜 glow를 PATH로 준다(test_view_design의 GlowViewTest). 진짜 herdr · mmdc는 부르지 않는다.
파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import unittest

from test_view_app import ask, q_item
from test_view_design import GlowViewTest

ALPHA = "# 알파 설계서\n\n알파 본문 줄\n\n![구조](img/a.png)\n\n```mermaid\ngraph TD\n  A --> B\n```\n\n알파 끝\n"
BETA = "# 베타 설계서\n\n베타 본문 줄\n"


class ListTest(GlowViewTest):
    def two_tracks(self):
        a = self.worktree("wt-alpha", ALPHA)
        b = self.worktree("wt-beta", BETA)
        self.board(tracks=[self.track(a, name="claude-dotfiles-alpha-verify", track="claude-dotfiles-alpha"),
                           self.track(b, name="claude-dotfiles-beta-verify", track="claude-dotfiles-beta")])
        v = self.view(cols=90, rows=30)
        self.assertIsNotNone(v.wait_text("[Finn 차례]"), v.text())
        v.send("tab")
        self.assertIsNotNone(v.wait_text("베타 설계서"), v.text())
        return v

    def selected(self, v) -> str:
        return next((l for l in v.text().splitlines()[1:] if "●" in l), "")


class Given_상태가_바뀐_뒤(ListTest):
    def test_설계서_탭에_들어가면_목록이_먼저이고_본문은_안_보인다(self):
        v = self.two_tracks()
        alpha, beta = v.line("알파 설계서"), v.line("베타 설계서")
        self.assertIn("alpha", alpha)
        self.assertNotIn("claude-dotfiles-alpha", alpha, "상태판과 같은 짧은 트랙 이름")
        self.assertIn("그림 2", alpha)
        self.assertIn("beta", beta)
        self.assertNotIn("그림", beta, "그림이 없으면 수를 쓰지 않는다")
        self.assertIn("●", alpha, "처음엔 첫 줄을 고른다")
        self.assertIsNone(v.line("알파 본문 줄"), v.text())
        self.assertIsNone(v.line("GLOW:"), v.text())
        self.assertEqual(self.calls(), [], "목록은 glow를 부르지 않는다")

    def test_아래로_고르고_Enter면_그_설계서_상세이고_Esc면_고른_줄_그대로_목록이다(self):
        v = self.two_tracks()
        v.send("down", "enter")
        self.assertIsNotNone(v.wait_text("GLOW:베타 본문 줄"), v.text())
        self.assertIn("beta", self.header(v))
        self.assertIn("DESIGN-DOC.md", self.header(v))
        v.send("esc")
        self.assertIsNotNone(v.wait_for(lambda t: "GLOW:" not in t and "베타 설계서" in t), v.text())
        self.assertIn("베타 설계서", self.selected(v))
        self.assertIn("[설계서]", self.header(v))
        v.send("esc")
        self.assertIsNotNone(v.wait_for(lambda t: "[Finn 차례]" in t.splitlines()[0]), v.text())

    def test_질문에서_Enter로_연_설계서는_상세로_바로_가고_Esc면_목록이다(self):
        mine = self.worktree("wt-mine", "# 내 설계서\n\n질문 근거 줄\n")
        other = self.worktree("wt-other", BETA)
        doc = str(mine / "docs" / "feat-2026-12-05" / "DESIGN-DOC.md")
        self.questions(ask("F1", "근거 보기", [("A", "가"), ("B", "나")], "A", "이유", doc=doc))
        self.board(finn=[q_item("F1", "근거 보기")], tracks=[self.track(other)])
        v = self.view()
        self.assertIsNotNone(v.wait_text("근거 보기"), v.text())
        v.send("enter")
        self.assertIsNotNone(v.wait_text("GLOW:질문 근거 줄"), v.text())
        v.send("esc")
        self.assertIsNotNone(v.wait_for(lambda t: "GLOW:" not in t and "베타 설계서" in t), v.text())
        self.assertIn("[설계서]", self.header(v))


class Given_그_밖(ListTest):
    def test_상세_머리_줄에_그림이_있으면_그림_수와_n_p_안내가_있다(self):
        v = self.two_tracks()
        v.send("enter")
        self.assertIsNotNone(v.wait_text("GLOW:알파 본문 줄"), v.text())
        self.assertIn("그림 1개 · n/p로 이동", self.header(v))  # mmdc가 없으면 mermaid는 코드라 n/p로 못 뛴다
        v.send("esc", "down", "enter")
        self.assertIsNotNone(v.wait_text("GLOW:베타 본문 줄"), v.text())
        self.assertNotIn("n/p로 이동", self.header(v))


class Given_빈_값과_경계(ListTest):
    def test_제목_줄이_없으면_설계서_폴더_이름이다(self):
        wt = self.worktree("wt-notitle", "본문만 있고\n```\n# 울타리 안 제목\n```\n")
        self.board(tracks=[self.track(wt)])
        v = self.view()
        self.assertIsNotNone(v.wait_text("[Finn 차례]"), v.text())
        v.send("tab")
        self.assertIsNotNone(v.wait_text("feat-2026-12-05"), v.text())
        self.assertIsNone(v.line("울타리 안 제목"), v.text())

    def test_맨_위에서_위로_맨_아래에서_아래로_가도_끝에_머문다(self):
        v = self.two_tracks()
        v.send("up")
        v.pump(0.5)
        self.assertIn("알파 설계서", self.selected(v))
        v.send("down", "down", "down")
        self.assertIsNotNone(v.wait_for(lambda t: "베타 설계서" in self.selected(v)), v.text())
        v.pump(0.5)
        self.assertIn("베타 설계서", self.selected(v))


if __name__ == "__main__":
    unittest.main()
