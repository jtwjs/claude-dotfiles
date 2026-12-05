"""Step 1 — 레포의 herdr · Ghostty 설정 파일 내용 (AC-1 설정 부분 · AC-2).

파이썬 3.9에서도 돈다(tomllib 없이 이 테스트가 쓰는 꼴만 읽는다).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HERDR_CONFIG = REPO / "herdr" / "config.toml"
GHOSTTY_CONFIG = REPO / "ghostty" / "config.ghostty"


def read_toml_flat(path: Path) -> dict:
    """{"": {최상위 키}, "ui.toast": {...}} — `[표]`와 `키 = 값`(true · false · 정수 · "글")만 읽는다."""
    tables = {"": {}}
    current = ""
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = re.fullmatch(r"\[([A-Za-z0-9_.\-]+)\]\s*(#.*)?", line)
        if m:
            current = m.group(1)
            tables.setdefault(current, {})
            continue
        m = re.fullmatch(r'([A-Za-z0-9_\-]+)\s*=\s*("[^"]*"|true|false|-?\d+)\s*(#.*)?', line)
        if not m and re.fullmatch(r"[A-Za-z0-9_\-]+\s*=\s*\[.*\]\s*(#.*)?", line):
            continue  # 배열 · 인라인 표 줄(tab_bar_right · rows)은 table_lines로 따로 본다
        if not m:
            raise AssertionError(f"이 테스트가 읽지 못하는 줄: {raw!r}")
        key, value = m.group(1), m.group(2)
        if value in ("true", "false"):
            parsed = value == "true"
        elif value.startswith('"'):
            parsed = value[1:-1]
        else:
            parsed = int(value)
        tables[current][key] = parsed
    return tables


def table_lines(path: Path, table: str) -> list:
    """`[table]` 아래 줄들(다음 `[...]` 전까지, 주석 · 빈 줄 뺌). 배열 · 인라인 표는 이 글에서 직접 본다."""
    out, inside = [], False
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if re.fullmatch(r"\[[^\]]+\]\s*(#.*)?", line):
            inside = line.split("]")[0][1:] == table
            continue
        if inside and line and not line.startswith("#"):
            out.append(line)
    return out


def tab_bar_command(path: Path) -> str:
    line = next((l for l in table_lines(path, "ui") if l.startswith("tab_bar_right")), "")
    m = re.search(r'type\s*=\s*"command"\s*,\s*command\s*=\s*"((?:[^"\\]|\\.)*)"', line)
    return m.group(1).encode().decode("unicode_escape") if m else ""


class Given_레포의_herdr_설정(unittest.TestCase):
    def test_herdr_설정에_onboarding_false가_최상위에_있다(self):
        tables = read_toml_flat(HERDR_CONFIG)
        self.assertIs(tables[""].get("onboarding"), False)

    def test_자체_알림과_소리는_여전히_꺼져_있다(self):
        tables = read_toml_flat(HERDR_CONFIG)
        self.assertEqual(tables.get("ui.toast", {}).get("delivery"), "off")
        self.assertIs(tables.get("ui.sound", {}).get("enabled"), False)

    def test_상태_기호는_symbols다(self):
        self.assertEqual(read_toml_flat(HERDR_CONFIG).get("ui", {}).get("status_indicators"), "symbols")

    def test_테마는_terminal이다(self):
        self.assertEqual(read_toml_flat(HERDR_CONFIG).get("theme", {}).get("name"), "terminal")

    def test_칸_테두리에_에이전트_이름을_보인다(self):
        self.assertIs(read_toml_flat(HERDR_CONFIG).get("ui", {}).get("show_agent_labels_on_pane_borders"), True)

    def test_사이드바_rows에_step과_waiting이_있다(self):
        line = next((l for l in table_lines(HERDR_CONFIG, "ui.sidebar.agents") if l.startswith("rows")), "")
        # 단계는 둘째 줄: 첫 줄에 이름과 같이 두면 기본 폭 26칸에서 잘린다(앞 PR 사람 확인, step 16)
        self.assertEqual(re.sub(r"\s+", "", line), 'rows=[["state_icon","agent"],["$step"],["$waiting"]]', line)

    def test_탭_줄_오른쪽에_seat_bar_command_항목이_있다(self):
        line = next((l for l in table_lines(HERDR_CONFIG, "ui") if l.startswith("tab_bar_right")), "")
        self.assertRegex(line, r"interval_seconds\s*=\s*5\b", line)
        self.assertRegex(line, r"timeout_seconds\s*=\s*2\b", line)
        command = tab_bar_command(HERDR_CONFIG)
        self.assertRegex(command, r"seat/seat\.py\W+bar\b", line)

    def test_탭_줄_명령을_셸로_돌리면_bar_한_줄이_나온다(self):
        """머지 뒤 sync.sh가 까는 자리(~/.config/herdr/seat/seat.py)에 seat.py를 두고 명령 글을 셸로 돌린다."""
        command = tab_bar_command(HERDR_CONFIG)
        self.assertTrue(command, "tab_bar_right command가 없다")
        home = Path(tempfile.mkdtemp(prefix="seat-cfg-")).resolve()
        self.addCleanup(shutil.rmtree, str(home), True)
        seat_dir = home / ".config" / "herdr" / "seat"
        seat_dir.mkdir(parents=True)
        shutil.copy(REPO / "herdr" / "seat" / "seat.py", seat_dir / "seat.py")
        env = {"HOME": str(home), "PATH": f"{os.path.dirname(sys.executable)}:/usr/bin:/bin"}
        r = subprocess.run(["/bin/sh", "-c", command], env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "seat -"), r.stderr)

    def test_herdr_설정에_홈_절대_경로가_없다(self):
        text = HERDR_CONFIG.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"/Users/|/home/", text))

    def test_레포_herdr_설정이_config_check를_통과한다(self):
        """설정을 바꾼 뒤 herdr가 읽지 못하는 키 · 값이 들어가면 잡는다(구현 전에도 통과하는 지킴 테스트)."""
        herdr = shutil.which("herdr")
        if herdr is None:
            self.skipTest("herdr가 없다")
        xdg = Path(tempfile.mkdtemp(prefix="seat-xdg-")).resolve()
        self.addCleanup(shutil.rmtree, str(xdg), True)
        (xdg / "herdr").mkdir()
        shutil.copy(HERDR_CONFIG, xdg / "herdr" / "config.toml")
        env = {k: v for k, v in os.environ.items() if not k.startswith("HERDR_")}
        env["XDG_CONFIG_HOME"] = str(xdg)
        r = subprocess.run([herdr, "config", "check"], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class Given_레포의_Ghostty_설정(unittest.TestCase):
    def test_ghostty_설정은_정한_글꼴과_스타일_키만_가진다(self):
        """글꼴 두 줄(12-04) + 한글 D2Coding · 다크 테마 · 여백 · 제목 표시줄 · PC별 파일(2026-12-05 사용자 결정)."""
        lines = [l.strip() for l in GHOSTTY_CONFIG.read_text(encoding="utf-8").splitlines()]
        fonts = [l for l in lines if l.startswith("font-family")]
        self.assertEqual(fonts, ['font-family = "MesloLGS NF"', 'font-family = "D2Coding"'], "앞 글꼴에 없는 글자를 뒤 글꼴이 채운다")
        for line in ("font-size = 13", "theme = Catppuccin Mocha", "macos-titlebar-style = hidden",
                     "config-file = ?local.ghostty"):
            self.assertIn(line, lines)
        keys = [l.split("=", 1)[0].strip() for l in lines if l and not l.startswith("#")]
        self.assertEqual(sorted(keys), sorted(["font-family", "font-family", "font-size", "theme", "window-padding-x",
                                               "window-padding-balance", "macos-titlebar-style", "config-file"]),
                         "키 바인딩 등 정하지 않은 설정은 더하지 않는다")


class Given_두_설정_파일(unittest.TestCase):
    def test_설정_파일에_홈_절대_경로가_없다(self):
        for path in (HERDR_CONFIG, GHOSTTY_CONFIG):
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"/Users/|/home/", text), f"{path.name}에 홈 절대 경로")


if __name__ == "__main__":
    unittest.main()
