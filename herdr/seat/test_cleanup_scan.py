"""Step 5 — 지휘 설정 읽기 · 머지된 worktree 찾기 · 검사 수 읽기 (AC-10 · AC-12 조회 · AC-5 검사 수).

진짜 git 레포 · worktree를 임시 폴더에 만들고, gh는 가짜(test_support.FakeGh)를 쓴다. herdr는 부르지 않는다.
git이 없으면 건너뛴다. 값 · 경로는 모두 가짜. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_support import GIT, FakeGh, add_worktree, git, make_repo

try:
    import seat
except ImportError:  # 구현 전(RED)에는 테스트마다 실패로 보이게 한다
    seat = None

NOW = 1_764_918_720.0
NAMES = ("ok", "dirty", "moved", "locked", "open")


def real(p) -> str:
    return os.path.realpath(str(p))


class TmpCase(unittest.TestCase):
    def setUp(self):
        if GIT is None:
            self.skipTest("git이 없다")
        self.tmp = Path(tempfile.mkdtemp(prefix="seat-scan-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)

    def env(self, values: dict, drop=()):
        patcher = mock.patch.dict(os.environ, values)
        patcher.start()
        self.addCleanup(patcher.stop)
        for k in drop:
            os.environ.pop(k, None)


class 지휘_설정_읽기(TmpCase):
    """conductor_conf."""

    def test_지휘_설정이_없으면_None이다(self):
        conf = self.tmp / "conductor.json"
        self.env({"SEAT_CONDUCTOR_CONF": str(conf)})
        self.assertIsNone(seat.conductor_conf())
        for text in ("{깨짐", json.dumps({"seat": "~/s", "repos": "~/r"}), json.dumps(["x"])):
            conf.write_text(text, encoding="utf-8")
            self.assertIsNone(seat.conductor_conf(), text)

    def test_지휘_설정의_물결표_경로를_실제_경로로_푼다(self):
        home = self.tmp / "home"
        (home / "seat").mkdir(parents=True)
        (home / "r1").mkdir()
        conf = self.tmp / "conductor.json"
        conf.write_text(json.dumps({"seat": "~/seat", "repos": ["~/r1"], "secondBrain": {}}), encoding="utf-8")
        self.env({"SEAT_CONDUCTOR_CONF": str(conf), "HOME": str(home)})
        got = seat.conductor_conf()
        self.assertEqual(got["seat"], real(home / "seat"))
        self.assertEqual(got["repos"], [real(home / "r1")])


    def test_지휘_설정의_볼트_경로를_읽는다(self):
        """seat-panel step 7: secondBrain.path → vault(물결표를 풀고 실제 경로). 없으면 None."""
        home = self.tmp / "home"
        (home / "wiki").mkdir(parents=True)
        conf = self.tmp / "conductor.json"
        self.env({"SEAT_CONDUCTOR_CONF": str(conf), "HOME": str(home)})
        conf.write_text(json.dumps({"seat": "~", "repos": [], "secondBrain": {"path": "~/wiki"}}), encoding="utf-8")
        self.assertEqual(seat.conductor_conf()["vault"], real(home / "wiki"))
        for brain in ({}, {"path": 3}, "x"):
            conf.write_text(json.dumps({"seat": "~", "repos": [], "secondBrain": brain}), encoding="utf-8")
            self.assertIsNone(seat.conductor_conf()["vault"], brain)
        conf.write_text(json.dumps({"seat": "~", "repos": []}), encoding="utf-8")
        self.assertIsNone(seat.conductor_conf()["vault"])

class 머지된_worktree_찾기(TmpCase):
    """gh_scan — worktree 다섯: ok(후보) · dirty(추적 안 된 파일) · moved(머지 뒤 커밋) · locked · open(머지 PR 없음)."""

    def setUp(self):
        super().setUp()
        self.repo = make_repo(self.tmp, "demo")
        self.seat_dir = self.tmp / "seat"
        self.seat_dir.mkdir()
        self.wt = {n: self.tmp / f"demo-{n}" for n in NAMES}
        heads = {n: add_worktree(self.repo, self.wt[n], f"f/{n}") for n in NAMES}
        (self.wt["dirty"] / "new.txt").write_text("추적 안 된 파일\n")
        (self.wt["moved"] / "more.txt").write_text("머지 뒤 커밋\n")
        git(self.wt["moved"], "add", "more.txt")
        git(self.wt["moved"], "commit", "-q", "-m", "after merge")
        git(self.repo, "worktree", "lock", str(self.wt["locked"]))
        self.gh = FakeGh(self.tmp)
        for i, n in enumerate(("ok", "dirty", "moved", "locked")):
            self.gh.answer_merged("demo", f"f/{n}", [{"number": 10 + i, "headRefOid": heads[n],
                                                      "mergedAt": "2026-12-05T01:00:00Z"}])
        self.gh.answer_open("demo", [
            {"number": 186, "title": "정리 줄", "isDraft": False, "headRefName": "f/open"},
            {"number": 187, "title": "아직 초안", "isDraft": True, "headRefName": "f/draft"},
        ])
        self.env(self.gh.env())
        self.conf = {"seat": real(self.seat_dir), "repos": [real(self.repo)]}

    def paths(self, result):
        return [real(c["path"]) for c in result["candidates"]]

    def test_worktree_다섯_중_조건_넷이_다_맞는_것만_후보다(self):
        r = seat.gh_scan(self.conf, None, NOW)
        self.assertIs(r["ok"], True)
        self.assertEqual(r["last_ok"], NOW)
        self.assertEqual(self.paths(r), [real(self.wt["ok"])])
        self.assertEqual(r["candidates"][0]["repo"], "demo")

    def test_주_worktree는_늘_빠진다(self):
        self.gh.answer_merged("demo", "main", [{"number": 1, "headRefOid": git(self.repo, "rev-parse", "HEAD"),
                                                "mergedAt": "2026-12-05T01:00:00Z"}])
        r = seat.gh_scan(self.conf, None, NOW)
        self.assertNotIn(real(self.repo), self.paths(r))
        heads_asked = [c["args"][c["args"].index("--head") + 1] for c in self.gh.calls() if "--head" in c["args"]]
        self.assertNotIn("main", heads_asked)
        self.assertEqual(sorted(heads_asked), sorted(f"f/{n}" for n in NAMES))

    def test_스캔_뒤에도_모든_worktree_폴더가_남아_있다(self):
        before = git(self.repo, "worktree", "list", "--porcelain")
        seat.gh_scan(self.conf, None, NOW)
        for p in self.wt.values():
            self.assertTrue(p.is_dir(), p)
        self.assertTrue((self.wt["dirty"] / "new.txt").exists())
        self.assertEqual(git(self.repo, "worktree", "list", "--porcelain"), before)

    def test_초안_PR은_머지_대기가_아니다(self):
        r = seat.gh_scan(self.conf, None, NOW)
        self.assertEqual(r["prs"], [{"repo": "demo", "number": 186, "title": "정리 줄"}])

    def test_열린_PR이_없으면_머지_대기가_0이다(self):
        self.gh.answer_open("demo", [])
        r = seat.gh_scan(self.conf, None, NOW)
        self.assertIs(r["ok"], True)
        self.assertEqual(r["prs"], [])

    def test_gh가_실패하면_ok가_거짓이고_후보를_새로_늘리지_않는다(self):
        prev = {"ok": True, "last_ok": 100.0, "prs": [{"repo": "demo", "number": 1, "title": "전"}], "candidates": []}
        self.gh.set_mode("fail")
        r = seat.gh_scan(self.conf, prev, NOW)
        self.assertEqual(r, {"ok": False, "last_ok": 100.0, "prs": prev["prs"], "candidates": []})
        self.assertEqual(seat.gh_scan(self.conf, None, NOW), {"ok": False, "last_ok": None, "prs": [], "candidates": []})
        self.gh.set_mode(None)
        empty_bin = self.tmp / "no-gh"
        empty_bin.mkdir()
        self.env({"PATH": f"{empty_bin}:{os.path.dirname(GIT)}"})
        missing = seat.gh_scan(self.conf, prev, NOW)
        self.assertIs(missing["ok"], False, "gh 실행 파일이 없으면 실패다")
        self.assertEqual(missing["candidates"], [])

    def test_gh가_JSON이_아닌_글을_내면_실패로_본다(self):
        self.gh.set_mode("garbage")
        r = seat.gh_scan(self.conf, None, NOW)
        self.assertIs(r["ok"], False)
        self.assertEqual(r["candidates"], [])

    def test_gh가_다시_성공하면_마지막_성공_시각이_바뀐다(self):
        self.gh.set_mode("fail")
        r1 = seat.gh_scan(self.conf, {"ok": True, "last_ok": 100.0, "prs": [], "candidates": []}, NOW)
        self.assertEqual(r1["last_ok"], 100.0)
        self.gh.set_mode(None)
        r2 = seat.gh_scan(self.conf, r1, NOW + 300)
        self.assertIs(r2["ok"], True)
        self.assertEqual(r2["last_ok"], NOW + 300)
        self.assertEqual(self.paths(r2), [real(self.wt["ok"])])

    def test_git이_실패한_레포는_건너뛴다(self):
        not_git = self.tmp / "notgit"
        not_git.mkdir()
        conf = dict(self.conf, repos=[real(not_git), real(self.repo)])
        r = seat.gh_scan(conf, None, NOW)
        self.assertIs(r["ok"], True)
        self.assertEqual(self.paths(r), [real(self.wt["ok"])])


HARNESS = {"verify": {"lint": "bash -n sync.sh", "test": "python3 -m unittest discover -s herdr/seat"}}
PS_ROWS = [
    "10 1 /bin/zsh -c 'python3 -m unittest discover -s herdr/seat -p test_*.py'",
    "11 10 python3 -m unittest discover -s herdr/seat -p test_*.py",
    "20 1 rg 'pnpm verify' docs",
    "30 1 /usr/sbin/sshd",
]


class 끝나지_않은_phase(TmpCase):
    """gh_scan — 머지 · 깨끗함 · HEAD 같음 · 안 잠김인데 worktree에 phase가 있는 경우(step 15, 리뷰 지적).
    phase 하나를 PR 둘로 나눠 내는 트랙은 앞 PR이 머지되면 조건 넷이 다 맞는다. 아직 일하는 worktree다."""

    def setUp(self):
        super().setUp()
        self.repo = make_repo(self.tmp, "demo")
        self.gh = FakeGh(self.tmp)
        steps = lambda done: {"steps": [{"step": i, "name": f"s{i}", "status": "completed" if i <= done else "pending"}
                                        for i in (1, 2, 3)]}
        files = {"unfinished": json.dumps(steps(2)), "broken": "{반쯤", "finished": json.dumps(steps(3))}
        self.wt = {}
        for i, (n, text) in enumerate(files.items()):
            wt = self.tmp / f"demo-{n}"
            add_worktree(self.repo, wt, f"f/{n}")
            (wt / "phases" / "x").mkdir(parents=True)
            (wt / "phases" / "x" / "index.json").write_text(text, encoding="utf-8")
            git(wt, "add", "phases")
            git(wt, "commit", "-q", "-m", "phase")
            self.gh.answer_merged("demo", f"f/{n}", [{"number": 20 + i, "headRefOid": git(wt, "rev-parse", "HEAD"),
                                                      "mergedAt": "2026-12-05T01:00:00Z"}])
            self.wt[n] = wt
        self.env(self.gh.env())
        self.conf = {"seat": real(self.tmp / "seat"), "repos": [real(self.repo)]}
        self.found = [real(c["path"]) for c in seat.gh_scan(self.conf, None, NOW)["candidates"]]

    def test_끝나지_않은_phase가_있는_worktree는_지울_후보가_아니다(self):
        self.assertNotIn(real(self.wt["unfinished"]), self.found)

    def test_깨진_index_json이_있는_worktree도_지울_후보가_아니다(self):
        self.assertNotIn(real(self.wt["broken"]), self.found)

    def test_모든_phase가_끝난_worktree는_지울_후보다(self):
        self.assertEqual(self.found, [real(self.wt["finished"])])

    def test_git_status는_index_lock을_잡지_않는다(self):
        """스캔의 git status가 index를 다시 쓰면 그 순간 트랙의 git commit이 index.lock으로 실패할 수 있다."""
        wt = self.wt["finished"]
        index = Path(git(wt, "rev-parse", "--git-dir")) / "index"
        tracked = wt / "phases" / "x" / "index.json"
        later = tracked.stat().st_mtime + 120
        os.utime(tracked, (later, later))  # 내용은 같고 시각만 바뀜 → git status가 index를 새로 고치려 한다
        before = index.stat().st_mtime_ns
        seat.gh_scan(self.conf, None, NOW)
        self.assertEqual(index.stat().st_mtime_ns, before)


class 검사_수_읽기(TmpCase):
    """verify_count."""

    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "demo"
        (self.repo / ".claude").mkdir(parents=True)
        self.ps = self.tmp / "ps.txt"
        self.conf = {"seat": real(self.tmp), "repos": [real(self.repo)]}

    def write(self, harness_text: str, rows) -> None:
        (self.repo / ".claude" / "harness.json").write_text(harness_text, encoding="utf-8")
        self.ps.write_text("\n".join(rows) + "\n", encoding="utf-8")

    def test_ps_출력에_UTF8이_아닌_바이트가_있어도_검사_수를_센다(self):
        """argv에 UTF-8이 아닌 바이트가 든 프로세스 하나에 상태판이 바퀴마다 오류로만 그려졌다(step 15, 리뷰 지적)."""
        self.write(json.dumps(HARNESS), [])
        out = self.tmp / "ps-out.bin"
        out.write_bytes(("\n".join(PS_ROWS) + "\n").encode("utf-8") + b"99 1 weird\xff name\n")
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        (bin_dir / "ps").write_text(f'#!/bin/sh\ncat "{out}"\n')
        (bin_dir / "ps").chmod(0o755)
        self.env({"PATH": f"{bin_dir}:{os.environ.get('PATH', '')}"}, drop=("CLAUDE_VERIFY_PS", "CLAUDE_VERIFY_MAX"))
        self.assertEqual(seat.verify_count(self.conf), (1, 2))

    def test_가짜_ps_목록으로_검사_1_상한_2를_센다(self):
        self.write(json.dumps(HARNESS), PS_ROWS)
        self.env({"CLAUDE_VERIFY_PS": str(self.ps)}, drop=("CLAUDE_VERIFY_MAX",))
        self.assertEqual(seat.verify_count(self.conf), (1, 2))

    def test_깨진_harness_json은_늘_세는_명령만_쓴다(self):
        self.write("{깨짐", PS_ROWS + ["40 1 pnpm verify"])
        self.env({"CLAUDE_VERIFY_PS": str(self.ps)}, drop=("CLAUDE_VERIFY_MAX",))
        self.assertEqual(seat.verify_count(self.conf), (1, 2))

    def test_상한이_1_미만이거나_숫자가_아니면_2다(self):
        self.write(json.dumps(HARNESS), PS_ROWS)
        for value, limit in (("0", 2), ("abc", 2), ("3", 3)):
            self.env({"CLAUDE_VERIFY_PS": str(self.ps), "CLAUDE_VERIFY_MAX": value})
            self.assertEqual(seat.verify_count(self.conf), (1, limit), value)


class upstream_이름_고르기(unittest.TestCase):
    """seat-fix step 2 — head_branch(입출력 없음)."""

    def test_원격_추적_upstream이면_원격_쪽_이름이고_아니면_로컬_이름이다(self):
        cases = [
            ("local-x", "refs/remotes/origin/f/remote-x", "f/remote-x"),
            ("local-x", "refs/remotes/upstream/main", "main"),
            ("local-x", "", "local-x"),
            ("local-x", None, "local-x"),
            ("local-x", "refs/heads/main", "local-x"),
            ("local-x", "refs/remotes/origin", "local-x"),
        ]
        for local, up, want in cases:
            self.assertEqual(seat.head_branch(local, up), want, (local, up))


class upstream_이름으로_찾기(TmpCase):
    """seat-fix step 2 — gh_scan이 로컬 이름이 아니라 upstream 이름으로 머지된 PR을 찾는다."""

    def setUp(self):
        super().setUp()
        self.repo = make_repo(self.tmp, "demo")
        git(self.repo, "remote", "add", "origin", "https://example.invalid/demo.git")
        self.gh = FakeGh(self.tmp)
        self.renamed = self.tmp / "demo-renamed"
        self.plain = self.tmp / "demo-plain"
        head_r = add_worktree(self.repo, self.renamed, "local-x")
        git(self.repo, "config", "branch.local-x.remote", "origin")
        git(self.repo, "config", "branch.local-x.merge", "refs/heads/f/remote-x")
        head_p = add_worktree(self.repo, self.plain, "f/plain")
        self.based = self.tmp / "demo-based"
        head_b = add_worktree(self.repo, self.based, "f/based")
        git(self.repo, "config", "branch.f/based.remote", "origin")
        git(self.repo, "config", "branch.f/based.merge", "refs/heads/main")  # branch.autoSetupMerge=true 꼴
        self.gh.answer_merged("demo", "f/based", [{"number": 32, "headRefOid": head_b,
                                                    "mergedAt": "2026-12-05T01:00:00Z"}])
        self.gh.answer_merged("demo", "f/remote-x", [{"number": 30, "headRefOid": head_r,
                                                       "mergedAt": "2026-12-05T01:00:00Z"}])
        self.gh.answer_merged("demo", "f/plain", [{"number": 31, "headRefOid": head_p,
                                                    "mergedAt": "2026-12-05T01:00:00Z"}])
        self.gh.answer_open("demo", [])
        self.env(self.gh.env())
        self.conf = {"seat": real(self.tmp / "seat"), "repos": [real(self.repo)]}

    def test_원격_이름이_다른_worktree도_upstream_이름으로_찾아_후보가_된다(self):
        r = seat.gh_scan(self.conf, None, NOW)
        self.assertIs(r["ok"], True)
        self.assertEqual(sorted(real(c["path"]) for c in r["candidates"]),
                         sorted([real(self.renamed), real(self.plain), real(self.based)]))
        heads_asked = [c["args"][c["args"].index("--head") + 1] for c in self.gh.calls() if "--head" in c["args"]]
        self.assertEqual(sorted(heads_asked), ["f/based", "f/plain", "f/remote-x"],
                         "upstream이 주 worktree 브랜치(main)면 로컬 이름으로 묻는다")


if __name__ == "__main__":
    unittest.main()
