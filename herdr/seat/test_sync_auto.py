"""`launchd/sync-auto.sh`(dotfiles main이 바뀌면 이 맥이 스스로 받기)와 launchd plist 틀.

실제 ~/Library/LaunchAgents · ~/.claude를 건드리지 않는다. 가짜 HOME에서 돈다.
- 원격: 임시 bare 레포. 이 맥의 레포: 그 clone(main). 원격을 앞서게 하려면 다른 clone에서 push한다
- sync.sh: 가짜. 불린 인자를 기록하고, 시나리오 파일대로 글을 찍고 종료 코드를 낸다
- 알림: 가짜 osascript. 받은 인자를 기록한다
파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
AUTO = REPO / "launchd" / "sync-auto.sh"
PLIST = REPO / "launchd" / "local.claude-dotfiles.sync.plist"
BASH = shutil.which("bash") or "/bin/bash"
GIT = shutil.which("git") or "/usr/bin/git"

FAKE_SYNC = """#!/usr/bin/env bash
here="$(cd "$(dirname "$0")" && pwd)"
echo "$*" >> "$HOME/sync-called"
cat "$HOME/sync-says" 2>/dev/null || true
exit "$(cat "$HOME/sync-rc" 2>/dev/null || echo 0)"
"""
FAKE_OSASCRIPT = """#!/bin/sh
for a in "$@"; do printf '%s\\n' "$a"; done >> "$HOME/notified"
printf -- '---\\n' >> "$HOME/notified"
"""

EXPORT_STOP = "✋ 이 맥의 변경이 레포에 반영됐습니다. git diff 로 확인 → commit·push 후 다시 ./sync.sh"
PULL_FAIL = "✋ pull 실패. 충돌을 해결한 뒤 다시 실행하세요"
SECRET_HIT = "✋ 비밀값 또는 회사 식별자로 보이는 문자열이 있습니다. 위 파일을 확인한 뒤 다시 실행하세요"


class 가짜_원격과_맥(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sync-auto-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.home = self.tmp / "home"
        self.bin = self.tmp / "bin"
        self.origin = self.tmp / "origin.git"
        self.repo = self.tmp / "repo"
        self.other = self.tmp / "other"
        for d in (self.home, self.bin):
            d.mkdir()
        osa = self.bin / "osascript"
        osa.write_text(FAKE_OSASCRIPT)
        osa.chmod(0o755)
        path_dirs = [str(self.bin), str(Path(GIT).parent), str(Path(sys.executable).parent), "/usr/bin", "/bin"]
        self.env = {"HOME": str(self.home), "PATH": ":".join(path_dirs), "LANG": "C.UTF-8",
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
                    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
        self.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.git(self.tmp, "clone", "-q", str(self.origin), str(self.repo))
        (self.repo / "launchd").mkdir()
        shutil.copy(AUTO, self.repo / "launchd" / "sync-auto.sh")
        (self.repo / "sync.sh").write_text(FAKE_SYNC)
        (self.repo / "sync.sh").chmod(0o755)
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "init")
        self.git(self.repo, "push", "-q", "-u", "origin", "main")
        self.git(self.tmp, "clone", "-q", str(self.origin), str(self.other))

    def git(self, cwd: Path, *args: str) -> str:
        r = subprocess.run([GIT, *args], cwd=str(cwd), env=self.env, check=True,
                           capture_output=True, text=True, timeout=30)
        return r.stdout

    def push_remote_change(self, name: str = "new.txt") -> None:
        (self.other / name).write_text("x\n")
        self.git(self.other, "add", "-A")
        self.git(self.other, "commit", "-q", "-m", "remote change")
        self.git(self.other, "push", "-q", "origin", "main")

    def sync_will(self, says: str, rc: int) -> None:
        (self.home / "sync-says").write_text(says + "\n")
        (self.home / "sync-rc").write_text(f"{rc}\n")

    def run_auto(self) -> subprocess.CompletedProcess:
        return subprocess.run([BASH, str(self.repo / "launchd" / "sync-auto.sh")], env=self.env,
                              cwd=str(self.home), stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=60, start_new_session=True)

    def called(self):
        p = self.home / "sync-called"
        return p.read_text().splitlines() if p.exists() else []

    def notifications(self):
        p = self.home / "notified"
        return [n for n in p.read_text().split("---\n") if n.strip()] if p.exists() else []

    def log(self) -> str:
        p = self.home / "Library" / "Logs" / "claude-dotfiles-sync.log"
        return p.read_text() if p.exists() else ""


class 원격이_앞설_때만_받는다(가짜_원격과_맥):
    def test_원격이_같으면_아무것도_하지_않는다(self):
        r = self.run_auto()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.called(), [])
        self.assertEqual(self.notifications(), [])
        self.assertEqual(self.log(), "")

    def test_이_맥이_원격보다_앞서_있으면_아무것도_하지_않는다(self):
        (self.repo / "local.txt").write_text("y\n")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "local only")
        r = self.run_auto()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.called(), [])
        self.assertEqual(self.notifications(), [])

    def test_원격이_앞서면_sync를_yes로_부르고_성공이면_알리지_않는다(self):
        self.push_remote_change()
        self.sync_will("✅ 완료 (백업: x)", 0)
        r = self.run_auto()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.called(), ["--yes"])
        self.assertEqual(self.notifications(), [])
        self.assertIn("✅ 완료", self.log())

    def test_main이_아닌_브랜치면_받지_않고_알린다(self):
        self.git(self.repo, "checkout", "-q", "-b", "work")
        self.push_remote_change()
        r = self.run_auto()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.called(), [])
        self.assertEqual(len(self.notifications()), 1)
        self.assertIn("main", self.notifications()[0])

    def test_레포에_커밋_안_된_수정이_있으면_받지_않고_알린다(self):
        # sync.sh export가 레포의 커밋 안 된 수정을 덮어 말없이 지우는 것을 막는다(리뷰 🔴)
        (self.repo / "sync.sh").write_text(FAKE_SYNC + "# 고치는 중\n")
        self.push_remote_change()
        r = self.run_auto()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.called(), [])
        n = self.notifications()
        self.assertEqual(len(n), 1, n)
        self.assertIn("커밋 안 된", n[0])
        self.assertIn("고치는 중", (self.repo / "sync.sh").read_text())

    def test_무시되는_파일만_있으면_받는다(self):
        (self.repo / ".pending").mkdir()
        (self.repo / ".gitignore").write_text(".pending/\n")
        self.git(self.repo, "add", ".gitignore")
        self.git(self.repo, "commit", "-q", "-m", "ignore")
        self.git(self.repo, "push", "-q", "origin", "main")
        self.git(self.other, "pull", "-q")
        self.push_remote_change()
        self.assertEqual(self.run_auto().returncode, 0)
        self.assertEqual(self.called(), ["--yes"])

    def test_원격에_닿지_못하면_알리지_않고_기록만_남긴다(self):
        shutil.rmtree(str(self.origin))
        r = self.run_auto()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.called(), [])
        self.assertEqual(self.notifications(), [])
        self.assertIn("fetch", self.log())


class 실패하면_알린다(가짜_원격과_맥):
    def fail_with(self, says: str):
        self.push_remote_change()
        self.sync_will("앞줄\n" + says, 1)
        r = self.run_auto()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(self.called(), ["--yes"])
        n = self.notifications()
        self.assertEqual(len(n), 1, n)
        self.assertIn(says, self.log())
        return n[0]

    def test_내보내기_멈춤이면_알린다(self):
        self.assertIn("내보내기 멈춤", self.fail_with(EXPORT_STOP))

    def test_pull_실패면_알린다(self):
        self.assertIn("pull 실패", self.fail_with(PULL_FAIL))

    def test_비밀값_검사에_걸리면_알린다(self):
        self.assertIn("비밀값 검사", self.fail_with(SECRET_HIT))

    def test_그_밖의_실패도_알린다(self):
        self.assertIn("sync.sh 실패", self.fail_with("✋ __HOME__ 자리표시가 남았습니다"))

    def test_알림_글은_osascript_인자로_넘겨_스크립트로_읽히지_않는다(self):
        body = self.fail_with('✋ "; do shell script "touch /tmp/x" --')
        self.assertIn('do shell script "touch /tmp/x"', body)   # 글 그대로 인자로 왔다

    def test_같은_실패가_되풀이되면_한_번만_알린다(self):
        self.fail_with(EXPORT_STOP)
        r = self.run_auto()
        self.assertEqual(r.returncode, 1)
        self.assertEqual(len(self.notifications()), 1)

    def test_다른_sync가_돌고_있으면_건너뜀으로_적고_받기_끝으로_적지_않는다(self):
        self.push_remote_change()
        self.sync_will("ℹ️  다른 sync.sh가 돌고 있어 끝냅니다(pid 1)", 75)
        r = self.run_auto()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.notifications(), [])
        self.assertIn("건너뜀", self.log())
        self.assertNotIn("받기 끝", self.log())

    def test_바쁨은_지난_실패_기억을_지우지_않는다(self):
        self.fail_with(EXPORT_STOP)
        self.sync_will("ℹ️  다른 sync.sh가 돌고 있어 끝냅니다", 75)
        self.run_auto()
        self.sync_will(EXPORT_STOP, 1)
        self.run_auto()
        self.assertEqual(len(self.notifications()), 1)

    def test_성공한_뒤_다시_실패하면_다시_알린다(self):
        self.fail_with(EXPORT_STOP)
        self.sync_will("✅ 완료", 0)
        self.assertEqual(self.run_auto().returncode, 0)
        self.sync_will(EXPORT_STOP, 1)
        self.assertEqual(self.run_auto().returncode, 1)
        self.assertEqual(len(self.notifications()), 2)


class plist_틀(unittest.TestCase):
    def test_plist가_읽히고_자동_실행_스크립트를_부른다(self):
        with PLIST.open("rb") as f:
            p = plistlib.load(f)
        self.assertEqual(p["Label"], "local.claude-dotfiles.sync")
        self.assertEqual(p["ProgramArguments"], ["/bin/bash", "__REPO__/launchd/sync-auto.sh"])
        self.assertIsInstance(p["StartInterval"], int)
        self.assertTrue(p["RunAtLoad"])

    def test_plist에_홈_절대_경로가_없다(self):
        self.assertNotIn("/Users/", PLIST.read_text())


if __name__ == "__main__":
    unittest.main()
