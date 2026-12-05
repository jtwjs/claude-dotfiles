"""통합 테스트 준비 — 이름 붙인 헤드리스 herdr 세션과 가짜 claude.

- 세션마다 이름이 다르다(`seat-t<pid>-<n>`). 사용자 기본 세션에는 아무것도 보내지 않는다:
  모든 herdr 호출에 `--session`을 붙이고, 부모 환경의 `HERDR_*`를 지운다(herdr 칸 안에서 테스트를 돌려도 안전).
- 가짜 claude는 `cc`로 빌드한 이름 `claude`인 실행 파일이다. 뜨면 자기 칸을 idle로 알리고,
  받은 인자와 표준 입력 줄을 `FAKE_CLAUDE_LOG`에 적는다. herdr가 칸의 앞 프로세스 이름으로 claude를 알아본다.
- 세션 설정은 기본으로 `/bin/sh` 비로그인 셸(PATH를 지켜 가짜 claude가 먼저 잡힌다).
- herdr · cc가 없으면 건너뛴다. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import atexit
import itertools
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SEAT_PY = HERE / "seat.py"
REPO_HERDR_CONFIG = REPO / "herdr" / "config.toml"
HERDR = shutil.which("herdr")
CC = shutil.which("cc")

FAKE_CLAUDE_C = r"""
#include <stdio.h>
#include <stdlib.h>
/* Claude Code 입력 칸 흉내: 가로줄 + "❯ " + 흐린 안내 문구(빈 입력창). 친 글은 터미널 메아리로 그 뒤에 보인다 */
static void box(void) {
  fputs("\n", stdout);
  for (int i = 0; i < 20; i++) fputs("\xe2\x94\x80", stdout);
  fputs("\n\xe2\x9d\xaf\xc2\xa0\x1b[2mTry \"edit <filepath> to...\"\x1b[0m", stdout);
  fflush(stdout);
}
int main(int argc, char **argv) {
  system("herdr pane report-agent \"$HERDR_PANE_ID\" --source fake --agent claude --state idle >/dev/null 2>&1");
  const char *out = getenv("FAKE_CLAUDE_LOG");
  FILE *f = fopen(out ? out : "/dev/null", "a");
  for (int i = 0; i < argc; i++) { fputs(i ? argv[i] : "claude", f); fputc(i + 1 < argc ? ' ' : '\n', f); }
  fflush(f);
  box();
  char b[8192];
  while (fgets(b, sizeof b, stdin)) { fputs("IN: ", f); fputs(b, f); fflush(f); box(); }
  return 0;
}
"""

TEST_CONFIG = """[terminal]
default_shell = "/bin/sh"
shell_mode = "non_login"

[ui.toast]
delivery = "off"

[ui.sound]
enabled = false
"""

_counter = itertools.count(1)
_fake_dir = None  # 프로세스마다 한 번 빌드


def clean_env(extra=None) -> dict:
    """부모 환경에서 HERDR_* · SEAT_*를 지운 사본."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("HERDR_", "SEAT_"))}
    if extra:
        env.update(extra)
    return env


def require_tools(test: unittest.TestCase) -> None:
    if HERDR is None:
        test.skipTest("herdr가 없다")
    if CC is None:
        test.skipTest("cc가 없다")


def fake_claude_dir() -> Path:
    global _fake_dir
    if _fake_dir is None:
        d = Path(tempfile.mkdtemp(prefix="seat-fake-")).resolve()
        (d / "fake.c").write_text(FAKE_CLAUDE_C)
        subprocess.run([CC, "-O0", "-o", str(d / "claude"), str(d / "fake.c")], check=True,
                       capture_output=True)
        _fake_dir = d
        atexit.register(shutil.rmtree, str(d), True)
    return _fake_dir


def run_seat(args, env, timeout=120) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SEAT_PY), *args], env=env, capture_output=True,
                          text=True, timeout=timeout)


