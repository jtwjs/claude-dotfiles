"""seat-panel Step 8 — 최근 일 · 볼트와 릴리스 재료: 머지 목록 · 하네스 릴리스 · dotfiles sync · 볼트 · 설치본.

AC-31 · AC-32(자료) · AC-25(머지 수). 코어(count_newer · recent_lines)는 바로 부르고, gh_scan은 진짜 git 레포와
가짜 gh(test_support.FakeGh, gh 2.21에 있는 인자만 받는다)로 돈다. herdr는 부르지 않는다. git이 없으면 건너뛴다.
값 · 경로는 모두 가짜. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import unittest
from datetime import datetime, timezone

from test_cleanup_scan import NOW, TmpCase, real
from test_support import FakeGh, git, make_repo

import seat

PREFIXES = ["claude-harness"]
MERGED_ARGS = ["pr", "list", "--state", "merged", "--limit", "10", "--json", "number,title,mergedAt"]
RELEASE_API = ["api", "repos/{owner}/{repo}/commits?path=plugins/claude-harness/.claude-plugin/plugin.json&per_page=1"]
COMMITS_API = ["api", "repos/{owner}/{repo}/commits?per_page=100"]


def local_iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch).astimezone().isoformat()


def utc_z(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Given_빈_값과_경계(unittest.TestCase):
    def test_기록이_없으면_최근_일이_비고_sha가_목록에_없으면_None이다(self):
        self.assertEqual(seat.recent_lines([], [], [], PREFIXES), [])
        self.assertIsNone(seat.count_newer([], "a1"))
        self.assertIsNone(seat.count_newer(["a1", "b2"], None))
        self.assertIsNone(seat.count_newer(["a1b2c3"], "a1"), "앞부분 일치는 같은 sha가 아니다")
        self.assertEqual(seat.count_newer(["c3", "b2", "a1"], "a1"), 2)
        self.assertEqual(seat.count_newer(["a1"], "a1"), 0)


def chain(rows):
    """[(sha, [부모 …]), …] → gh api 커밋 목록 꼴."""
    return [{"sha": s, "parents": [{"sha": p} for p in ps]} for s, ps in rows]


# main 머지 커밋 M이 브랜치 커밋 b1~b3을 데려왔다. 날짜 순 목록은 7줄이지만 first-parent로는 M → c2 → c1 → r1
MERGED = chain([("M", ["c2", "b3"]), ("b3", ["b2"]), ("b2", ["b1"]), ("b1", ["c2"]), ("c2", ["c1"]), ("c1", ["r1"]),
                ("r1", ["c0"])])


class Given_비정상_입력(unittest.TestCase):
    def test_first_parent_길이_끊기거나_꼴이_틀리면_None이다(self):
        """seat-panel step 13: 하네스 릴리스 대기는 first-parent 걸음 수."""
        self.assertIsNone(seat.count_first_parent(MERGED, None))
        self.assertIsNone(seat.count_first_parent([], "r1"))
        self.assertIsNone(seat.count_first_parent(MERGED, "없는-sha"), "목록 밖으로 나가면 모름")
        self.assertIsNone(seat.count_first_parent(MERGED, "b2"), "브랜치 커밋은 first-parent 길에 없다")
        self.assertEqual(seat.count_first_parent(MERGED, "M"), 0)
        self.assertEqual(seat.count_first_parent(MERGED, "r1"), 3)
        for bad in ([{"sha": "M"}], [{"sha": "M", "parents": "c2"}], [{"sha": "M", "parents": [{}]}], ["M"],
                    [{"sha": "M", "parents": [{"sha": "M"}]}]):
            with self.subTest(bad=bad):
                self.assertIsNone(seat.count_first_parent(bad, "r1"))

    def test_깨진_기록_줄은_건너뛴다(self):
        t = NOW
        wakes = [{"kind": "delivered"},                                         # 시각 · entries 없음
                 {"kind": "delivered", "at": "시각 아님", "entries": []},
                 {"kind": "delivered", "at": local_iso(t), "entries": "x"},
                 {"kind": "deferred", "at": local_iso(t), "entries": [{"name": "claude-harness-lrn-verify",
                                                                        "state": "idle", "minutes": 15}]},
                 {"kind": "delivered", "at": local_iso(t + 1),
                  "entries": [{"name": "claude-harness-lrn-verify", "state": "idle", "minutes": 15}]}]
        ledger = [{"kind": "start", "name": "conductor-seat", "role": "conductor", "track": None,
                   "started_at": local_iso(t)},
                  {"kind": "close", "name": "claude-harness-lrn-impl", "elapsed_s": 60},  # closed_at 없음
                  {"kind": "start", "name": "claude-harness-lrn-impl", "track": "claude-harness-lrn",
                   "role": "impl"}]                                              # started_at 없음
        merged = [{"repo": "claude-harness", "number": 1, "title": "시각 없음"}]
        got = seat.recent_lines(wakes, ledger, merged, PREFIXES)
        self.assertEqual(got, [{"at": t + 1, "text": "깨움 lrn 검증 idle 15분"}])


class Given_실패_경로(TmpCase):
    def test_gh가_실패하면_지난_값을_두고_ok_거짓이다(self):
        harness = make_repo(self.tmp, "claude-harness")
        gh = FakeGh(self.tmp)
        self.env(gh.env())
        prev = {"ok": True, "last_ok": 100.0, "candidates": [],
                "merged": [{"repo": "claude-harness", "number": 1, "title": "전", "merged_at": 90.0}],
                "harness": {"unreleased": 3}, "dotfiles": {"behind": 1}, "vault": {"ahead": 2}}
        gh.set_mode("fail")
        r = seat.gh_scan({"seat": real(self.tmp / "seat"), "repos": [real(harness)], "vault": None}, prev, NOW)
        self.assertIs(r["ok"], False)
        for k in ("last_ok", "candidates", "merged", "harness", "dotfiles", "vault"):
            self.assertEqual(r[k], prev[k], k)
        empty = seat.gh_scan({"seat": real(self.tmp / "seat"), "repos": [real(harness)], "vault": None}, None, NOW)
        self.assertEqual((empty["merged"], empty["candidates"]), ([], []))
        self.assertNotIn("prs", empty, "열린 PR 목록은 없다")


class Given_상태가_바뀐_뒤(TmpCase):
    def test_머지_목록_하네스_릴리스_dotfiles_볼트를_읽는다(self):
        harness = make_repo(self.tmp, "claude-harness")
        dotfiles = make_repo(self.tmp, "claude-dotfiles")
        demo = make_repo(self.tmp, "demo")
        upstream = make_repo(self.tmp, "vault-up")
        git(self.tmp, "clone", "-q", str(upstream), str(self.tmp / "vault"))
        vault = self.tmp / "vault"
        for i in range(3):
            (vault / f"n{i}.md").write_text("x\n")
            git(vault, "add", f"n{i}.md")
            git(vault, "commit", "-q", "-m", f"n{i}")
        gh = FakeGh(self.tmp)
        gh.answer_merged_list("claude-harness", [
            {"number": 186, "title": "정리 줄", "mergedAt": utc_z(NOW - 3600)},
            {"number": 185, "title": "전 줄", "mergedAt": utc_z(NOW - 7200)}])
        gh.answer_merged_list("demo", [{"number": 7, "title": "데모 PR", "mergedAt": utc_z(NOW - 60)}])
        gh.answer_release("claude-harness", "r1")
        gh.answer_commits("claude-harness", ["c4", "c3", "c2", "c1", "r1", "c0"])
        head = git(dotfiles, "rev-parse", "HEAD")
        gh.answer_commits("claude-dotfiles", ["n2", "n1", head, "o1"])
        self.env(gh.env())
        conf = {"seat": real(self.tmp / "seat"), "repos": [real(harness), real(dotfiles), real(demo)],
                "vault": real(vault)}
        r = seat.gh_scan(conf, None, NOW)
        self.assertIs(r["ok"], True)
        self.assertEqual(r["merged"], [
            {"repo": "demo", "number": 7, "title": "데모 PR", "merged_at": NOW - 60},
            {"repo": "claude-harness", "number": 186, "title": "정리 줄", "merged_at": NOW - 3600},
            {"repo": "claude-harness", "number": 185, "title": "전 줄", "merged_at": NOW - 7200}])
        self.assertEqual(r["harness"], {"unreleased": 4})
        self.assertEqual(r["dotfiles"], {"behind": 2})
        self.assertEqual(r["vault"], {"ahead": 3})
        calls = gh.calls()
        self.assertFalse([c for c in calls if "--state" in c["args"] and "open" in c["args"]], "열린 PR 목록은 안 묻는다")
        self.assertEqual(sorted(real(c["cwd"]) for c in calls if c["args"] == MERGED_ARGS),
                         sorted(real(p) for p in (harness, dotfiles, demo)))
        self.assertEqual([real(c["cwd"]) for c in calls if c["args"] == RELEASE_API], [real(harness)])
        self.assertEqual(sorted(real(c["cwd"]) for c in calls if c["args"] == COMMITS_API),
                         sorted([real(harness), real(dotfiles)]))
        bare = seat.gh_scan({"seat": real(self.tmp / "seat"), "repos": [real(demo)], "vault": None}, None, NOW)
        self.assertEqual((bare["harness"], bare["dotfiles"], bare["vault"]),
                         ({"unreleased": None}, {"behind": None}, {"ahead": None}),
                         "하네스 · dotfiles 레포 · 볼트가 없으면 None")
        gh.answer_release("claude-harness", "없는-sha")
        lost = seat.gh_scan(conf, None, NOW)
        self.assertEqual(lost["harness"], {"unreleased": None}, "릴리스 커밋이 목록 100개 밖이면 모름")

    def test_릴리스_대기는_머지_커밋_PR을_하나로_센다(self):
        """seat-panel step 13: 커밋 31 · PR 5였던 실측(머지 커밋 PR 하나가 커밋 26개). 글은 「릴리스 대기 PR」."""
        harness = make_repo(self.tmp, "claude-harness")
        gh = FakeGh(self.tmp)
        gh.answer_release("claude-harness", "r1")
        gh.answer_commits("claude-harness", ["M", "b3", "b2", "b1", "c2", "c1", "r1", "c0"],
                          parents={"M": ["c2", "b3"], "b1": ["c2"]})
        self.env(gh.env())
        r = seat.gh_scan({"seat": real(self.tmp / "seat"), "repos": [real(harness)], "vault": None}, None, NOW)
        self.assertEqual(r["harness"], {"unreleased": 3})
        self.assertEqual([c["args"] for c in gh.calls() if c["args"][0] == "api"], [RELEASE_API, COMMITS_API],
                         "gh 호출은 그대로")

    def test_최근_일은_깨움_시작_닫힘_머지를_시각_순_마지막_6개로_낸다(self):
        t = NOW
        wakes = [{"kind": "delivered", "at": local_iso(t + 10), "reason": "",
                  "entries": [{"name": "claude-harness-lrn-verify", "state": "idle", "minutes": 15},
                              {"name": "claude-harness-lrn-impl", "state": "idle", "minutes": 16}]},
                 {"kind": "delivered", "at": local_iso(t + 50), "wake": "cleanup", "repo": "claude-harness",
                  "path": "/tmp/x/claude-harness-old", "reason": ""}]
        ledger = [{"kind": "start", "name": "claude-harness-tut-verify", "track": "claude-harness-tut",
                   "role": "verify", "session_id": "s1", "started_at": local_iso(t)},
                  {"kind": "start", "name": "claude-harness-lrn-impl", "track": "claude-harness-lrn",
                   "role": "impl", "session_id": "s2", "started_at": local_iso(t + 20)},
                  {"kind": "close", "name": "claude-harness-lrn-impl", "session_id": "s2", "elapsed_s": 3900,
                   "output_tokens": 1, "closed_at": local_iso(t + 40)}]
        merged = [{"repo": "claude-harness", "number": 186, "title": "정리 줄", "merged_at": t + 30},
                  {"repo": "demo", "number": 7, "title": "데모 PR", "merged_at": t - 100}]
        got = seat.recent_lines(wakes, ledger, merged, PREFIXES)
        self.assertEqual(got, [
            {"at": t + 10, "text": "깨움 lrn 검증 idle 15분"},
            {"at": t + 10, "text": "깨움 lrn 구현 idle 16분"},
            {"at": t + 20, "text": "시작 lrn 구현"},
            {"at": t + 30, "text": "머지 claude-harness#186 정리 줄"},
            {"at": t + 40, "text": "닫힘 lrn 구현 1시간 5분"},
            {"at": t + 50, "text": "정리 깨움 claude-harness claude-harness-old"}])
        self.assertEqual(len(seat.recent_lines(wakes, ledger, merged, PREFIXES, n=3)), 3)


class 설치본_읽기(TmpCase):
    def test_설치본은_플러그인_목록의_첫_항목_버전이다(self):
        path = self.tmp / "installed_plugins.json"
        self.env({"SEAT_PLUGINS_JSON": str(path)})
        self.assertIsNone(seat.harness_installed())
        path.write_text("{깨짐", encoding="utf-8")
        self.assertIsNone(seat.harness_installed())
        path.write_text(json.dumps({"plugins": {"claude-harness@jtwjs-plugins": [{"version": "0.57.0",
                                                                                  "gitCommitSha": "x"}]}}),
                        encoding="utf-8")
        self.assertEqual(seat.harness_installed(), "0.57.0")
        path.write_text(json.dumps({"plugins": {"other@x": [{"version": "1"}]}}), encoding="utf-8")
        self.assertIsNone(seat.harness_installed())


if __name__ == "__main__":
    unittest.main()
