"""PR 직전 전체 test의 herdr 통합 테스트 고르기(step_tests.pick_herdr).

바뀐 파일 목록만 받는 순수 함수라 git · herdr 없이 돈다.
"""
from __future__ import annotations

import unittest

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


if __name__ == "__main__":
    unittest.main()
