"""Step 8 — 리뷰 수정: 상태판이 예상 밖 입력에 견딘다 · 장부에 열린 트랙만 깨운다 · 대화 기록 이어 읽기 ·
신뢰 값 쓰기 경계 · herdr 명령 시간 제한.

herdr 없이 돈다(가짜 herdr 객체 · 임시 폴더). 경로 · id · 값은 모두 가짜. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import os
import re
import stat
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

try:
    import seat
except ImportError:  # 구현 전(RED)에는 테스트마다 실패로 보이게 한다
    seat = None

B = 1_700_000_000  # 기준 시각(epoch 초)
SID = "00000000-0000-0000-0000-0000000000a1"
CSID = "00000000-0000-0000-0000-0000000000c1"
CWD = "/tmp/fake/wt-alpha"
CCWD = "/tmp/fake/conductor"
ENV_KEYS = ("SEAT_STATE_DIR", "SEAT_CLAUDE_PROJECTS", "SEAT_NOTIFY_LOG", "SEAT_CLAUDE_JSON", "SEAT_CONDUCTOR_CONF",
            "SEAT_INBOX_DIR", "SEAT_PLUGINS_JSON", "PATH")


def utc(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def local_iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch).astimezone().isoformat(timespec="seconds")


def asst(mid: str, out: int, epoch: float) -> str:
    return json.dumps({"type": "assistant", "message": {"id": mid, "usage": {"input_tokens": 1, "output_tokens": out}},
                       "timestamp": utc(epoch)})


def ag(name, status, pane):
    d = {"agent": "claude", "pane_id": pane, "workspace_id": pane.split(":")[0], "agent_status": status}
    if name is not None:
        d["name"] = name
    return d


def cond(status="idle"):
    return ag("conductor", status, "w1:p1")


class FakeHerdr:
    """BoardLoop가 부르는 herdr 자리. agent list 응답을 돌려주고 prompt를 모은다."""

    def __init__(self, agents=None):
        self.agents = agents if agents is not None else []
        self.list_result = None  # 꼴이 다른 응답을 줄 때만
        self.prompts = []

    def __call__(self, *args):
        if args[:2] == ("agent", "list"):
            return self.list_result if self.list_result is not None else {"agents": self.agents}
        if args[:2] == ("agent", "prompt"):
            self.prompts.append(args[3])
            return {}
        return {}


class GuardTest(unittest.TestCase):
    def setUp(self):
        if seat is None:
            self.fail("herdr/seat/seat.py를 import할 수 없다")
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self._env = {k: os.environ.get(k) for k in ENV_KEYS}
        self.addCleanup(self._restore_env)
        self.state = self.root / "state"
        self.projects = self.root / "projects"
        self.state.mkdir()
        self.projects.mkdir()
        os.environ["SEAT_STATE_DIR"] = str(self.state)
        os.environ["SEAT_CLAUDE_PROJECTS"] = str(self.projects)
        os.environ["SEAT_NOTIFY_LOG"] = str(self.root / "notify.jsonl")
        os.environ["SEAT_CLAUDE_JSON"] = str(self.root / "claude.json")
        # 없는 파일 → 지휘 설정 없음. 이게 없으면 BoardLoop가 사용자 지휘 설정을 읽고 진짜 gh를 부른다
        os.environ["SEAT_CONDUCTOR_CONF"] = str(self.root / "conductor.json")
        # 없는 폴더 · 파일 → Inbox 없음 · 설치본 모름. 이게 없으면 사용자 Inbox 자료와 플러그인 목록을 읽는다
        os.environ["SEAT_INBOX_DIR"] = str(self.root / "inbox")
        os.environ["SEAT_PLUGINS_JSON"] = str(self.root / "installed_plugins.json")

    def _restore_env(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    # ── 장부 · 대화 기록 ──
    def ledger_start(self, name="a-verify", role="verify", sid=SID, cwd=CWD, started=B - 600, **extra):
        rec = {"kind": "start", "name": name, "track": name.split("-")[0], "role": role, "session_id": sid,
               "cwd": cwd, "pane_id": "w1:p2", "started_at": local_iso(started)}
        rec.update(extra)
        with open(self.state / "tracks.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    def transcript(self, sid=SID, cwd=CWD) -> Path:
        d = self.projects / seat.project_dir(cwd)
        d.mkdir(parents=True, exist_ok=True)
        return d / f"{sid}.jsonl"

    def write(self, path: Path, data: bytes, mode="ab"):
        with open(path, mode) as f:
            f.write(data)

    # ── 상태판 글 읽기 ──
    def loop(self, agents):
        h = FakeHerdr(agents)
        return h, seat.BoardLoop(h, "conductor", 15)

    def conductor_start(self):
        """지휘 장부 줄. 바퀴마다 이어 읽는 대화 기록은 지휘 것이다(트랙 것은 트랙을 닫을 때 한 번 읽는다)."""
        return self.ledger_start(name="conductor", role="conductor", sid=CSID, cwd=CCWD)

    def today(self, text: str) -> str:
        """머리 줄(첫 줄)의 지휘 오늘 출력."""
        head = text.splitlines()[0] if text else ""
        m = re.search(r"(?:^| · )출력 (\S+)", head)
        self.assertIsNotNone(m, text)
        return m.group(1)


# ── 트랙만 깨운다 (Board) ─────────────────────────────────────

class Given_장부에_없는_칸(GuardTest):
    def test_장부에_없는_칸은_blocked여도_알리지_않는다(self):
        b = seat.Board()
        t = b.tick([cond(), ag("a-verify", "blocked", "w1:p2"), ag(None, "blocked", "w2:p1"),
                    ag("other", "blocked", "w2:p2")], B, tracks={"a-verify"})
        self.assertEqual([n[0] for n in t.notifications], ["승인 대기"])
        self.assertIn("a-verify", t.notifications[0][1])
        self.assertEqual(sorted(r["pane_id"] for r in t.rows), ["w1:p2", "w2:p1", "w2:p2"])

    def test_장부에_없는_칸은_시간_초과여도_깨우지_않는다(self):
        b = seat.Board()
        agents = [cond(), ag("a-verify", "idle", "w1:p2"), ag(None, "idle", "w2:p1"), ag("other", "done", "w2:p2")]
        b.tick(agents, B, tracks={"a-verify"})
        t = b.tick(agents, B + 900, tracks={"a-verify"})
        self.assertEqual(t.prompt_line, "[seat] timeout a-verify=idle/15m")
        self.assertEqual([n[1] for n in t.notifications if n[0] == "시간 초과"], ["a-verify idle 15분째"])
        self.assertEqual(sorted((r["pane_id"], r["minutes"]) for r in t.rows),
                         [("w1:p2", 15), ("w2:p1", 15), ("w2:p2", 15)])

    def test_장부에_트랙이_없으면_아무도_깨우지_않는다(self):
        b = seat.Board()
        agents = [cond(), ag(None, "blocked", "w2:p1"), ag("other", "idle", "w2:p2"), ag("busy", "working", "w2:p3")]
        t0 = b.tick(agents, B, tracks=set())
        t1 = b.tick(agents, B + 900, tracks=set())
        self.assertEqual((t0.notifications, t1.notifications), ([], []))
        self.assertIsNone(t1.prompt_line)
        self.assertEqual(t0.records + t1.records, [])
        self.assertEqual(len(t1.rows), 3)


# ── 상태판이 죽지 않는다 (BoardLoop) ───────────────────────────

class Given_예상_밖_입력(GuardTest):
    def test_대화_기록_끝_줄이_반쯤_써져도_상태판이_계속_돈다(self):
        self.conductor_start()
        p = self.transcript(CSID, CCWD)
        half = '{"type":"user","message":"한'.encode("utf-8")[:-1]  # 한글 3바이트 중 2바이트만 써진 순간
        self.write(p, (asst("m1", 777, B - 60) + "\n").encode("utf-8") + half)
        h, loop = self.loop([cond()])
        text = loop.once(B)
        self.assertEqual(self.today(text), "777")
        self.write(p, '한"}\n'.encode("utf-8")[2:] + (asst("m2", 100, B - 30) + "\n").encode("utf-8"))
        self.assertEqual(self.today(loop.once(B + 2)), "877")

    def test_줄바꿈이_없는_끝_줄은_완성될_때까지_세지_않는다(self):
        self.conductor_start()
        p = self.transcript(CSID, CCWD)
        line2 = asst("m2", 40, B - 30)
        self.write(p, (asst("m1", 300, B - 60) + "\n" + line2[:25]).encode("utf-8"))
        h, loop = self.loop([cond()])
        self.assertEqual(self.today(loop.once(B)), "300")
        self.write(p, (line2[25:] + "\n").encode("utf-8"))
        self.assertEqual(self.today(loop.once(B + 2)), "340")

    def test_herdr가_뜻밖의_꼴을_돌려줘도_상태판이_계속_돈다(self):
        self.ledger_start()
        h, loop = self.loop([cond(), ag("a-verify", "idle", "w1:p2")])
        h.list_result = {"agents": ["x", None, 3]}
        text = loop.once(B)
        self.assertIn("상태판 오류", text)
        h.list_result = None
        text = loop.once(B + 2)
        self.assertNotIn("상태판 오류", text)
        self.assertIn(" 검증 ", text)

    def test_장부_줄이_꼴에_안_맞아도_상태판이_계속_돈다(self):
        # started_at 없는 시작 줄 · JSON이 아닌 줄 · 사라진 트랙(합계 줄을 쓰려 한다)
        with open(self.state / "tracks.jsonl", "w", encoding="utf-8") as f:
            f.write(json.dumps({"kind": "start", "name": "gone-verify", "role": "verify", "session_id": "s-x",
                                "cwd": CWD, "pane_id": "w1:p9"}) + "\n")
            f.write("이건 JSON이 아니다\n")
        self.ledger_start()
        h, loop = self.loop([cond(), ag("a-verify", "idle", "w1:p2")])
        for i in range(2):
            text = loop.once(B + i * 2)
            self.assertIsInstance(text, str)


# ── 대화 기록 이어 읽기 ─────────────────────────────────────────

class Given_대화_기록이_늘어날_때(GuardTest):
    def test_이미_읽은_대화_기록_줄은_다시_읽지_않는다(self):
        self.conductor_start()
        p = self.transcript(CSID, CCWD)
        self.write(p, (asst("m1", 500, B - 60) + "\n" + asst("m2", 200, B - 50) + "\n").encode("utf-8"), "wb")
        h, loop = self.loop([cond()])
        self.assertEqual(self.today(loop.once(B)), "700")
        # 이미 읽은 첫 줄을 같은 길이로 바꾸고(500 → 900) 새 줄을 덧붙인다. 이어 읽으면 바뀐 줄은 다시 안 읽는다
        data = p.read_bytes().replace(b'"output_tokens": 500', b'"output_tokens": 900', 1)
        self.write(p, data, "wb")
        self.write(p, (asst("m3", 3, B - 10) + "\n").encode("utf-8"))
        self.assertEqual(self.today(loop.once(B + 2)), "703")

    def test_대화_기록이_줄어들면_처음부터_다시_읽는다(self):
        self.conductor_start()
        p = self.transcript(CSID, CCWD)
        self.write(p, (asst("m1", 500, B - 60) + "\n" + asst("m2", 200, B - 50) + "\n").encode("utf-8"), "wb")
        h, loop = self.loop([cond()])
        self.assertEqual(self.today(loop.once(B)), "700")
        self.write(p, (asst("m9", 42, B - 5) + "\n").encode("utf-8"), "wb")
        self.assertEqual(self.today(loop.once(B + 2)), "42")

    def test_이어_읽어도_같은_응답_id는_한_번만_센다(self):
        self.conductor_start()
        p = self.transcript(CSID, CCWD)
        self.write(p, (asst("m1", 50, B - 60) + "\n").encode("utf-8"), "wb")
        h, loop = self.loop([cond()])
        self.assertEqual(self.today(loop.once(B)), "50")
        self.write(p, (asst("m1", 50, B - 59) + "\n").encode("utf-8"))  # 한 응답이 여러 줄로 남는다
        self.assertEqual(self.today(loop.once(B + 2)), "50")

    def test_이어_읽어도_지휘_오늘_출력은_자정_뒤_응답만_센다(self):
        now = seat.local_midnight(B) + 120
        self.ledger_start(name="conductor", role="conductor", sid=CSID, cwd=CCWD, started=now - 7200)
        p = self.transcript(CSID, CCWD)
        self.write(p, (asst("c1", 300, now - 180) + "\n" + asst("c2", 20, now - 60) + "\n").encode("utf-8"), "wb")
        h, loop = self.loop([cond()])
        self.assertEqual(self.today(loop.once(now)), "20")
        self.write(p, (asst("c3", 5, now - 30) + "\n").encode("utf-8"))
        self.assertEqual(self.today(loop.once(now + 2)), "25")


# ── herdr 시간 제한 ────────────────────────────────────────────

class Given_herdr가_멈출_때(GuardTest):
    def test_herdr_명령이_멈추면_시간_제한_뒤_HerdrError다(self):
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        fake = bin_dir / "herdr"
        fake.write_text("#!/bin/sh\nexec sleep 5\n", encoding="utf-8")
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        os.environ["PATH"] = f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"
        h = seat.Herdr("seat-t-fake", timeout_s=0.5)
        t0 = time.monotonic()
        with self.assertRaises(seat.HerdrError):
            h("agent", "list")
        self.assertLess(time.monotonic() - t0, 3.0)


# ── 신뢰 값 쓰기 경계 ─────────────────────────────────────────

class _FixedNow(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 4, 22, 30, 0)


class Given_신뢰_값을_쓸_때(GuardTest):
    def setUp(self):
        super().setUp()
        self.cj = Path(os.environ["SEAT_CLAUDE_JSON"])
        self.cj.write_text(json.dumps({"numStartups": 3, "projects": {}}, indent=2), encoding="utf-8")
        self.backup_dir = self.state / "backup"

    def same_second(self):
        orig = seat.datetime
        seat.datetime = _FixedNow
        self.addCleanup(setattr, seat, "datetime", orig)

    def backups(self) -> list:
        return sorted(self.backup_dir.iterdir()) if self.backup_dir.exists() else []

    def leftovers(self) -> list:
        return [p.name for p in self.cj.parent.iterdir() if p.name.startswith(".claude.json.seat-")]

    def test_인코딩할_수_없는_글자가_있으면_임시_파일을_남기지_않는다(self):
        original = '{"numStartups": 3, "x": "\\ud83d", "projects": {}}'  # 짝 없는 서로게이트 이스케이프
        self.cj.write_text(original, encoding="utf-8")
        ok = seat.write_trust("/tmp/fake/wt-1")  # 예외를 밖으로 내지 않는다
        self.assertEqual(self.leftovers(), [])
        after = self.cj.read_text(encoding="utf-8")
        if ok:
            self.assertTrue(seat.trust_only_changed(original, after, "/tmp/fake/wt-1"), after)
        else:
            self.assertEqual(after, original)

    def test_같은_초에_여러_번_써도_백업이_서로_덮이지_않는다(self):
        self.same_second()
        original = self.cj.read_text(encoding="utf-8")
        for i in range(3):
            self.assertTrue(seat.write_trust(f"/tmp/fake/wt-{i}"))
        contents = [p.read_text(encoding="utf-8") for p in self.backups()]
        self.assertEqual(len(contents), 3, [p.name for p in self.backups()])
        self.assertIn(original, contents)

    def test_같은_초에_여러_번_써도_백업은_최근_보관_개수만_남는다(self):
        self.same_second()
        for i in range(7):
            self.assertTrue(seat.write_trust(f"/tmp/fake/wt-{i}"))
        counts = sorted(len(json.loads(p.read_text(encoding="utf-8"))["projects"]) for p in self.backups())
        self.assertEqual(counts, [2, 3, 4, 5, 6], [p.name for p in self.backups()])

    def test_읽은_뒤_다른_프로그램이_바꾸면_덮지_않고_실패한다(self):
        other = json.dumps({"numStartups": 4, "projects": {}, "mcpServers": {"fake": {"command": "x"}}}, indent=2)
        real_set_trust = seat.set_trust

        def racing_set_trust(text, folder):
            new = real_set_trust(text, folder)
            self.cj.write_text(other, encoding="utf-8")  # 읽은 뒤 · 쓰기 전에 실행 중인 Claude가 쓴다
            return new

        seat.set_trust = racing_set_trust
        self.addCleanup(setattr, seat, "set_trust", real_set_trust)
        self.assertFalse(seat.write_trust("/tmp/fake/wt-race"))
        self.assertEqual(self.cj.read_text(encoding="utf-8"), other)
        self.assertEqual(self.leftovers(), [])


# ── Step 10: 토큰 세기 한 벌 (리뷰 2회차) ─────────────────────────

def raw_asst(out, epoch: float, **msg) -> str:
    """응답 id를 마음대로(없음 · 정수 등) 줄 수 있는 assistant 줄."""
    m = {"usage": {"input_tokens": 1, "output_tokens": out}}
    m.update(msg)
    return json.dumps({"type": "assistant", "message": m, "timestamp": utc(epoch)})


class Given_토큰_세기_한_벌(GuardTest):
    def test_id_없는_응답은_각각_센다(self):
        lines = [raw_asst(30, B - 20), raw_asst(40, B - 10)]
        self.assertEqual(seat.output_tokens(lines), (70, float(B - 10)))

    def test_출력_토큰이_bool이면_건너뛴다(self):
        lines = [raw_asst(True, B - 20, id="m-bool"), raw_asst(5, B - 10, id="m-ok")]
        self.assertEqual(seat.output_tokens(lines), (5, float(B - 10)))

    def test_문자열이_아닌_응답_id는_id_없는_응답으로_센다(self):
        lines = [raw_asst(50, B - 20, id=7), raw_asst(60, B - 10, id=7)]
        self.assertEqual(seat.output_tokens(lines), (110, float(B - 10)))

    def test_트랙을_닫을_때_장부의_출력은_output_tokens와_같은_규칙으로_센다(self):
        lines = [
            asst("m1", 100, B - 100), asst("m1", 120, B - 90),  # 같은 문자열 id → 가장 큰 값 하나
            raw_asst(30, B - 80), raw_asst(40, B - 70),  # id 없음 → 각각
            raw_asst(True, B - 60, id="m-bool"),  # bool → 건너뜀
            raw_asst(50, B - 50, id=7), raw_asst(60, B - 40, id=7),  # 정수 id → id 없음처럼 각각
            json.dumps({"type": "user", "message": {"content": "질문"}, "timestamp": utc(B - 30)}),
            "{깨진 줄",
        ]
        self.ledger_start()
        self.write(self.transcript(), ("\n".join(lines) + "\n").encode("utf-8"), mode="wb")
        h, loop = self.loop([cond(), ag("a-verify", "working", "w1:p2")])
        loop.once(B)
        h.agents = [cond()]  # 칸이 닫혔다 → 장부에 닫음 줄
        loop.once(B + 2)
        closes = [json.loads(l) for l in (self.state / "tracks.jsonl").read_text(encoding="utf-8").splitlines()
                  if '"close"' in l]
        self.assertEqual([c["name"] for c in closes], ["a-verify"], closes)
        self.assertEqual((closes[0]["output_tokens"], seat.output_tokens(lines)[0]), (300, 300))


# ── Step 10: 장부 · agent 목록이 깨졌을 때 (리뷰 2회차) ────────────

class Given_장부나_agent_목록이_깨졌을_때(GuardTest):
    def notes(self):
        p = self.root / "notify.jsonl"
        return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []

    def test_장부에_utf8이_잘린_줄이_있어도_승인_대기_알림이_난다(self):
        whole = json.dumps({"kind": "start", "name": "한글-verify"}, ensure_ascii=False).encode("utf-8")
        broken = whole[:whole.index("한".encode("utf-8")) + 2]  # 한글 3바이트 중 2바이트에서 끊김
        self.write(self.state / "tracks.jsonl", broken + b"\n", mode="wb")  # 쓰다가 끊긴 줄(바이트 중간에서 잘림)
        self.ledger_start()
        h, loop = self.loop([cond(), ag("a-verify", "blocked", "w1:p2")])
        text = loop.once(B)
        self.assertNotIn("상태판 오류", text)
        self.assertEqual([n["title"] for n in self.notes()], ["승인 대기"])

    def test_agent_목록에_꼴이_다른_항목이_섞인_바퀴는_구간을_바꾸지_않는다(self):
        self.ledger_start()
        h, loop = self.loop([cond(), ag("a-verify", "blocked", "w1:p2")])
        h.list_result = {"agents": [cond(), ag("a-verify", "blocked", "w1:p2"), "x"]}
        self.assertIn("상태판 오류", loop.once(B))
        self.assertEqual(self.notes(), [])
        self.assertEqual([json.loads(l)["kind"] for l in (self.state / "tracks.jsonl").read_text().splitlines()],
                         ["start"])  # 꼴이 다른 바퀴에 트랙을 닫지 않는다
        h.list_result = None
        loop.once(B + 2)
        loop.once(B + 4)
        self.assertEqual([n["title"] for n in self.notes()], ["승인 대기"])

    def test_agent_목록_응답에_agents가_없으면_트랙을_닫지_않는다(self):  # Step 12(리뷰 3회차)
        self.ledger_start()
        h, loop = self.loop([cond(), ag("a-verify", "blocked", "w1:p2")])
        h.list_result = {}  # agents 키 없음 — 종료 0 · 빈 출력도 herdr 셸이 {}로 돌려준다
        self.assertIn("상태판 오류", loop.once(B))
        self.assertEqual([json.loads(l)["kind"] for l in (self.state / "tracks.jsonl").read_text().splitlines()],
                         ["start"])
        h.list_result = None
        loop.once(B + 2)
        self.assertEqual([n["title"] for n in self.notes()], ["승인 대기"])


if __name__ == "__main__":
    unittest.main()