def parse_json(text: str):
    text = (text or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


class HerdrSession:
    """이름 붙인 헤드리스 herdr 세션 하나. 테스트가 끝나면(실패해도) 멈추고 지운다."""

    def __init__(self, test: unittest.TestCase, config_path=None, extra_env=None):
        require_tools(test)
        self.name = f"seat-t{os.getpid()}-{next(_counter)}"
        self.tmp = Path(tempfile.mkdtemp(prefix="seat-test-")).resolve()
        self.work = self.tmp / "work"
        self.work.mkdir()
        self.state = self.tmp / "state"
        self.claude_json = self.tmp / "claude.json"
        self.projects = self.tmp / "projects"
        self.notify_log = self.tmp / "notify.jsonl"
        self.fake_log = self.tmp / "fake.log"
        if config_path is None:
            config_path = self.tmp / "config.toml"
            config_path.write_text(TEST_CONFIG)
        self.seat_env = {
            "SEAT_STATE_DIR": str(self.state),
            "SEAT_CLAUDE_JSON": str(self.claude_json),
            "SEAT_CLAUDE_PROJECTS": str(self.projects),
            "SEAT_NOTIFY_LOG": str(self.notify_log),
            # 사용자 ~/.claude/conductor.json을 읽어 진짜 gh를 부르지 않게 늘 시험 폴더를 가리킨다(파일은 테스트가 만든다)
            "SEAT_CONDUCTOR_CONF": str(self.tmp / "conductor.json"),
            # 사용자 ~/.plannotator/inbox · 플러그인 목록을 읽지 않게(없는 경로 = Inbox 없음 · 설치본 모름)
            "SEAT_INBOX_DIR": str(self.tmp / "inbox"),
            "SEAT_PLUGINS_JSON": str(self.tmp / "installed_plugins.json"),
        }
        self.conductor_conf = self.tmp / "conductor.json"
        extra = dict(extra_env or {})
        path_rest = extra.pop("PATH", os.environ.get("PATH", ""))
        server_env = clean_env(dict(self.seat_env, HERDR_CONFIG_PATH=str(config_path),
                                    PATH=f"{fake_claude_dir()}:{path_rest}",
                                    FAKE_CLAUDE_LOG=str(self.fake_log), **extra))
        self._server_log = open(self.tmp / "server.log", "wb")
        self.proc = subprocess.Popen([HERDR, "--session", self.name, "server"], cwd=str(self.work),
                                     env=server_env, stdin=subprocess.DEVNULL, stdout=self._server_log,
                                     stderr=subprocess.STDOUT, start_new_session=True)
        test.addCleanup(self.close)
        deadline = time.time() + 20
        while time.time() < deadline:
            if self._running():
                return
            time.sleep(0.2)
        raise AssertionError(f"herdr 세션 {self.name}이 20초 안에 뜨지 않았다")

    # ── herdr ───────────────────────────────────────────────
    def _running(self) -> bool:
        r = subprocess.run([HERDR, "session", "list", "--json"], env=clean_env(), capture_output=True, text=True)
        data = parse_json(r.stdout) or {}
        return any(s.get("name") == self.name and s.get("running") for s in data.get("sessions", []))

    def herdr(self, *args, check=True):
        r = subprocess.run([HERDR, "--session", self.name, *args], env=clean_env(), capture_output=True,
                           text=True, timeout=60)
        data = parse_json(r.stdout) or parse_json(r.stderr)
        if r.returncode == 0 and data is None and not r.stdout.strip():
            data = {"result": {}}  # pane run · pane report-agent는 성공하면 아무것도 출력하지 않는다(실측)
        if check and (r.returncode != 0 or not isinstance(data, dict) or "result" not in data):
            raise AssertionError(f"herdr {' '.join(args)} 실패: rc={r.returncode} {r.stdout} {r.stderr}")
        return data

    def workspaces(self) -> list:
        return self.herdr("workspace", "list")["result"]["workspaces"]

    def seat_workspace(self):
        return next((w["workspace_id"] for w in self.workspaces() if w.get("label") == "seat"), None)

    def tabs(self) -> list:
        ws = self.seat_workspace()
        return self.herdr("tab", "list", "--workspace", ws)["result"]["tabs"] if ws else []

    def tab_id(self, label):
        return next((t["tab_id"] for t in self.tabs() if t.get("label") == label), None)

    def panes(self) -> list:
        ws = self.seat_workspace()
        return self.herdr("pane", "list", "--workspace", ws)["result"]["panes"] if ws else []

    def panes_in(self, label) -> list:
        tid = self.tab_id(label)
        return [p for p in self.panes() if p.get("tab_id") == tid]

    def agents(self) -> list:
        return self.herdr("agent", "list")["result"]["agents"]

    def agent(self, name):
        return next((a for a in self.agents() if a.get("name") == name), None)

    def report(self, pane_id: str, state: str) -> None:
        self.herdr("pane", "report-agent", pane_id, "--source", "fake", "--agent", "claude", "--state", state)

    def read_pane(self, pane_id: str, lines: int = 40) -> str:
        r = subprocess.run([HERDR, "--session", self.name, "pane", "read", pane_id, "--source", "visible",
                            "--lines", str(lines)], env=clean_env(), capture_output=True, text=True, timeout=30)
        data = parse_json(r.stdout)
        if isinstance(data, dict):  # JSON으로 오면 안의 글을 꺼낸다
            res = data.get("result", data)
            return json.dumps(res, ensure_ascii=False) if not isinstance(res, str) else res
        return r.stdout

    # ── seat.py ─────────────────────────────────────────────
    def seat(self, sub: str, *rest, extra_env=None, timeout=120) -> subprocess.CompletedProcess:
        env = clean_env(dict(self.seat_env, **(extra_env or {})))
        return run_seat([sub, "--session", self.name, *rest], env=env, timeout=timeout)

    def ledger(self) -> list:
        p = self.state / "tracks.jsonl"
        return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []

    def fake_lines(self) -> list:
        return self.fake_log.read_text(encoding="utf-8").splitlines() if self.fake_log.exists() else []

    def wait_for(self, fn, timeout=10.0, interval=0.2):
        """fn()이 참을 돌려줄 때까지 기다려 그 값을 돌려준다. 시간이 다 되면 마지막 값을 돌려준다."""
        deadline = time.time() + timeout
        value = fn()
        while not value and time.time() < deadline:
            time.sleep(interval)
            value = fn()
        return value

    # ── 정리 ────────────────────────────────────────────────
    def close(self) -> None:
        subprocess.run([HERDR, "session", "stop", self.name, "--json"], env=clean_env(), capture_output=True)
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except OSError:
                pass
            self.proc.wait(timeout=5)
        subprocess.run([HERDR, "session", "delete", self.name, "--json"], env=clean_env(), capture_output=True)
        self._server_log.close()
        shutil.rmtree(self.tmp, ignore_errors=True)


# ── 가짜 gh · 임시 git 레포 (step 5부터) ─────────────────────
GIT = shutil.which("git")

FAKE_GH_PY = r'''#!/usr/bin/env python3
"""가짜 gh(2.21에 있는 인자만). 답은 $FAKE_GH_ROOT/<레포 폴더 이름>/open.json · merged/<브랜치의 /를 __로>.json ·
merged_list.json · release.json · commits.json (없으면 []).
$FAKE_GH_ROOT/fail이 있으면 종료 1, garbage가 있으면 JSON 아닌 글. 부른 cwd · 인자는 calls.jsonl에 한 줄씩."""
import json, os, sys
from pathlib import Path
root = Path(os.environ["FAKE_GH_ROOT"])
args = sys.argv[1:]
with open(root / "calls.jsonl", "a", encoding="utf-8") as f:
    f.write(json.dumps({"cwd": os.getcwd(), "args": args}, ensure_ascii=False) + "\n")
if (root / "fail").exists():
    sys.stderr.write("gh: 인증 실패(가짜)\n")
    sys.exit(1)
if (root / "garbage").exists():
    print("이건 JSON이 아니다")
    sys.exit(0)
repo = Path(os.getcwd()).name
if args[:2] == ["pr", "list"] and "--head" in args:
    p = root / repo / "merged" / (args[args.index("--head") + 1].replace("/", "__") + ".json")
elif args[:2] == ["pr", "list"] and args[2:4] == ["--state", "merged"]:
    p = root / repo / "merged_list.json"
elif args[:2] == ["pr", "list"]:
    p = root / repo / "open.json"
elif args == ["api", "repos/{owner}/{repo}/commits?path=plugins/claude-harness/.claude-plugin/plugin.json&per_page=1"]:
    p = root / repo / "release.json"
elif args == ["api", "repos/{owner}/{repo}/commits?per_page=100"]:
    p = root / repo / "commits.json"
else:
    sys.stderr.write("가짜 gh가 모르는 인자\n")
    sys.exit(2)
print(p.read_text(encoding="utf-8") if p.exists() else "[]")
'''

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


class FakeGh:
    """가짜 gh 폴더 하나. bin을 PATH 앞에 두고 FAKE_GH_ROOT를 root로 준다."""

    def __init__(self, base: Path):
        self.root = base / "gh-root"
        self.bin = base / "gh-bin"
        self.root.mkdir()
        self.bin.mkdir()
        exe = self.bin / "gh"
        exe.write_text(FAKE_GH_PY, encoding="utf-8")
        exe.chmod(0o755)

    def env(self, path_rest=None) -> dict:
        rest = os.environ.get("PATH", "") if path_rest is None else path_rest
        return {"PATH": f"{self.bin}:{rest}", "FAKE_GH_ROOT": str(self.root)}

    def answer_open(self, repo: str, prs: list) -> None:
        (self.root / repo).mkdir(exist_ok=True)
        (self.root / repo / "open.json").write_text(json.dumps(prs, ensure_ascii=False), encoding="utf-8")

    def answer_merged(self, repo: str, branch: str, prs: list) -> None:
        d = self.root / repo / "merged"
        d.mkdir(parents=True, exist_ok=True)
        (d / (branch.replace("/", "__") + ".json")).write_text(json.dumps(prs), encoding="utf-8")

    def answer_merged_list(self, repo: str, prs: list) -> None:
        """`gh pr list --state merged …`(--head 없음) 답."""
        (self.root / repo).mkdir(exist_ok=True)
        (self.root / repo / "merged_list.json").write_text(json.dumps(prs, ensure_ascii=False), encoding="utf-8")

    def answer_release(self, repo: str, sha: str) -> None:
        """하네스 plugin.json을 마지막으로 바꾼 커밋(`gh api …commits?path=…&per_page=1`) 답."""
        (self.root / repo).mkdir(exist_ok=True)
        (self.root / repo / "release.json").write_text(json.dumps([{"sha": sha}]), encoding="utf-8")

    def answer_commits(self, repo: str, shas: list, parents: dict = None) -> None:
        """최신부터 커밋 목록(`gh api …commits?per_page=100`) 답. 항목마다 gh 꼴 그대로 parents([{sha}])가 있다.
        parents를 안 주면 한 줄로 이어진다(각 커밋의 부모 = 목록의 다음 커밋). 주면 {sha: [부모 sha …]}."""
        (self.root / repo).mkdir(exist_ok=True)
        rows = []
        for i, s in enumerate(shas):
            ps = (parents or {}).get(s, [shas[i + 1]] if i + 1 < len(shas) else [])
            rows.append({"sha": s, "parents": [{"sha": p} for p in ps]})
        (self.root / repo / "commits.json").write_text(json.dumps(rows), encoding="utf-8")

    def set_mode(self, mode) -> None:
        """None · "fail" · "garbage"."""
        for m in ("fail", "garbage"):
            p = self.root / m
            if m == mode:
                p.write_text("1")
            elif p.exists():
                p.unlink()

    def calls(self) -> list:
        p = self.root / "calls.jsonl"
        return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def git(cwd, *args) -> str:
    r = subprocess.run([GIT, *args], cwd=str(cwd), env={**os.environ, **GIT_ENV}, capture_output=True,
                       text=True, timeout=30)
    if r.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} 실패: {r.stderr}")
    return r.stdout.strip()


