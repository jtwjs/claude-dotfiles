"""seat-panel Step 5 — 트랙 하나 = Inbox 스레드 하나로 잇는다 (AC-13 · AC-14 · AC-15 · AC-16).

같은 레포 프로젝트(프로젝트 root == 트랙 레포) 안에서 ① 이름 앞머리 「<짧은 이름> · 」 ② 스레드 PR 머리 브랜치 ==
트랙 브랜치 ③ 첨부 경로가 트랙 worktree 안 순으로 잇는다(ADR-003). 순수 함수. 값 · 경로는 모두 가짜. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import unittest

import seat

REPO = "/tmp/x/demo"


def thread(tid, name="", pulls=(), paths=()) -> dict:
    return {"id": tid, "name": name, "last_at": 0.0, "open": [], "closed_at": None, "picked": [], "doc": None,
            "pulls": [{"ref": "o/r#1", "title": "t", "state": "open", "head": h} for h in pulls],
            "paths": list(paths)}


def project(root=REPO, *threads, name="demo") -> dict:
    return {"project": {"name": name, "root": root}, "threads": list(threads)}


def track(short, branch="auto", repo=REPO) -> dict:
    return {"track": f"demo-{short}", "short": short, "repo": repo, "worktree": f"/tmp/x/demo-{short}",
            "branch": f"feature/{short}" if branch == "auto" else branch}


class Given_빈_값과_경계(unittest.TestCase):
    def test_트랙이나_스레드가_없으면_빈_사전이다(self):
        self.assertEqual(seat.link_threads([], []), {})
        self.assertEqual(seat.link_threads([project(REPO, thread("msg_A1aaaa", "alpha · 주제"))], []), {})
        self.assertEqual(seat.link_threads([], [track("alpha")]), {})
        self.assertEqual(seat.link_threads([project(REPO)], [track("alpha")]), {})
        self.assertEqual(seat.track_short("claude-harness-lrn", ["claude-harness"]), "lrn")
        self.assertEqual(seat.track_short("demo-alpha", ["demo"]), seat._short_track("demo-alpha", ["demo"]))


class Given_비정상_입력(unittest.TestCase):
    def test_다른_레포_프로젝트는_같은_짧은_이름이어도_잇지_않는다(self):
        other = project("/tmp/x/other", thread("msg_B1bbbb", "alpha · 주제", pulls=["feature/alpha"],
                                                 paths=["/tmp/x/demo-alpha/docs/a.md"]), name="other")
        self.assertEqual(seat.link_threads([other], [track("alpha")]), {})
        broken = {"project": None, "threads": [thread("msg_C1cccc", "alpha · 주제")]}
        self.assertEqual(seat.link_threads([broken], [track("alpha")]), {}, "프로젝트를 못 읽었으면 잇지 않는다")
        self.assertEqual(seat.link_threads([project(REPO + "/", thread("msg_D1dddd", "alpha · 주제"))],
                                           [track("alpha", repo=REPO)]), {"msg_D1dddd": "demo-alpha"},
                         "끝 / 는 떼고 비교한다")


class Given_실패_경로(unittest.TestCase):
    def test_어느_규칙에도_안_맞으면_잇지_않는다(self):
        p = project(REPO,
                    thread("msg_E1eeee", "beta · 주제"),                                   # 다른 짧은 이름
                    thread("msg_E2eeee", "alpha·붙여씀"),                                 # 「 · 」 꼴이 아니다
                    thread("msg_E3eeee", "규칙 전 이름", pulls=["feature/other"]),          # 다른 브랜치
                    thread("msg_E4eeee", "규칙 전 이름", paths=["/tmp/x/demo-alpha2/docs/a.md"]),  # 이름만 비슷한 폴더
                    thread("msg_E5eeee", "규칙 전 이름", pulls=[None]))
        self.assertEqual(seat.link_threads([p], [track("alpha"), track("nobranch", branch=None)]), {})


class Given_상태가_바뀐_뒤(unittest.TestCase):
    def test_이름_앞머리_PR_머리_브랜치_첨부_경로_순으로_잇는다(self):
        p = project(REPO,
                    thread("msg_F1ffff", "alpha · 결과 채점"),
                    thread("msg_F2ffff", "규칙 전 이름", pulls=["feature/beta"]),
                    thread("msg_F3ffff", "explain 학습용 시각 방향", paths=["/tmp/x/demo-gamma/docs/f/DESIGN-DOC.md"]),
                    thread("msg_F4ffff", "alpha · 앞머리가 먼저", pulls=["feature/beta"],
                           paths=["/tmp/x/demo-gamma/x.md"]),
                    thread("msg_F5ffff", "규칙 전", pulls=["feature/beta"], paths=["/tmp/x/demo-gamma/x.md"]),
                    thread("msg_F6ffff", "worktree 자체", paths=["/tmp/x/demo-gamma"]))
        tracks = [track("alpha"), track("beta"), track("gamma")]
        tracks[2]["worktree"] += "/"
        self.assertEqual(seat.link_threads([p], tracks), {
            "msg_F1ffff": "demo-alpha", "msg_F2ffff": "demo-beta", "msg_F3ffff": "demo-gamma",
            "msg_F4ffff": "demo-alpha", "msg_F5ffff": "demo-beta", "msg_F6ffff": "demo-gamma"})
        twins = [track("alpha"), dict(track("alpha"), track="demo-alpha-2")]
        self.assertEqual(seat.link_threads([project(REPO, thread("msg_G1gggg", "alpha · 주제"))], twins),
                         {"msg_G1gggg": "demo-alpha"}, "같은 단계에서 맞는 트랙이 둘이면 트랙 순서의 첫 트랙")


if __name__ == "__main__":
    unittest.main()
