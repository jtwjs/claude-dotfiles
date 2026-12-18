"""pbd — 상태판 맨 위 전체 진행 칸: 지휘 진행판 「지금 하는 묶음」 표 읽기와 그리기.

고정 입력은 지휘 진행판(2026-12-18 저녁) 사본이다. 사람 이름은 「사용자」로 바꾸고, 긴 칸 글은 줄였다.
상태 칸 첫 글자와 순서 칸 값은 원본 그대로다.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import unittest
from unittest import mock

import seat

PROGRESS_MD = """# 지휘 진행판

> 지휘가 손으로 갱신한다.

## 다시 연 지휘가 먼저 볼 것 (12-18 저녁)

1. 세션 이름은 `conductor-seat`여야 한다
2. ✅ PR 머지

## 지금 하는 묶음 — 작업 환경 재구축 (볼트 설계 문서 「작업 환경 재구축 설계」 정리 순서)

| 순서 | 할 일(볼트 노트 제목) | 상태 | 다음 수 |
|---|---|---|---|
| 0 | 하네스 · stack-kits의 거짓이 된 문장과 빈 목록 경로를 고친다 | ✅ 머지, worktree 정리 · 올림 대기 | 후속: 덧붙임 |
| 1a | 레포 폴더를 ~repos로 옮기고 Orca 의존을 걷는다 — 사는 곳 목록 | ✅ 보고서, 사용자 확인 | — |
| 1b | 같은 노트 — 옮기기 | ✅ 사용자가 RUNBOOK 실행 | 사용자가 RUNBOOK 실행 |
| 1c | 같은 노트 — 옛 경로 0 증거 | 🟡 애프터 잼. 남음: 메모리 7 | 볼트 세션이 없음 |
| 1d | 같은 노트 — 레포 쪽 고칠 곳 | 🟡 dotfiles ✅ 머지 · 하네스 ✅ 머지. 트랙 둘 엶 | 트랙 보고 · 머지 받기 |
| D17 | 지휘 진행판을 두고 끊는 규칙과 메모리 정리로 지휘 세션을 가볍게 한다 | 🟡 이 판(손으로) ✅ | 옮긴 뒤: 진행판 스크립트 트랙 |
| 2~7 | 정리 순서 2 이후(합치기 · 루트 정리 · docs · 규칙 · 스킬 · README · 관측 도구) | 🧊 | 1c 뒤 차례로, 각각 sdd |

## 옮긴 뒤 새 지휘 세션이 할 일 (1b RUNBOOK 다음)