def make_repo(parent: Path, name: str) -> Path:
    """main 브랜치에 커밋 하나가 있는 레포."""
    repo = parent / name
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("x\n")
    git(repo, "add", "README.md")
    git(repo, "commit", "-q", "-m", "init")
    return repo


def add_worktree(repo: Path, path: Path, branch: str) -> str:
    """main HEAD에서 새 브랜치로 worktree를 더하고 그 HEAD sha를 돌려준다."""
    git(repo, "worktree", "add", "-q", "-b", branch, str(path))
    return git(path, "rev-parse", "HEAD")


# ── 보는 칸을 가짜 터미널(pty)에서 띄우기 (step 12부터) ─────────
KEY = {"tab": b"\t", "enter": b"\r", "esc": b"\x1b", "up": b"\x1b[A", "down": b"\x1b[B",
       "right": b"\x1b[C", "left": b"\x1b[D", "pgup": b"\x1b[5~", "pgdn": b"\x1b[6~", "space": b" "}

_SEQ = re.compile(rb"\x1b\[([0-9;?]*)([@-~])|\x1b_.*?\x1b\\|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]|\r|\n",
                  re.S)


class Screen:
    """출력 신호 → 화면 줄. 보는 칸이 쓰는 것만 안다: 커서 옮김(H) · 줄 지우기(K · 2K) · 화면 지우기(2J · J) ·
    대체 화면(?1049h/l) · CR · LF. 색(SGR)과 Kitty(APC) · OSC는 버린다. 글자 칸은 글자 수로 센다(한글 2칸 아님)."""

    def __init__(self, rows: int, cols: int):
        self.rows, self.cols = rows, cols
        self.lines = [""] * rows
        self.r = self.c = 0

    def _put(self, text: str) -> None:
        line = self.lines[self.r].ljust(self.c)
        self.lines[self.r] = line[:self.c] + text + line[self.c + len(text):]
        self.c += len(text)

    def _down(self) -> None:
        if self.r == self.rows - 1:
            self.lines = self.lines[1:] + [""]
        else:
            self.r += 1

    def feed(self, text: str) -> None:
        pos = 0
        data = text.encode("utf-8", "surrogateescape")
        for m in _SEQ.finditer(data):
            if m.start() > pos:
                self._put(data[pos:m.start()].decode("utf-8", "replace"))
            pos = m.end()
            tok = m.group(0)
            if tok == b"\r":
                self.c = 0
            elif tok == b"\n":
                self._down()
            elif m.group(2) is not None:
                params, final = m.group(1).decode(), m.group(2).decode()
                nums = [int(x) if x.isdigit() else 0 for x in params.lstrip("?").split(";")] if params else []
                if final == "H" or final == "f":
                    self.r = max(1, nums[0] if nums else 1) - 1
                    self.c = max(1, nums[1] if len(nums) > 1 else 1) - 1
                    self.r = min(self.r, self.rows - 1)
                elif final == "K":
                    mode = nums[0] if nums else 0
                    if mode == 2:
                        self.lines[self.r] = ""
                    elif mode == 0:
                        self.lines[self.r] = self.lines[self.r][:self.c]
                elif final == "J":
                    mode = nums[0] if nums else 0
                    if mode == 2 or mode == 3:
                        self.lines = [""] * self.rows
                    elif mode == 0:
                        self.lines[self.r] = self.lines[self.r][:self.c]
                        self.lines[self.r + 1:] = [""] * (self.rows - self.r - 1)
                elif final in ("h", "l") and params.startswith("?1049"):
                    self.lines = [""] * self.rows
                    self.r = self.c = 0
        if pos < len(data):
            self._put(data[pos:].decode("utf-8", "replace"))

    def text(self) -> str:
        return "\n".join(l.rstrip() for l in self.lines)


