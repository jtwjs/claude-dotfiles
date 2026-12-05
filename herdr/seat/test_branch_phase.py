"""seat-phase Step 1 — 상태판 진행도와 지울 worktree 판정이 이 브랜치에서 바뀐 phase만 본다.

하네스 레포처럼 origin main에 오래 멈춘 phase가 커밋돼 있어도, 트랙 worktree는 자기 브랜치가 바꾼 phase로 판정한다.
진짜 git 레포를 임시 폴더에 만들고(origin은 같은 임시 폴더의 다른 레포), gh는 가짜(test_support.FakeGh)를 쓴다.
herdr는 부르지 않는다. git이 없으면 건너뛴다. 값 · 경로는 모두 가짜.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_support import GIT, FakeGh, add_worktree, git, make_repo

import seat

NOW = 1_764_918_720.0


def steps_json(prefix: str, done: int, total: int) -> str:
    return json.dumps({"steps": [{"step": i, "name": f"{prefix}-{i}",
                                  "status": "completed" if i <= done else "pending"}
                                 for i in range(1, total + 1)]})


def write_phase(root: Path, name: str, text: str) -> None:
    (root / "phases" / name).mkdir(parents=True, exist_ok=True)
    (root / "phases" / name / "index.json").write_text(text, encoding="utf-8")


def real(p) -> str:
    return os.path.realpath(str(p))


class 브랜치_phase(unittest.TestCase):
    """origin main에 멈춘 옛 phase(old, 1/3)가 있는 레포의 트랙 worktree."""

    def setUp(self):
        if GIT is None:
            self.skipTest("git이 없다")
        self.tmp = Path(tempfile.mkdtemp(prefix="seat-bphase-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.upstream = make_repo(self.tmp, "upstream")
        write_phase(self.upstream, "old", steps_json("old", 1, 3))
        git(self.upstream, "add", "phases")
        git(self.upstream, "commit", "-q", "-m", "old phase")
        git(self.tmp, "clone", "-q", str(self.upstream), "demo")
        self.repo = self.tmp / "demo"
        self.gh = FakeGh(self.tmp)
        patcher = mock.patch.dict(os.environ, self.gh.env())
        patcher.start()
        self.addCleanup(patcher.stop)

    def track(self, name: str, phase_text=None, commit=True) -> Path:
        wt = self.tmp / f"demo-{name}"
        add_worktree(self.repo, wt, f"f/{name}")
        if phase_text is not None:
            write_phase(wt, name, phase_text)
            if commit:
                git(wt, "add", "phases")
                git(wt, "commit", "-q", "-m", "phase")
        return wt

    def merged(self, wt: Path, number: int) -> None:
        branch = git(wt, "rev-parse", "--abbrev-ref", "HEAD")
        self.gh.answer_merged("demo", branch, [{"number": number, "headRefOid": git(wt, "rev-parse", "HEAD"),
                                                "mergedAt": "2026-12-05T01:00:00Z"}])

    def squash_into_main(self, wt: Path) -> None:
        """PR이 squash 머지된 뒤처럼 origin main에 같은 내용의 커밋을 더하고 받아 둔다."""
        for p in (wt / "phases").iterdir():
            if (p / "index.json").exists() and p.name != "old":
                write_phase(self.upstream, p.name, (p / "index.json").read_text(encoding="utf-8"))
        git(self.upstream, "add", "phases")
        git(self.upstream, "commit", "-q", "-m", "squash")
        git(self.repo, "fetch", "-q", "origin")

    def candidates(self) -> list:
        conf = {"seat": real(self.tmp / "seat"), "repos": [real(self.repo)]}
        return [real(c["path"]) for c in seat.gh_scan(conf, None, NOW)["candidates"]]

    # ---- 진행도 ----

    def test_진행도는_옛_phase가_아니라_브랜치가_바꾼_phase다(self):
        wt = self.track("flow", steps_json("flow", 9, 9))
        got = seat.BoardLoop._phase(str(wt))
        self.assertIn("9/9", got)
        self.assertNotIn("old", got)

    def test_브랜치_phase가_진행_중이면_그_phase의_지금_step이다(self):
        wt = self.track("flow", steps_json("flow", 2, 9))
        self.assertTrue(seat.BoardLoop._phase(str(wt)).endswith("2/9 flow-3"))

    def test_커밋_안_한_새_phase도_브랜치가_바꾼_phase다(self):
        wt = self.track("flow", steps_json("flow", 0, 4), commit=False)
        self.assertTrue(seat.BoardLoop._phase(str(wt)).endswith("0/4 flow-1"))

    def test_브랜치가_phase를_안_바꿨으면_지금_방식이다(self):
        wt = self.track("plain")
        self.assertTrue(seat.BoardLoop._phase(str(wt)).endswith("1/3 old-2"))

    def test_origin이_없으면_지금_방식이다(self):
        git(self.repo, "remote", "remove", "origin")
        wt = self.track("flow", steps_json("flow", 9, 9))
        self.assertTrue(seat.BoardLoop._phase(str(wt)).endswith("1/3 old-2"))

    # ---- 지울 worktree 판정 ----

    def test_브랜치_phase가_끝났으면_옛_phase가_있어도_지울_후보다(self):
        wt = self.track("flow", steps_json("flow", 9, 9))
        self.merged(wt, 31)
        self.squash_into_main(wt)
        self.assertEqual(self.candidates(), [real(wt)])

    def test_브랜치_phase가_안_끝났으면_지울_후보가_아니다(self):
        wt = self.track("flow", steps_json("flow", 4, 9))
        self.merged(wt, 32)
        self.assertEqual(self.candidates(), [])

    def test_한글_이름_phase가_안_끝났으면_지울_후보가_아니다(self):
        """core.quotePath 기본값이면 git이 비ASCII 경로를 따옴표 · 8진수로 내보낸다(리뷰 지적)."""
        wt = self.track("flow", steps_json("flow", 9, 9))
        write_phase(wt, "한글 단계", steps_json("ko", 1, 5))
        git(wt, "add", "phases")
        git(wt, "commit", "-q", "-m", "ko phase")
        self.merged(wt, 35)
        self.squash_into_main(wt)
        self.assertEqual(self.candidates(), [])
        self.assertTrue(seat.BoardLoop._phase(str(wt)).endswith("1/5 ko-2"))

    def test_브랜치가_phase를_안_바꿨으면_옛_phase_때문에_지울_후보가_아니다(self):
        wt = self.track("plain")
        self.merged(wt, 33)
        self.assertEqual(self.candidates(), [])

    def test_origin이_없으면_옛_phase_때문에_지울_후보가_아니다(self):
        git(self.repo, "remote", "remove", "origin")
        wt = self.track("flow", steps_json("flow", 9, 9))
        self.merged(wt, 34)
        self.assertEqual(self.candidates(), [])


if __name__ == "__main__":
    unittest.main()