| 순서 | 할 일 | 상태 | 다음 수 |
|---|---|---|---|
| 9 | 이 표는 읽지 않는다 | 🔴 | — |
"""

BOARD_MODEL = {
    "at": None, "conductor": {"name": "conductor-seat", "state": "idle"},
    "wakes": {"today": 0, "idle": 0, "unknown": 0}, "output_today": None, "warnings": [],
    "repo_prefixes": [], "tracks": [], "cleanup": None,
}

_SGR = re.compile(r"\x1b\[[0-9;]*m")


def _cells(p):
    return " ".join(c["mark"] + c["label"] + (f"({c['sub'][0]}/{c['sub'][1]})" if c["sub"] else "")
                    for c in p["cells"])


class ParseProgress(unittest.TestCase):
    def test_current_board_copy(self):
        p = seat.parse_progress(PROGRESS_MD)
        self.assertEqual(p["title"], "작업 환경 재구축")
        self.assertEqual((p["done"], p["total"]), (1, 8))
        self.assertEqual(_cells(p), "✅0 🟡1(2/4) 🟡D17 🧊2 🧊3 🧊4 🧊5 🧊6 🧊7")

    def test_model_is_json(self):
        p = seat.parse_progress(PROGRESS_MD)
        self.assertEqual(json.loads(json.dumps(p, ensure_ascii=False)), p)

    def test_group_all_done_counts_once(self):
        md = PROGRESS_MD.replace("| 🟡 애프터", "| ✅ 애프터").replace("| 🟡 dotfiles", "| ✅ dotfiles")
        p = seat.parse_progress(md)
        self.assertEqual((p["done"], p["total"]), (2, 8))
        self.assertIn("✅1(4/4)", _cells(p))

    def test_group_with_blocked_is_red(self):
        p = seat.parse_progress(PROGRESS_MD.replace("| 🟡 애프터", "| 🔴 애프터"))
        self.assertIn("🔴1(2/4)", _cells(p))

    def test_range_shares_status(self):
        p = seat.parse_progress(PROGRESS_MD.replace("| 🧊 |", "| ⬜ |"))
        self.assertTrue(_cells(p).endswith("⬜2 ⬜3 ⬜4 ⬜5 ⬜6 ⬜7"))

    def test_unknown_status_is_question(self):
        p = seat.parse_progress(PROGRESS_MD.replace("| 🧊 |", "| 얼림 |"))
        self.assertTrue(_cells(p).endswith("❔7"))

    def test_pipe_inside_cell_does_not_shift_columns(self):
        md = (PROGRESS_MD.replace("| 하네스 · stack-kits의", "| 하네스 \\| stack-kits의")
              .replace("| 같은 노트 — 옮기기 |", "| 같은 노트 `a | tail` 옮기기 |"))
        p = seat.parse_progress(md)
        self.assertEqual((p["done"], p["total"]), (1, 8))
        self.assertEqual(_cells(p), "✅0 🟡1(2/4) 🟡D17 🧊2 🧊3 🧊4 🧊5 🧊6 🧊7")

    def test_huge_range_is_one_cell(self):
        p = seat.parse_progress(PROGRESS_MD.replace("| 2~7 |", "| 2~3000000 |"))
        self.assertTrue(_cells(p).endswith("🟡D17 🧊2~3000000"), _cells(p))
        self.assertEqual(p["total"], 2)

    def test_broken_inputs_are_none(self):
        no_head = PROGRESS_MD.replace("## 지금 하는 묶음 — ", "## 묶음 ")
        no_table = PROGRESS_MD.split("| 순서 |")[0]
        bad_cols = PROGRESS_MD.replace("| 순서 | 할 일(볼트 노트 제목) | 상태 |", "| 번호 | 할 일 | 형편 |", 1)
        for text in ("", None, "아무 글", no_head, no_table, bad_cols, b"\xff".decode("latin-1")):
            self.assertIsNone(seat.parse_progress(text), repr(text)[:40])


class ReadProgressFile(unittest.TestCase):
    def test_reads_seat_docs_progress(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "docs"))
            with open(os.path.join(d, "docs", "progress.md"), "w", encoding="utf-8") as f:
                f.write(PROGRESS_MD)
            self.assertEqual(seat.conductor_progress({"seat": d})["total"], 8)

    def test_missing_file_or_conf_is_none(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(seat.conductor_progress({"seat": d}))
        self.assertIsNone(seat.conductor_progress(None))
        self.assertIsNone(seat.conductor_progress({"seat": None}))

    def test_parse_error_is_none(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "docs"))
            with open(os.path.join(d, "docs", "progress.md"), "w", encoding="utf-8") as f:
                f.write(PROGRESS_MD)
            with mock.patch.object(seat, "parse_progress", side_effect=RuntimeError("x")):
                self.assertIsNone(seat.conductor_progress({"seat": d}))


class RenderProgress(unittest.TestCase):
    def test_lines_shape(self):
        lines = seat.progress_lines(seat.parse_progress(PROGRESS_MD), 80)
        self.assertEqual(lines, ["작업 환경 재구축 ▓░░░░░░░ 1/8",
                                 "✅0 🟡1(2/4) 🟡D17 🧊2 🧊3 🧊4 🧊5 🧊6 🧊7"])

    def test_within_60_columns(self):
        p = seat.parse_progress(PROGRESS_MD.replace("작업 환경 재구축 (", "아주 " * 40 + "(")
                                .replace("| 2~7 |", "| 2~30 |"))
        for width in (80, 60, 40, 20):
            lines = seat.progress_lines(p, width)
            self.assertGreater(len(lines), 2)
            for l in lines:
                self.assertLessEqual(seat.display_width(l), min(width, 60), l)
            self.assertTrue(lines[0].endswith(f"1/{p['total']}"), lines[0])

    def test_board_top_has_band(self):
        model = dict(BOARD_MODEL, progress=seat.parse_progress(PROGRESS_MD))
        lines = _SGR.sub("", seat.render_board(model, 80)).split("\n")
        self.assertEqual(lines[0], "작업 환경 재구축 ▓░░░░░░░ 1/8")
        self.assertEqual(lines[1], "✅0 🟡1(2/4) 🟡D17 🧊2 🧊3 🧊4 🧊5 🧊6 🧊7")
        self.assertEqual(lines[2], "")
        self.assertTrue(lines[3].startswith("지휘 쉼"))

    def test_board_without_progress_is_unchanged(self):
        base = seat.render_board(dict(BOARD_MODEL), 80)
        self.assertEqual(seat.render_board(dict(BOARD_MODEL, progress=None), 80), base)
        self.assertTrue(base.startswith("\x1b[1m지휘"))

    def test_outside_text_control_chars_removed(self):
        p = seat.parse_progress(PROGRESS_MD.replace("작업 환경", "작업\x1b[31m\u009b환경"))
        line = seat.progress_lines(p, 80)[0]
        self.assertNotIn("\x1b", line)
        self.assertNotIn("\u009b", line)


if __name__ == "__main__":
    unittest.main()
