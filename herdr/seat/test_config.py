"""Step 1 — 레포의 herdr · Ghostty 설정 파일 내용 (AC-1 설정 부분 · AC-2).

파이썬 3.9에서도 돈다(tomllib 없이 이 테스트가 쓰는 꼴만 읽는다).
"""
from __future__ import annotations

import re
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


class Given_레포의_herdr_설정(unittest.TestCase):
    def test_herdr_설정에_onboarding_false가_최상위에_있다(self):
        tables = read_toml_flat(HERDR_CONFIG)
        self.assertIs(tables[""].get("onboarding"), False)

    def test_herdr_설정은_자체_알림과_소리를_끈다(self):
        tables = read_toml_flat(HERDR_CONFIG)
        self.assertEqual(tables.get("ui.toast", {}).get("delivery"), "off")
        self.assertIs(tables.get("ui.sound", {}).get("enabled"), False)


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
