"""PR 직전 전체 test의 herdr 통합 테스트 고르기(step_tests.pick_herdr).

pick_herdr는 바뀐 파일 목록만 받아 git · herdr 없이 돈다. _changed_since_main은 임시 git 레포에서 돈다.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import step_tests
from step_tests import herdr_tests, pick_herdr

ALL = set(herdr_tests())


class PickHerdrTest(unittest.TestCase):
    def test_herdr_tests_are_the_five_files(self):
        self.assertEqual(ALL, {
            "test_board_cleanup_herdr.py", "test_board_herdr.py", "test_board_inbox_herdr.py",
            "test_question_drop_herdr.py", "test_up_track_herdr.py",
        })

    def test_seat_py_changed_runs_all_herdr_tests(self):
        self.assertEqual(pick_herdr(["herdr/seat/seat.py"]), ALL)

    def test_herdr_config_changed_runs_all_herdr_tests(self):
        self.assertEqual(pick_herdr(["herdr/config.toml"]), ALL)

    def test_support_changed_runs_all_herdr_tests(self):
        self.assertEqual(pick_herdr(["herdr/seat/test_support.py"]), ALL)

    def test_only_sync_sh_changed_runs_none(self):
        self.assertEqual(pick_herdr(["sync.sh"]), set())

    def test_known_unrelated_paths_run_none(self):
        changed = ["claude/CLAUDE.md", "agents/x/SKILL.md", "docs/retro/x.md", "README.md", "CLAUDE.md",
                   ".claude/harness.json", "herdr/seat/step_tests.py", "herdr/seat/test_bar.py", "zsh/x"]
        self.assertEqual(pick_herdr(changed), set())

    def test_nothing_changed_runs_none(self):
        self.assertEqual(pick_herdr([]), set())

    def test_ambiguous_file_runs_all_herdr_tests(self):
        for path in ["herdr/seat/helper.py", "herdr/new.toml", "newtop/x.sh", "herdr/seat/fake.c"]:
            with self.subTest(path=path):
                self.assertEqual(pick_herdr(["sync.sh", path]), ALL)

    def test_one_herdr_test_changed_runs_only_it(self):
        self.assertEqual(pick_herdr(["herdr/seat/test_up_track_herdr.py"]), {"test_up_track_herdr.py"})

    def test_imported_test_module_changed_runs_its_importers(self):
        # board_herdr의 BoardTest를 cleanup · inbox · question_drop이 물려받는다
        self.assertEqual(pick_herdr(["herdr/seat/test_board_herdr.py"]), {
            "test_board_herdr.py", "test_board_cleanup_herdr.py", "test_board_inbox_herdr.py",
            "test_question_drop_herdr.py",
        })
        # inbox_herdr가 test_inbox_read의 도우미를 쓴다
        self.assertEqual(pick_herdr(["herdr/seat/test_inbox_read.py"]), {"test_board_inbox_herdr.py"})

    def test_gone_seat_file_runs_all_herdr_tests(self):
        # 지워졌거나 옛 이름인 모듈은 지금 import 그래프에 없다. herdr 테스트가 import했을 수 있어 애매로 본다
        self.assertEqual(pick_herdr(["herdr/seat/test_gone_helper.py"]), ALL)


GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


class ChangedSinceMainTest(unittest.TestCase):
    """_changed_since_main: herdr/seat 안에서 불려도 레포 전체를 본다."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.seat = self.repo / "herdr" / "seat"
        self.seat.mkdir(parents=True)
        (self.seat / "test_mod.py").write_text("x = 1\n")
        (self.repo / "sync.sh").write_text("echo\n")
        self.git("init", "-q", "-b", "main")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "init")

    def git(self, *args):
        env = {**os.environ, **GIT_ENV}
        subprocess.run(["git", *args], cwd=str(self.repo), env=env, check=True, capture_output=True)

    def changed(self):
        return step_tests._changed_since_main(cwd=self.seat)

    def test_no_origin_main_is_none(self):
        self.assertIsNone(self.changed())

    def test_rename_reports_old_and_new_name(self):
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("mv", "herdr/seat/test_mod.py", "herdr/seat/test_mod2.py")
        self.git("commit", "-q", "-m", "mv")
        self.assertEqual(set(self.changed()), {"herdr/seat/test_mod.py", "herdr/seat/test_mod2.py"})

    def test_untracked_outside_seat_dir_is_seen(self):
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        (self.repo / "herdr" / "new.toml").write_text("")
        (self.repo / "sync.sh").write_text("echo 2\n")
        self.assertEqual(set(self.changed()), {"herdr/new.toml", "sync.sh"})


if __name__ == "__main__":
    unittest.main()
