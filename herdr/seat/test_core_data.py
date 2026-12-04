"""Step 3 — 입출력 없는 계산: 토큰 세기 · 장부 합계 줄 · 신뢰 값 JSON · 백업 고르기 · 상태판 글.

AC-7(그리기) · AC-11 · AC-14 · AC-15 · AC-16의 계산 부분. 값 · 경로 · id는 모두 가짜. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import unicodedata
import unittest
from datetime import datetime, timezone

try:
    import seat
except ImportError:  # 구현 전(RED)에는 테스트마다 실패로 보이게 한다
    seat = None

B = 1_700_000_000  # 기준 시각(epoch 초)
SID = "00000000-0000-0000-0000-000000000001"


def utc(epoch: float) -> str:
    """대화 기록의 timestamp 꼴(UTC, 끝 Z)."""
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % int((epoch % 1) * 1000)


def local_iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch).astimezone().isoformat(timespec="seconds")


def asst(mid, out, epoch):
    return json.dumps({"type": "assistant", "message": {"id": mid, "usage": {
        "input_tokens": 2, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 10,
        "output_tokens": out}}, "timestamp": utc(epoch), "sessionId": SID})


def user(epoch):
    return json.dumps({"type": "user", "message": {"role": "user", "content": "..."},
                       "timestamp": utc(epoch), "sessionId": SID})


CLAUDE_JSON = {
    "numStartups": 3,
    "projects": {
        "/tmp/fake/one": {"allowedTools": [], "hasTrustDialogAccepted": True, "lastCost": 0.1},
        "/tmp/fake/한글": {"allowedTools": [], "hasTrustDialogAccepted": False, "lastCost": 0.2},
    },
    "userID": "xxxx",
}


def dumps2(obj) -> str:
    """~/.claude.json 꼴: 2칸 들여쓰기, 끝 줄바꿈 없음, 한글 그대로."""
    return json.dumps(obj, indent=2, ensure_ascii=False)


def width(s: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in s)


def row(track, role="verify", status="idle", minutes=3, timed_out=False, elapsed=600, tokens=1200):
    return {"track": track, "role": role, "status": status, "minutes": minutes,
            "timed_out": timed_out, "elapsed": elapsed, "tokens": tokens}


class SeatTest(unittest.TestCase):
    def setUp(self):
        if seat is None:
            self.fail("herdr/seat/seat.py를 import할 수 없다")


class Given_빈_값과_경계(SeatTest):
    def test_대화_기록이_비면_0과_None이다(self):
        self.assertEqual(seat.output_tokens([]), (0, None))
        self.assertEqual(seat.output_tokens([user(B)]), (0, None))

    def test_천과_백만_경계에서_토큰_꼴이_바뀐다(self):
        f = seat.fmt_tokens
        self.assertEqual([f(None), f(0), f(999), f(1000), f(48_900), f(999_999), f(1_000_000), f(1_340_000)],
                         ["?", "0", "999", "1k", "48k", "999k", "1.0M", "1.3M"])
        e = seat.fmt_elapsed  # 걸린 시간 꼴의 경계(1시간)도 같이 본다
        self.assertEqual([e(None), e(0), e(2880), e(3599), e(3600), e(4320)],
                         ["-", "0분", "48분", "59분", "1시간 0분", "1시간 12분"])

    def test_자정_직전_응답은_오늘에서_빠진다(self):
        now = B + 0.5
        mid = seat.local_midnight(now)
        d_mid, d_now = datetime.fromtimestamp(mid), datetime.fromtimestamp(now)
        self.assertEqual((d_mid.date(), d_mid.hour, d_mid.minute, d_mid.second, d_mid.microsecond),
                         (d_now.date(), 0, 0, 0, 0))
        lines = [asst("msg_y", 500, mid - 1), asst("msg_t", 70, mid), asst("msg_u", 30, mid + 5)]
        self.assertEqual(seat.output_tokens(lines, day_start=mid), (100, mid + 5))
        self.assertEqual(seat.output_tokens(lines), (600, mid + 5))


class Given_비정상_입력(SeatTest):
    def test_깨진_줄은_건너뛴다(self):
        lines = ["{not json", "", "[]", json.dumps({"type": "assistant"}),
                 json.dumps({"type": "assistant", "message": {"id": "m0"}}),
                 asst("msg_A", 120, B + 1), "null"]
        self.assertEqual(seat.output_tokens(lines), (120, B + 1))
        ledger = ["{broken", json.dumps({"kind": "start", "name": "a-verify", "track": "a", "role": "verify",
                                         "session_id": SID, "cwd": "/tmp/fake/wt", "pane_id": "w1:p4",
                                         "started_at": local_iso(B)})]
        self.assertEqual([t["name"] for t in seat.open_tracks(ledger)], ["a-verify"])

    def test_claude_json이_깨졌으면_ValueError다(self):
        for text in ("", "{", "[1, 2]", "null"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                seat.set_trust(text, "/tmp/fake/new")

    def test_projects가_객체가_아니면_ValueError다(self):
        for projects in ([], "x", None):
            with self.subTest(projects=projects), self.assertRaises(ValueError):
                seat.set_trust(dumps2({"numStartups": 1, "projects": projects}), "/tmp/fake/new")


class Given_다른_쓰기가_섞였을_때(SeatTest):
    def test_다른_키가_바뀌면_trust_only_changed가_거짓이다(self):
        folder = "/tmp/fake/한글"
        old = dumps2(CLAUDE_JSON)
        new = seat.set_trust(old, folder)
        self.assertTrue(seat.trust_only_changed(old, new, folder))
        raced = json.loads(new)
        raced["numStartups"] = 4  # 떠 있는 Claude가 그 사이 다른 키를 썼다
        self.assertFalse(seat.trust_only_changed(old, dumps2(raced), folder))
        self.assertFalse(seat.trust_only_changed(old, old, folder), "신뢰 값이 여전히 false면 거짓")


class Given_상태가_바뀐_뒤(SeatTest):
    def test_같은_응답_id는_한_번만_센다(self):
        lines = [user(B), asst("msg_A", 120, B + 1), asst("msg_A", 120, B + 2),
                 asst("msg_B", 30, B + 3), asst("msg_B", 45, B + 4), asst(None, 7, B + 5), asst(None, 7, B + 6)]
        self.assertEqual(seat.output_tokens(lines), (120 + 45 + 7 + 7, B + 6))

    def test_이미_신뢰면_쓸_것이_없다(self):
        self.assertIsNone(seat.set_trust(dumps2(CLAUDE_JSON), "/tmp/fake/one"))

    def test_합계_줄이_있는_트랙은_열린_트랙이_아니다(self):
        def start(name, role, sid):
            return json.dumps({"kind": "start", "name": name, "track": name.split("-")[0], "role": role,
                               "session_id": sid, "cwd": "/tmp/fake/wt", "pane_id": "w1:p4",
                               "started_at": local_iso(B)}, ensure_ascii=False)
        ledger = [
            json.dumps({"kind": "start", "name": "conductor", "track": None, "role": "conductor",
                        "session_id": "c-1", "cwd": "/tmp/fake/seat", "pane_id": "w1:p1",
                        "started_at": local_iso(B)}),
            start("a-verify", "verify", "s-1"),
            start("a-impl", "impl", "s-2"),
            json.dumps({"kind": "close", "name": "a-verify", "session_id": "s-1", "output_tokens": 10,
                        "elapsed_s": 60, "closed_at": local_iso(B + 60)}),
            start("a-verify", "verify", "s-3"),  # 같은 이름을 다시 띄움 — 세션이 다르면 열린 트랙
        ]
        self.assertEqual([(t["name"], t["session_id"]) for t in seat.open_tracks(ledger)],
                         [("a-impl", "s-2"), ("a-verify", "s-3")])


class Given_그_밖(SeatTest):
    def test_신뢰_값_한_칸만_바뀌고_꼴이_그대로다(self):
        folder = "/tmp/fake/한글"
        new = seat.set_trust(dumps2(CLAUDE_JSON), folder)
        expected = json.loads(json.dumps(CLAUDE_JSON))
        expected["projects"][folder]["hasTrustDialogAccepted"] = True
        self.assertEqual(new, dumps2(expected))  # 키 순서 · 2칸 들여쓰기 · 끝 줄바꿈 없음 · 한글 그대로
        self.assertIn("한글", new)

    def test_없던_폴더는_신뢰_항목을_새로_만든다(self):
        folder = "/tmp/fake/new wt"
        old = dumps2(CLAUDE_JSON)
        new = seat.set_trust(old, folder)
        obj = json.loads(new)
        self.assertEqual(obj["projects"][folder], {"hasTrustDialogAccepted": True})
        self.assertEqual(list(obj), ["numStartups", "projects", "userID"])
        self.assertTrue(seat.trust_only_changed(old, new, folder))

    def test_백업은_최근_보관_개수만_남기고_오래된_것부터_지운다(self):
        self.assertEqual(seat.TRUST_BACKUP_KEEP, 5)
        names = ["claude.json.20261204-101500", "claude.json.20261203-090000", "claude.json.20261204-101501",
                 "claude.json.20261130-235959", "claude.json.20261204-120000", "claude.json.20261201-000000",
                 "claude.json.20261204-080000"]
        self.assertEqual(seat.backups_to_delete(names, 5),
                         ["claude.json.20261130-235959", "claude.json.20261201-000000"])
        self.assertEqual(seat.backups_to_delete(names[:5], 5), [])

    def test_꼴이_다른_백업_이름은_건드리지_않는다(self):
        names = ["claude.json.20261204-101500", "claude.json.tmp", "notes.txt", "claude.json.2026",
                 "claude.json.20261204-101501", "claude.json.20261204-101502"]
        self.assertEqual(seat.backups_to_delete(names, 2), ["claude.json.20261204-101500"])

    def test_합계_줄의_걸린_시간은_마지막_응답까지다(self):
        start = {"kind": "start", "name": "a-verify", "track": "a", "role": "verify", "session_id": SID,
                 "cwd": "/tmp/fake/wt", "pane_id": "w1:p4", "started_at": local_iso(B)}
        rec = seat.close_record(start, 48_900, B + 4320.7, B + 9000)
        self.assertEqual(set(rec), {"kind", "name", "session_id", "output_tokens", "elapsed_s", "closed_at"})
        self.assertEqual((rec["kind"], rec["name"], rec["session_id"], rec["output_tokens"], rec["elapsed_s"]),
                         ("close", "a-verify", SID, 48_900, 4320))
        closed = datetime.fromisoformat(rec["closed_at"])
        self.assertIsNotNone(closed.tzinfo)
        self.assertEqual(int(closed.timestamp()), B + 9000)
        self.assertEqual(seat.close_record(start, 0, None, B + 90)["elapsed_s"], 90)
        self.assertEqual(seat.close_record(start, 0, B - 5, B + 90)["elapsed_s"], 0)

    def test_상태판_글은_열_줄이어도_80칸을_넘지_않는다(self):
        header = "seat 상태판 · 15:42:10 · 시간 초과 15분 · 지휘 conductor idle · 오늘 출력 412k"
        rows = [row(f"track-with-a-very-long-name-number-{i:02d}-한글이름", role=("verify", "impl")[i % 2],
                    status=("blocked", "working", "idle")[i % 3], minutes=100 + i, timed_out=bool(i % 2),
                    elapsed=36_000 + i, tokens=1_340_000) for i in range(10)]
        lines = seat.render(header, rows).rstrip("\n").split("\n")
        self.assertEqual(len(lines), 12)
        for line in lines:
            self.assertLessEqual(width(line), 80, line)
        for word in ("트랙", "칸", "상태", "몇 분째", "걸린 시간", "출력"):
            self.assertIn(word, lines[1])

    def test_blocked_줄에_승인_창_표시가_붙는다(self):
        rows = [row("herdr", role="verify", status="blocked", minutes=3, elapsed=4320, tokens=48_900),
                row("docs", role="impl", status="idle", minutes=16, timed_out=True, elapsed=None, tokens=None),
                row("misc", role=None, status="working", minutes=0, elapsed=2880, tokens=999)]
        lines = seat.render("head", rows).rstrip("\n").split("\n")
        self.assertEqual(lines[0], "head")
        herdr, docs, misc = lines[2], lines[3], lines[4]
        self.assertTrue(herdr.rstrip().endswith("← 승인 창"), herdr)
        for part in ("herdr", "검증", "blocked", "3분", "1시간 12분", "48k"):
            self.assertIn(part, herdr)
        for part in ("docs", "구현", "idle", "16분", "⏰", "-", "?"):
            self.assertIn(part, docs)
        self.assertNotIn("승인 창", docs)
        for part in ("misc", "working", "0분", "48분", "999"):
            self.assertIn(part, misc)

    def test_project_dir은_영숫자_밖을_대시로_바꾼다(self):
        self.assertEqual(seat.project_dir("/tmp/a.b/c"), "-tmp-a-b-c")
        self.assertEqual(seat.project_dir("/tmp/x_y z/W2"), "-tmp-x-y-z-W2")


if __name__ == "__main__":
    unittest.main()
