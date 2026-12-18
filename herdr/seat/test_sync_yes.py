"""`sync.sh --yes`(확인 건너뛰기)와 동시 실행 막기.

`sync.sh`를 통째로 가짜 HOME · 가짜 레포에서 돈다(실제 홈 · ~/.claude를 건드리지 않는다).
가짜 레포는 sync.sh 사본 + 빈 설정으로 만들고, 처음 한 번 export 결과를 커밋해 「이 맥 = 레포」로 맞춘다.
그다음 레포의 herdr/config.toml만 바꿔 「실행되는 설정 변경 → 확인」 자리에 닿게 한다.
확인을 묻는 쪽은 가짜 터미널(pty)을 붙여 /dev/tty가 열리게 한다. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import os
import pty
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SYNC = REPO / "sync.sh"
BASH = shutil.which("bash") or "/bin/bash"
GIT = shutil.which("git") or "/usr/bin/git"
ASK = "적용할까요?"
CANCEL = "취소했습니다"
DONE = "✅ 완료"
BUSY = "다른 sync.sh가 돌고 있어"
BUSY_RC = 75
CONFIG_FILES = ["herdr/config.toml", "herdr/seat/seat.py", "ghostty/config.ghostty", "zsh/aliases.zsh"]
STATUS_SCRIPTS = ["statusline-5hr-segment.sh", "statusline-skill-hints.sh", "statusline-sdd.py",
                  "statusline-session-name.sh"]


class 가짜_맥(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sync-yes-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.home = self.tmp / "home"
        self.repo = self.tmp / "repo"
        self.bin = self.tmp / "bin"
        for d in (self.home, self.repo, self.bin):
            d.mkdir()
        # sync.sh 도구 확인을 지나게 하는 빈 명령(bun · ccstatusline · claude · jq · herdr). git · python3은 진짜를 쓴다
        for t in ("bun", "ccstatusline", "claude", "jq", "herdr"):
            p = self.bin / t
            p.write_text("#!/bin/sh\nexit 0\n")
            p.chmod(0o755)
        path_dirs = [str(self.bin), str(Path(sys.executable).parent), str(Path(GIT).parent), "/usr/bin", "/bin"]
        self.env = {"HOME": str(self.home), "PATH": ":".join(path_dirs), "LANG": "C.UTF-8",
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
                    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
        c = self.home / ".claude"
        # 스킬 폴더가 비면 sync.sh의 `skills/*/` 반복이 글자 그대로 남아 cp가 실패한다. 하나씩 둔다
        (c / "skills" / "demo").mkdir(parents=True)
        (c / "skills" / "demo" / "SKILL.md").write_text("---\n")
        (self.home / ".agents" / "skills" / "demo2").mkdir(parents=True)
        (self.home / ".agents" / "skills" / "demo2" / "SKILL.md").write_text("---\n")
        (c / "settings.json").write_text("{}\n")
        (c / "CLAUDE.md").write_text("# 가짜\n")
        for s in STATUS_SCRIPTS:
            (c / s).write_text("#!/bin/sh\n")
        for f in CONFIG_FILES:
            for root in (self.repo, self.home / ".config"):
                p = root / f
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("same\n")
        (self.home / ".zshrc").write_text('[ -f "$HOME/.config/zsh/aliases.zsh" ] && source "$HOME/.config/zsh/aliases.zsh"\n')
        shutil.copy(SYNC, self.repo / "sync.sh")
        shutil.copy(REPO / ".gitignore", self.repo / ".gitignore")
        self.git("init", "-q", "-b", "main")
        # 첫 export: 레포가 비어 「이 맥의 변경이 반영됐다」로 멈춘다. 그 결과를 커밋하면 이 맥 = 레포
        self.run_sync(["--yes"])
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "fixture")
        # 레포 쪽 실행 설정만 바꾼다 → 받기 때 확인 자리에 닿는다
        (self.repo / "herdr/config.toml").write_text("changed\n")
        self.git("commit", "-q", "-am", "change config")

    def git(self, *args: str) -> None:
        subprocess.run([GIT, "-C", str(self.repo), *args], env=self.env, check=True,
                       capture_output=True, timeout=30)

    def run_sync(self, args) -> subprocess.CompletedProcess:
        # 새 세션 + stdin 없음 = 조종 터미널이 없다. /dev/tty를 열면 실패한다
        return subprocess.run([BASH, str(self.repo / "sync.sh"), *args], env=self.env, cwd=str(self.repo),
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
                              start_new_session=True)

    def run_sync_tty(self, args, answer: str):
        """가짜 터미널을 조종 터미널로 붙여 돈다. 확인 문구가 보이면 answer를 친다. (종료 코드, 화면 글)"""
        pid, fd = pty.fork()
        if pid == 0:
            os.chdir(str(self.repo))
            os.execve(BASH, [BASH, str(self.repo / "sync.sh"), *args], self.env)
        out = b""
        sent = False
        deadline = time.time() + 60
        while time.time() < deadline:
            r, _, _ = select.select([fd], [], [], 0.2)
            if r:
                try:
                    chunk = os.read(fd, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                out += chunk
            if not sent and ASK.encode() in out:
                os.write(fd, (answer + "\n").encode())
                sent = True
        _, status = os.waitpid(pid, 0)
        os.close(fd)
        return os.waitstatus_to_exitcode(status) if hasattr(os, "waitstatus_to_exitcode") else status >> 8, \
            out.decode("utf-8", "replace")

    def config_now(self) -> str:
        return (self.home / ".config/herdr/config.toml").read_text()


class 확인_건너뛰기(가짜_맥):
    def test_yes면_터미널_없이_끝까지_가고_바뀐_설정이_깔린다(self):
        r = self.run_sync(["--yes"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(DONE, r.stdout)
        self.assertNotIn(ASK, r.stdout + r.stderr)
        self.assertEqual(self.config_now(), "changed\n")

    def test_yes는_바뀐_항목_목록을_그대로_보인다(self):
        r = self.run_sync(["--yes"])
        self.assertIn("herdr/config.toml", r.stdout)

    def test_인자_없이_터미널이_있으면_묻고_n이면_취소한다(self):
        code, out = self.run_sync_tty([], "n")
        self.assertIn(ASK, out)
        self.assertIn(CANCEL, out)
        self.assertEqual(code, 1)
        self.assertEqual(self.config_now(), "same\n")

    def test_인자_없이_터미널이_있으면_묻고_y면_적용한다(self):
        code, out = self.run_sync_tty([], "y")
        self.assertIn(ASK, out)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.config_now(), "changed\n")

    def test_인자_없이_터미널이_없으면_적용하지_않고_멈춘다(self):
        r = self.run_sync([])
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.config_now(), "same\n")

    def test_first와_yes를_같이_쓸_수_있다(self):
        r = self.run_sync(["--first", "--yes"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.config_now(), "changed\n")

    def test_도구가_없으면_빠진_도구_이름을_멈춤_줄에_낸다(self):
        (self.bin / "ccstatusline").unlink()   # bun은 /opt/homebrew/bin에도 있어 쓰지 않는다
        r = self.run_sync(["--yes"])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("✋ 필요한 도구가 없습니다: ccstatusline", r.stderr)

    def test_모르는_인자면_아무것도_하지_않고_멈춘다(self):
        r = self.run_sync(["--yse"])
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(self.config_now(), "same\n")


class 동시_실행_막기(가짜_맥):
    def lock_with_pid(self, pid: int) -> Path:
        lock = self.repo / ".sync.lock"
        lock.mkdir()
        (lock / "pid").write_text(f"{pid}\n")
        return lock

    def live_sync_process(self) -> int:
        """명령 줄에 sync.sh가 든 살아 있는 프로세스(잠금을 쥔 다른 sync.sh 흉내)."""
        d = self.tmp / "other"
        d.mkdir()
        (d / "sync.sh").write_text("sleep 30\n")
        p = subprocess.Popen([BASH, str(d / "sync.sh")])
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p.pid

    def assert_busy(self, r: subprocess.CompletedProcess) -> None:
        # 바쁨은 성공(0)과 다른 종료 코드 75로 낸다. 자동 받기가 「받기 끝」으로 적지 않게
        self.assertEqual(r.returncode, BUSY_RC, r.stdout + r.stderr)
        self.assertIn(BUSY, r.stdout + r.stderr)
        self.assertEqual(self.config_now(), "same\n")
        self.assertTrue((self.repo / ".sync.lock").is_dir())   # 남의 잠금을 지우지 않는다

    def test_다른_sync가_돌고_있으면_둘째는_바로_끝나고_아무것도_바꾸지_않는다(self):
        self.lock_with_pid(self.live_sync_process())
        t0 = time.time()
        r = self.run_sync(["--yes"])
        self.assertLess(time.time() - t0, 5)
        self.assert_busy(r)

    def test_잠금을_잡은_프로세스가_죽었으면_잠금을_넘겨받아_돈다(self):
        p = subprocess.run(["/bin/sh", "-c", "echo $$"], capture_output=True, text=True)
        self.lock_with_pid(int(p.stdout))   # 이미 끝난 프로세스
        r = self.run_sync(["--yes"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.config_now(), "changed\n")

    def test_잠금_pid를_sync가_아닌_프로세스가_다시_쓰고_있으면_넘겨받아_돈다(self):
        self.lock_with_pid(os.getpid())   # 살아 있지만 sync.sh가 아니다(재부팅 뒤 pid 재사용 흉내)
        r = self.run_sync(["--yes"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.config_now(), "changed\n")

    def test_막_잡혀_pid가_아직_없는_잠금은_넘겨받지_않는다(self):
        (self.repo / ".sync.lock").mkdir()
        self.assert_busy(self.run_sync(["--yes"]))

    def test_pid가_없는_채로_오래된_잠금은_넘겨받아_돈다(self):
        lock = self.repo / ".sync.lock"
        lock.mkdir()
        old = time.time() - 600
        os.utime(str(lock), (old, old))
        r = self.run_sync(["--yes"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.config_now(), "changed\n")

    def test_끝나면_잠금을_푼다(self):
        self.run_sync(["--yes"])
        self.assertFalse((self.repo / ".sync.lock").exists())

    def test_실패로_끝나도_잠금을_푼다(self):
        self.run_sync([])   # 터미널 없음 → 멈춤
        self.assertFalse((self.repo / ".sync.lock").exists())

    def test_진짜로_동시에_둘을_부르면_하나만_돈다(self):
        pid, fd = pty.fork()
        if pid == 0:   # 첫째: 터미널에서 확인을 기다리며 잠금을 쥐고 있다
            os.chdir(str(self.repo))
            os.execve(BASH, [BASH, str(self.repo / "sync.sh")], self.env)
        try:
            out = b""
            deadline = time.time() + 60
            while ASK.encode() not in out and time.time() < deadline:
                r, _, _ = select.select([fd], [], [], 0.2)
                if r:
                    out += os.read(fd, 4096)
            self.assertIn(ASK.encode(), out)
            self.assert_busy(self.run_sync(["--yes"]))
        finally:
            os.write(fd, b"n\n")
            # 첫째의 남은 출력을 비워야 첫째가 쓰다가 막히지 않고 끝난다
            deadline = time.time() + 30
            while time.time() < deadline:
                r, _, _ = select.select([fd], [], [], 0.2)
                if r:
                    try:
                        if not os.read(fd, 4096):
                            break
                    except OSError:
                        break
                elif os.waitpid(pid, os.WNOHANG)[0]:
                    pid = 0
                    break
            if pid:
                os.waitpid(pid, 0)
            os.close(fd)


if __name__ == "__main__":
    unittest.main()
