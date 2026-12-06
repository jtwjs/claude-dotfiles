"""seat-panel Step 3 — 트랙 줄 단계는 그 트랙 브랜치가 바꾼 phase만 보이고, blocked step 사유를 읽는다.

AC-6 · AC-7 · AC-8 · AC-5(자료). 바뀐 phase가 없으면 「설계 중」, git이 실패하면 「단계 ?」(설계서 「8. 상황별 동작」).
정리 판정(_phases_done)은 그대로 모든 phase를 본다. 진짜 git 레포를 임시 폴더에 만든다(test_branch_phase 준비 그대로).
herdr는 부르지 않는다. git이 없으면 건너뛴다. 값 · 경로는 모두 가짜. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import unittest

import test_branch_phase as tb
from test_branch_phase import steps_json
from test_support import git

import seat


def blocked_json(prefix: str, reason) -> str:
    steps = [{"step": 1, "name": f"{prefix}-1", "status": "completed"},
             {"step": 2, "name": f"{prefix}-2", "status": "blocked"},
             {"step": 3, "name": f"{prefix}-3", "status": "pending"}]
    if reason is not None:
        steps[1]["blocked_reason"] = reason
    return json.dumps({"steps": steps})


class PhaseMine(tb.브랜치_phase):
    """test_branch_phase 준비(origin main에 멈춘 옛 phase old 1/3)를 그대로 쓴다. 부모 테스트는 여기서 다시 돌지 않는다."""


for _n in [n for n in dir(tb.브랜치_phase) if n.startswith("test_")]:
    setattr(PhaseMine, _n, None)


class Given_빈_값과_경계(PhaseMine):
    def test_브랜치가_phase를_안_바꿨으면_설계_중이고_다른_phase를_안_보인다(self):
        wt = self.track("plain")
        self.assertEqual(seat.track_phase(str(wt)), {"text": "설계 중", "step": "", "blocked": []})
        got = seat.BoardLoop._phase(str(wt))
        self.assertEqual(got, "설계 중")
        self.assertNotIn("old", got)
        self.assertNotIn("1/3", got)
        self.assertEqual(seat.track_phase(None), {"text": "-", "step": "", "blocked": []})


class Given_비정상_입력(unittest.TestCase):
    def test_blocked_사유가_비었거나_index가_깨졌으면(self):
        self.assertEqual(seat.phase_blocked(blocked_json("x", "")), ["사유 없음"])
        self.assertEqual(seat.phase_blocked(blocked_json("x", None)), ["사유 없음"])
        self.assertEqual(seat.phase_blocked(blocked_json("x", "  lrn 머지 대기 \n")), ["lrn 머지 대기"])
        self.assertEqual(seat.phase_blocked("{깨진"), [])
        self.assertEqual(seat.phase_blocked(json.dumps({"no": "steps"})), [])
        self.assertEqual(seat.phase_blocked(json.dumps([1, 2])), [])
        self.assertEqual(seat.phase_blocked(steps_json("x", 1, 3)), [], "blocked가 없으면 빈 목록")
        self.assertIsNone(seat.pick_phase([]))
        self.assertIsNone(seat.pick_phase([(1.0, "{깨진")]))


class Given_실패_경로(PhaseMine):
    def test_git이_실패하면_단계_물음표이고_정리는_모든_phase를_본다(self):
        git(self.repo, "remote", "remove", "origin")
        wt = self.track("flow", steps_json("flow", 9, 9))
        self.assertEqual(seat.track_phase(str(wt))["text"], "단계 ?")
        self.assertEqual(seat.BoardLoop._phase(str(wt)), "단계 ?")
        self.assertFalse(seat._phases_done(str(wt)), "정리 판정은 옛 phase(1/3)까지 보아 안 끝남")
        plain = self.tmp / "not-git"
        plain.mkdir()
        self.assertEqual(seat.track_phase(str(plain))["text"], "단계 ?")


class Given_상태가_바뀐_뒤(PhaseMine):
    def test_브랜치가_바꾼_phase의_진행도와_지금_step과_blocked_사유를_낸다(self):
        wt = self.track("flow", blocked_json("flow", "lrn 머지 대기"))
        got = seat.track_phase(str(wt))
        self.assertTrue(got["text"].endswith("1/3 flow-2"), got)
        self.assertNotIn("old", got["text"])
        self.assertEqual(got["step"], "flow-2")
        self.assertEqual(got["blocked"], ["lrn 머지 대기"])
        self.assertEqual(seat.BoardLoop._phase(str(wt)), got["text"])
        fresh = self.track("new", steps_json("new", 0, 4), commit=False)
        got = seat.track_phase(str(fresh))
        self.assertTrue(got["text"].endswith("0/4 new-1"), got)
        self.assertEqual((got["step"], got["blocked"]), ("new-1", []))
        self.assertEqual(seat.pick_phase([(1.0, steps_json("a", 1, 2)), (2.0, steps_json("b", 0, 2))])["current"], "b-1")


if __name__ == "__main__":
    unittest.main()