class ViewPty:
    """`seat.py view`를 pty에서 띄운다. 화면은 Screen으로 본다. 테스트가 끝나면(실패해도) 끄고 닫는다."""

    def __init__(self, test: unittest.TestCase, env: dict, rows: int = 30, cols: int = 90):
        import fcntl
        import pty
        import struct
        import termios
        self.termios = termios
        self.rows, self.cols = rows, cols
        self.master, self.slave = pty.openpty()
        fcntl.ioctl(self.slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        self.attrs_before = self.attrs()
        self.raw = b""
        self.screen = Screen(rows, cols)
        slave = self.slave
        # 제어 터미널로 잡지 않는다: macOS는 세션 리더가 끝나면 제어 터미널 slave를 회수해 끝난 뒤 tcgetattr이 ENOTTY다(실측).
        # 그래서 커널 SIGWINCH는 오지 않는다 — 크기를 바꾸는 테스트는 신호를 직접 보낸다
        self.proc = subprocess.Popen([sys.executable, str(SEAT_PY), "view"], stdin=slave, stdout=slave,
                                     stderr=slave, env=env, start_new_session=True, close_fds=True)
        test.addCleanup(self.close)

    def pump(self, wait: float = 0.1) -> None:
        import select
        end = time.time() + wait
        while True:
            left = max(0.0, end - time.time())
            ready, _, _ = select.select([self.master], [], [], left)
            if not ready:
                return
            try:
                chunk = os.read(self.master, 65536)
            except OSError:
                return
            if not chunk:
                return
            self.raw += chunk
            self.screen = Screen(self.rows, self.cols)
            self.screen.feed(self.raw.decode("utf-8", "surrogateescape"))

    def text(self) -> str:
        return self.screen.text()

    def resize(self, rows: int, cols: int) -> None:
        """pty 크기를 바꾸고 SIGWINCH를 보낸다(커널이 보내는 것과 겹쳐도 다시 그리기만 한 번 더)."""
        import fcntl
        import struct
        fcntl.ioctl(self.slave, self.termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        self.rows, self.cols = rows, cols
        self.screen = Screen(rows, cols)
        self.proc.send_signal(signal.SIGWINCH)

    def attrs(self) -> list:
        """slave 터미널 설정. lflag의 PENDIN은 뺀다: macOS는 ICANON을 다시 켜면 커널이 이 비트를 세우고
        사용자 코드가 다음 read 전까지 지우지 못한다(실측 0x5cb → 0x200005cb)."""
        a = self.termios.tcgetattr(self.slave)
        a[3] &= ~self.termios.PENDIN
        return a

    def wait_for(self, pred, timeout: float = 8.0):
        """pred(화면 글)가 참이 될 때까지 읽는다. 돌려줌: 참이 된 화면 글 · 끝내 아니면 None."""
        end = time.time() + timeout
        while time.time() < end:
            self.pump(0.1)
            t = self.text()
            if pred(t):
                return t
        return None

    def wait_text(self, word: str, timeout: float = 8.0):
        return self.wait_for(lambda t: word in t, timeout)

    def line(self, word: str):
        return next((l for l in self.text().splitlines() if word in l), None)

    def send(self, *keys) -> None:
        for k in keys:
            os.write(self.master, KEY.get(k, k.encode() if isinstance(k, str) else k))
            time.sleep(0.15)  # Esc 하나와 화살표 신호가 이어 붙지 않게
            self.pump(0.05)

    def wait_exit(self, timeout: float = 5.0):
        end = time.time() + timeout
        while time.time() < end:
            self.pump(0.1)
            if self.proc.poll() is not None:
                self.pump(0.2)
                return self.proc.returncode
        return None

    def close(self) -> None:
        # 기다리는 동안 master를 비운다: 자식이 끝나며 쓴 글을 아무도 안 읽으면 macOS에서 자식이 끝나지 못한다(구현 세션 실측)
        if self.proc.poll() is None:
            self.proc.terminate()
            if self.wait_exit(3) is None:
                self.proc.kill()
                self.wait_exit(3)
        for fd in (self.master, self.slave):
            try:
                os.close(fd)
            except OSError:
                pass
