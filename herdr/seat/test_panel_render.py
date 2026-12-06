"""seat-panel Step 9 — 오른쪽 칸 그리기 render_panel (AC-17 · AC-22~27 · AC-30 · AC-32 · AC-33).

모형은 설계서 「10. 상세 설계」 board.json 꼴. 그림은 「3. 전체 구조」 오른쪽 칸(사용자가 고른 꼴). 순수 함수.
값 · 글은 모두 지어낸 것. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import copy
import re
import unittest
from datetime import datetime

import seat

AT = 1_764_918_720.0
URL = "http://localhost:4321/"
OSC8_OPEN = re.compile(r"\x1b\]8;;([^\x1b]*)\x1b\\")
ANSI = re.compile(r"\x1b\]8;;[^\x1b]*\x1b\\|\x1b\[[0-9;]*m")

MODEL = {
    "at": AT, "warnings": [], "conductor": {"name": "conductor-seat", "state": "idle"},
    "wakes": {"today": 2, "idle": 0, "unknown": 0}, "output_today": None,
    "repo_prefixes": ["claude-harness", "jtwjs-desk", "stack-kits", "claude-dotfiles"],
    "projects": ["claude-harness", "jtwjs-desk", "stack-kits", "claude-dotfiles"],
    "tracks": [
        {"name": "claude-harness-lrn-verify", "track": "claude-harness-lrn", "role": "verify", "state": "idle",
         "project": "claude-harness", "thread": "msg_L1llll", "step": "outcome-check", "blocked": []},
        {"name": "claude-harness-lrn-impl", "track": "claude-harness-lrn", "role": "impl", "state": "working",
         "project": "claude-harness", "thread": "msg_L1llll", "step": "outcome-check", "blocked": []},
        {"name": "claude-harness-tut-verify", "track": "claude-harness-tut", "role": "verify", "state": "idle",
         "project": "claude-harness", "thread": None, "step": "wait-lrn", "blocked": ["lrn 머지 대기"]},
        {"name": "claude-dotfiles-panel-verify", "track": "claude-dotfiles-panel", "role": "verify",
         "state": "blocked", "project": "claude-dotfiles", "thread": "msg_P1pppp", "step": "", "blocked": []},
    ],
    "threads": [
        {"id": "msg_L1llll", "project": "claude-harness", "name": "lrn · 결과 채점", "track": "claude-harness-lrn",
         "last_at": AT - 600},
        {"id": "msg_X1xxxx", "project": "claude-harness", "name": "explain 학습용 시각 방향", "track": None,
         "last_at": AT - 60},
        {"id": "msg_P1pppp", "project": "claude-dotfiles", "name": "panel · 오른쪽 칸",
         "track": "claude-dotfiles-panel", "last_at": AT - 30},
        {"id": "msg_C1cccc", "project": "지휘", "name": "지휘 질문 스레드", "track": None, "last_at": AT - 120},
    ],
    "finn": [
        {"kind": "question", "project": "claude-harness", "thread": "msg_L1llll", "track": "claude-harness-lrn",
         "prompt": "채점 기준", "since": AT - 600, "stopped": True},
        {"kind": "question", "project": "claude-harness", "thread": "msg_L1llll", "track": "claude-harness-lrn",
         "prompt": "둘째 질문", "since": AT - 300, "stopped": False},
        {"kind": "doc", "project": "claude-harness", "thread": "msg_L1llll", "track": "claude-harness-lrn",
         "name": "DESIGN-DOC.md", "open": 2},
        {"kind": "question", "project": "claude-harness", "thread": "msg_X1xxxx", "track": None,
         "prompt": "시각 방향", "since": AT - 60, "stopped": False},
        {"kind": "merge", "project": "claude-dotfiles", "thread": "msg_P1pppp", "track": "claude-dotfiles-panel",
         "ref": "jtwjs/claude-dotfiles#13", "title": "오른쪽 칸"},
        {"kind": "blocked", "project": "claude-dotfiles", "thread": None, "track": "claude-dotfiles-panel",
         "name": "claude-dotfiles-panel-verify", "minutes": 4},
        {"kind": "question", "project": "지휘", "thread": "msg_C1cccc", "track": None, "prompt": "지휘 질문",
         "since": AT - 120, "stopped": False},
    ],
    "done_today": {"decisions": 3, "merges": 1},
    "recent": [{"at": AT - 3000 + i * 100, "text": f"깨움 lrn 검증 idle {i}분"} for i in range(6)],
    "vault": {"ahead": 2}, "harness": {"unreleased": 4, "installed": "0.57.0"}, "dotfiles": {"behind": 0},
    "inbox": {"ok": True, "url": URL},
    "cleanup": {"worktrees": [], "verify": [0, 2]}, "gh": {"ok": True, "last_ok": AT - 10},
}


def model(**changes):
    m = copy.deepcopy(MODEL)
    m.update(changes)
    return m


def plain(line: str) -> str:
    return ANSI.sub("", line)


def render(m=None, width=81, rows=100, now=AT):
    lines, threads = seat.render_panel(MODEL if m is None else m, width, rows, now)
    return lines, threads, [plain(l) for l in lines]


def hhmm(epoch):
    return datetime.fromtimestamp(epoch).strftime("%H:%M")


def heads(texts):
    return [t for t in texts if t.startswith("─ ")]


class Given_빈_값과_경계(unittest.TestCase):
    def test_레포_넷이_설정_순서로_보이고_일_없는_레포는_없음이다(self):
        _, _, texts = render()
        names = [t[2:].split(" ")[0] for t in heads(texts)]
        self.assertEqual(names, ["claude-harness", "jtwjs-desk", "stack-kits", "claude-dotfiles", "지휘"])
        for name in ("jtwjs-desk", "stack-kits"):
            h = next(t for t in heads(texts) if t.startswith(f"─ {name} "))
            self.assertIn(" 없음 ", h + " ")
            self.assertNotIn("❓", h)
        h = next(t for t in heads(texts) if t.startswith("─ claude-harness "))
        self.assertIn("❓3 📄1 🔀0", h)
        self.assertIn("❓0 📄0 🔀1", next(t for t in heads(texts) if t.startswith("─ claude-dotfiles ")))
        quiet = model(finn=[f for f in MODEL["finn"] if f["project"] != "지휘"])
        self.assertNotIn("지휘", [t[2:].split(" ")[0] for t in heads(render(quiet)[2])],
                         "지휘 자리 프로젝트는 사람 몫이 있을 때만")


    def test_기다린_시간은_60분_하루를_경계로_분_시간_일이다(self):
        """seat-panel step 13 (wait-age): 「11308분」 → 「7일」. 버림."""
        for minutes, want in ((0, "0분"), (59, "59분"), (60, "1시간"), (119, "1시간"), (1439, "23시간"),
                              (1440, "1일"), (11308, "7일")):
            with self.subTest(minutes=minutes):
                q = dict(MODEL["finn"][3], since=AT - minutes * 60 - 5)
                b = dict(MODEL["finn"][5], minutes=minutes)
                texts = render(model(finn=[q, b]))[2]
                self.assertTrue(any(f"❓ 시각 방향 · {want}" in t for t in texts), (want, texts))
                self.assertTrue(any(t.endswith(f"❗ 승인 창 · {want}") for t in texts), (want, texts))
        texts = render(model(finn=[dict(MODEL["finn"][3], since=AT + 600)]))[2]
        self.assertTrue(any("❓ 시각 방향 · 0분" in t for t in texts), "since가 지금보다 뒤면 0분")


class Given_비정상_입력(unittest.TestCase):
    def test_바깥_글의_제어_신호는_지우고_우리_링크만_남는다(self):
        evil = "\x1b]52;c;ZXZpbA==\x07\x1b[2J\x1b]8;;http://evil\x1b\\\x9b31m"
        threads = [dict(t, name=t["name"] + evil) for t in MODEL["threads"]]
        finn = [dict(f, prompt=f["prompt"] + evil) if "prompt" in f else
                dict(f, title=f["title"] + evil) if "title" in f else f for f in MODEL["finn"]]
        recent = [{"at": AT - 10, "text": "머지" + evil}]
        lines, row_threads, _ = render(model(threads=threads, finn=finn, recent=recent))
        raw = "\n".join(lines)
        for bad in ("\x1b]52", "\x1b[2J", "http://evil", "\x9b", "\x07"):
            self.assertNotIn(bad, raw)
        links = OSC8_OPEN.findall(raw)
        self.assertEqual([u for u in links if u],
                         [f"{URL}#thread={t}" for t in row_threads if t], "링크는 스레드 있는 줄의 우리 링크만")


class Given_실패_경로(unittest.TestCase):
    def test_Inbox_없음_gh_실패_못_읽은_값은_물음표다(self):
        m = model(inbox={"ok": False, "url": None}, gh={"ok": False, "last_ok": AT - 600},
                  vault={"ahead": None}, harness={"unreleased": None, "installed": None}, dotfiles={"behind": None})
        lines, _, texts = render(m)
        self.assertEqual(texts[1], "Inbox 없음")
        self.assertNotIn("\x1b]8", "\n".join(lines), "주소가 없으면 링크 없음")
        head = next(t for t in texts if t.startswith("볼트와 릴리스"))
        self.assertIn(f"gh 실패(마지막 {hhmm(AT - 600)})", head)
        self.assertIn("볼트 push 안 한 커밋 ?", texts)
        self.assertIn("하네스 릴리스 대기 PR ? · 설치본 ?", texts)
        self.assertFalse(any(t.startswith("dotfiles") for t in texts), "모르면 sync 줄을 안 보인다")
        _, _, ok = render()
        self.assertIn("볼트 push 안 한 커밋 2", ok)
        self.assertIn("하네스 릴리스 대기 PR 4 · 설치본 0.57.0", ok)
        self.assertFalse(any(t.startswith("dotfiles") for t in ok), "뒤처지지 않으면 sync 줄 없음")
        self.assertIn("dotfiles sync 필요 · 새 커밋 2", render(model(dotfiles={"behind": 2}))[2])


class Given_상태가_바뀐_뒤(unittest.TestCase):
    def test_트랙_줄에_표식이_있고_없으면_쓰는_중이다(self):
        _, row_threads, texts = render()
        i = next(k for k, t in enumerate(texts) if t.startswith(" [1] "))
        self.assertTrue(texts[i].startswith(" [1] lrn 결과 채점"), texts[i])
        self.assertIn("❓ 채점 기준 · 10분 외 1", texts[i])
        self.assertIn("📄 DESIGN-DOC.md · 정할 것 2", texts[i + 1])
        self.assertNotIn("[", texts[i + 1])
        self.assertEqual(sum(1 for t in texts if re.match(r" \[\d\] lrn ", t)), 1, "같은 트랙의 두 칸은 한 줄")
        tut = next(t for t in texts if t.startswith(" [2] "))
        self.assertTrue(tut.startswith(" [2] tut"), tut)
        self.assertIn("⏳ wait-lrn · lrn 머지 대기", tut)
        k = next(k for k, t in enumerate(texts) if t.startswith(" [4] "))
        self.assertTrue(texts[k].startswith(" [4] panel 오른쪽 칸"), texts[k])
        both = texts[k] + "\n" + texts[k + 1]
        self.assertIn("🔀 jtwjs/claude-dotfiles#13 오른쪽 칸", both)
        self.assertIn("❗ 승인 창 · 4분", both)
        fresh = model(tracks=[dict(MODEL["tracks"][0], thread=None, step="")], finn=[], threads=[])
        self.assertTrue(any("⏳ 설계 중" in t for t in render(fresh)[2]))

    def test_못_이은_스레드와_지휘_줄이_번호와_함께_있다(self):
        _, row_threads, texts = render()
        self.assertEqual(row_threads, ["msg_L1llll", None, "msg_X1xxxx", "msg_P1pppp", "msg_C1cccc"])
        x = next(t for t in texts if t.startswith(" [3] "))
        self.assertTrue(x.startswith(" [3] explain 학습용 시각 방향"), x)
        self.assertIn("❓ 시각 방향 · 1분", x)
        c = next(t for t in texts if t.startswith(" [5] "))
        self.assertTrue(c.startswith(" [5] 지휘 질문 스레드"), c)
        order = [t for t in texts if re.match(r" \[\d\] ", t)]
        self.assertEqual([t[:5] for t in order], [" [1] ", " [2] ", " [3] ", " [4] ", " [5] "])
        self.assertLess(texts.index(x), texts.index(next(t for t in heads(texts) if "jtwjs-desk" in t)))


class Given_그_밖(unittest.TestCase):
    def test_머리_숫자는_finn_수이고_탭_줄과_같다(self):
        _, _, texts = render()
        self.assertTrue(texts[0].startswith("Finn 차례 7"), texts[0])
        self.assertIn(f"↻ {hhmm(AT)}", texts[0])
        self.assertIn("Finn 7 ·", seat.bar_text(MODEL, AT))
        stale = render(now=AT + 180)[2][0]
        self.assertIn("상태판 3분 전", stale)
        self.assertIn("오늘 끝난 결정 3 · 머지 1", texts)
        self.assertIn("숫자 키 = 그 트랙 스레드를 브라우저로 열기", texts)
        rec = [t for t in texts if t.endswith("분") and "깨움 lrn 검증 idle" in t]
        self.assertEqual(rec[0], f" {hhmm(AT - 3000)} 깨움 lrn 검증 idle 0분")
        old = render(model(recent=[{"at": AT - 2 * 86400, "text": "옛 일"}]))[2]
        self.assertIn(f" {datetime.fromtimestamp(AT - 2 * 86400).strftime('%m-%d %H:%M')} 옛 일", old)

    def test_스레드_링크는_자른_뒤_감싼다(self):
        long_threads = [dict(t, name=t["name"] + " 아주 긴 주제가 칸을 넘어가도록 계속 이어진다" * 3)
                        for t in MODEL["threads"]]
        lines, _, texts = render(model(threads=long_threads), width=30)
        row = next(l for l in lines if "[1]" in l)
        self.assertTrue(row.startswith(f"\x1b]8;;{URL}#thread=msg_L1llll\x1b\\"), repr(row))
        self.assertTrue(row.endswith("\x1b]8;;\x1b\\"), repr(row))
        for t in texts:
            self.assertLessEqual(seat.display_width(t), 30, t)
        tut = next(l for l in lines if "[2]" in l)
        self.assertNotIn("\x1b]8", tut, "스레드 없는 줄은 링크 없음")

    def test_칸이_낮으면_최근_일부터_잘린다(self):
        full = render()[2]
        n = len(full)
        self.assertIn("최근 일", full)
        cut = render(rows=n - 1)[2]
        self.assertEqual(len(cut), n - 1)
        self.assertNotIn(full[-1], cut, "최근 일 마지막 줄이 먼저 잘린다")
        self.assertIn("볼트 push 안 한 커밋 2", cut)
        small = render(rows=20)[2]
        self.assertLessEqual(len(small), 20)
        self.assertTrue(any(t.startswith(" [5] ") for t in small), "Finn 차례 목록이 먼저 남는다")
        self.assertIn("볼트 push 안 한 커밋 2", small, "다음은 볼트와 릴리스")
        self.assertNotIn(full[-1], small)
        tiny = render(rows=5)[2]
        self.assertEqual(len(tiny), 5)
        self.assertTrue(tiny[0].startswith("Finn 차례 7"))


if __name__ == "__main__":
    unittest.main()
