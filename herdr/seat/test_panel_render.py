"""seat-read Step 3 — 보는 칸 render_panel을 내 차례 먼저로 (seat-read AC-10 ~ AC-24). 옛 seat-panel Step 9 자리.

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
OSC8_ANY = re.compile(r"\x1b\]8;;[^\x1b]*\x1b\\")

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


KIND_RE = re.compile(r"^  (🔴 승인 창|질문|설계서|머지) ")
SGR = re.compile(r"\x1b\[[0-9;]*m")


def mine(texts):
    """내 차례 첫 줄들(맨글)."""
    return [t for t in texts if KIND_RE.match(t)]


def col(line, word):
    return seat.display_width(line[:line.index(word)])


# 기대 순서(MODEL): 승인 창 panel → 질문 채점 기준(10분) → 둘째 질문(5분) → 지휘 질문(2분) → 시각 방향(1분)
#                  → 설계서 lrn → 머지 panel. 숫자 키는 스레드 있는 줄에만: 1 lrn · 2 lrn · 3 지휘 · 4 X1 · 5 lrn · 6 panel
WANT_THREADS = ["msg_L1llll", "msg_L1llll", "msg_C1cccc", "msg_X1xxxx", "msg_L1llll", "msg_P1pppp"]


class Given_빈_값과_경계(unittest.TestCase):
    def test_내_차례가_없으면_없음과_쓰는_중_트랙_수다(self):
        lines, row_threads, texts = render(model(finn=[]), rows=40)
        self.assertTrue(texts[0].startswith("내 차례 0"), texts[0])
        self.assertIn("  없음 · 트랙 3개는 쓰는 중(위 상태판)", texts, "lrn 검증 · 구현은 한 트랙")
        self.assertEqual(row_threads, [])
        self.assertLess(len(lines), 40, "숫자 키가 없으면 안내 줄도 빈 줄 채우기도 없다")
        self.assertFalse(any("숫자 키" in t for t in texts))
        for word in ("lrn", "tut", "wait-lrn", "─ "):
            self.assertFalse(any(t.startswith("  ") and word in t for t in texts[:4]), (word, texts[:4]))
        self.assertIn("  없음", render(model(finn=[], tracks=[]))[2])

    def test_너비_81칸과_40칸에서_어느_줄도_넘지_않는다(self):
        long = " 아주 긴 주제가 칸을 넘어가도록 계속 이어진다" * 4
        threads = [dict(t, name=t["name"] + long) for t in MODEL["threads"]]
        finn = [dict(f, prompt=f["prompt"] + long) if "prompt" in f else f for f in MODEL["finn"]]
        recent = [{"at": AT - 10, "text": "머지 claude-dotfiles#13" + long}]
        for width in (81, 40):
            with self.subTest(width=width):
                _, _, texts = render(model(threads=threads, finn=finn, recent=recent), width=width, rows=60)
                for t in texts:
                    self.assertLessEqual(seat.display_width(t), width, t)
                q = next(t for t in mine(texts) if t.startswith("  질문") and "lrn" in t)
                self.assertTrue(q.endswith("10분 1"), "무엇을 자르고 기다린 시간 · 숫자 키를 남긴다: " + q)
                self.assertIn("…", q)

    def test_0인_줄과_빈_묶음은_빼고_못_읽은_값은_물음표다(self):
        _, _, texts = render()
        self.assertIn("볼트와 릴리스", texts)
        self.assertIn("  볼트 push 안 한 커밋 2", texts)
        self.assertIn("  하네스 릴리스 대기 PR 4 · 설치본 0.57.0", texts)
        self.assertFalse(any(t.strip().startswith("dotfiles") for t in texts), "뒤처지지 않으면 sync 줄 없음")
        zero = render(model(vault={"ahead": 0}, harness={"unreleased": 0, "installed": "0.57.0"},
                            dotfiles={"behind": 0}))[2]
        self.assertFalse(any(t.startswith("볼트와 릴리스") for t in zero), "셋 다 0이면 묶음째 뺀다")
        self.assertFalse(any("push 안 한 커밋" in t or "릴리스 대기" in t for t in zero))
        unknown = render(model(vault={"ahead": None}, harness={"unreleased": None, "installed": None},
                               dotfiles={"behind": None}))[2]
        self.assertIn("  볼트 push 안 한 커밋 ?", unknown)
        self.assertIn("  하네스 릴리스 대기 PR ? · 설치본 ?", unknown)
        self.assertFalse(any(t.strip().startswith("dotfiles") for t in unknown), "모르면 sync 줄을 안 보인다")
        self.assertIn("  dotfiles sync 필요 · 새 커밋 2", render(model(dotfiles={"behind": 2}))[2])

    def test_기다린_시간은_60분_하루를_경계로_분_시간_일이다(self):
        """seat-panel step 13 (wait-age) 그대로: 「11308분」 → 「7일」. 버림. seat-read: 줄 끝에 붙는다."""
        for minutes, want in ((0, "0분"), (59, "59분"), (60, "1시간"), (1439, "23시간"), (1440, "1일"),
                              (11308, "7일")):
            with self.subTest(minutes=minutes):
                q = dict(MODEL["finn"][3], since=AT - minutes * 60 - 5)
                b = dict(MODEL["finn"][5], minutes=minutes)
                rows_ = mine(render(model(finn=[q, b]))[2])
                self.assertTrue(rows_[0].rstrip().endswith(want), rows_)
                self.assertTrue(rows_[1].endswith(f"{want} 1"), rows_)
        rows_ = mine(render(model(finn=[dict(MODEL["finn"][3], since=AT + 600)]))[2])
        self.assertTrue(rows_[0].endswith("0분 1"), "since가 지금보다 뒤면 0분")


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
        links = [u for u in OSC8_OPEN.findall(raw) if u]
        self.assertTrue(links)
        for u in links:
            self.assertTrue(u.startswith(f"{URL}#thread=msg_"), u)
        self.assertEqual(set(links), {f"{URL}#thread={t}" for t in row_threads}, "링크는 스레드 있는 줄의 우리 링크만")


class Given_실패_경로(unittest.TestCase):
    def test_Inbox_없음_gh_실패를_보인다(self):
        m = model(inbox={"ok": False, "url": None}, gh={"ok": False, "last_ok": AT - 600},
                  vault={"ahead": 0}, harness={"unreleased": 0, "installed": "0.57.0"}, dotfiles={"behind": 0})
        lines, _, texts = render(m)
        self.assertEqual(texts[1], "Inbox 없음")
        self.assertNotIn("\x1b]8", "\n".join(lines), "주소가 없으면 링크 없음")
        head = next(t for t in texts if t.startswith("볼트와 릴리스"))
        self.assertIn(f"gh 실패(마지막 {hhmm(AT - 600)})", head, "줄이 다 0이어도 gh 실패면 묶음을 보인다")

    def test_스레드_없는_줄은_숫자_키가_없고_다음_줄이_숫자를_받는다(self):
        _, row_threads, texts = render()
        rows_ = mine(texts)
        blocked = rows_[0]
        self.assertTrue(blocked.startswith("  🔴 승인 창"), blocked)
        self.assertTrue(blocked.rstrip().endswith("4분"), blocked)
        self.assertEqual(seat.display_width(blocked.rstrip()), 81 - 2, "숫자 자리는 비우고 시간 열은 맞춘다")
        self.assertTrue(rows_[1].endswith(" 1"), rows_[1])
        self.assertEqual(row_threads, WANT_THREADS)


class Given_상태가_바뀐_뒤(unittest.TestCase):
    def test_내_차례는_승인_창_질문_설계서_머지_순이고_질문은_오래된_것_먼저다(self):
        _, _, texts = render()
        rows_ = mine(texts)
        self.assertEqual([KIND_RE.match(t).group(1) for t in rows_],
                         ["🔴 승인 창", "질문", "질문", "질문", "질문", "설계서", "머지"])
        seconds = [texts[texts.index(t) + 1].strip() for t in rows_[1:5]]
        self.assertEqual(seconds, ["채점 기준", "둘째 질문", "지휘 질문", "시각 방향"])
        self.assertEqual(texts.index(rows_[0]), 2, "머리 · 빈 줄 다음 3번째 줄이 가장 급한 일")
        swapped = model(finn=list(reversed(MODEL["finn"])))
        self.assertEqual([t[:12] for t in mine(render(swapped)[2])], [t[:12] for t in rows_],
                         "board.json 순서가 바뀌어도 종류 · 기다린 시각 순")

    def test_칸이_낮으면_내_차례를_남기고_뒤부터_자르며_안내는_맨_아래다(self):
        full = render(rows=40)[2]
        self.assertEqual(len(full), 40)
        self.assertEqual(full[-1], "숫자 키 = 그 줄의 Inbox 스레드 열기")
        k = full.index(mine(full)[-1])
        cut = render(rows=k + 4)[2]
        self.assertEqual(len(cut), k + 4)
        self.assertEqual(mine(cut), mine(full), "내 차례 줄은 다 남는다")
        self.assertEqual(cut[-1], "숫자 키 = 그 줄의 Inbox 스레드 열기")
        self.assertNotIn("볼트와 릴리스", cut, "뒤(볼트와 릴리스)부터 잘린다")
        tiny = render(rows=5)[2]
        self.assertEqual(len(tiny), 5)
        self.assertTrue(tiny[0].startswith("내 차례 7"))
        self.assertTrue(tiny[2].startswith("  🔴 승인 창"))
        self.assertEqual(tiny[-1], "숫자 키 = 그 줄의 Inbox 스레드 열기")


class Given_그_밖(unittest.TestCase):
    def test_줄은_종류_어디_무엇_열이_맞고_둘째_줄이_무엇_열에_있다(self):
        _, _, texts = render()
        rows_ = mine(texts)
        where = {col(t, w) for t, w in zip(rows_, ("panel", "lrn", "lrn", "지휘", "claude-harness", "lrn", "panel"))}
        self.assertEqual(where, {13}, "어디 열은 들여쓰기 2 + 종류 11칸 뒤")
        whats = [("결과 채점", 1), ("지휘 질문 스레드", 3), ("explain 학습용 시각 방향", 4), ("오른쪽 칸", 6)]
        starts = {col(rows_[i], w) for w, i in whats}
        self.assertEqual(len(starts), 1, "무엇 열 시작이 줄마다 같다")
        what_col = starts.pop()
        self.assertEqual(what_col, 13 + len("claude-harness") + 2, "어디 열 = 가장 긴 어디 + 2")
        self.assertNotIn("lrn ·", rows_[1], "스레드 이름의 「짧은 이름 · 」 앞머리는 뗀다")
        for t, want in ((rows_[1], "채점 기준"), (rows_[5], "DESIGN-DOC.md · 정할 것 2"),
                        (rows_[6], "jtwjs/claude-dotfiles#13 오른쪽 칸")):
            second = texts[texts.index(t) + 1]
            self.assertEqual(second, " " * what_col + want)
        self.assertIn("트랙 칸에 확인 창이 떠 있다", rows_[0], "스레드 없는 승인 창은 자세히 글이 무엇 자리에")
        self.assertFalse(KIND_RE.match(texts[texts.index(rows_[0]) + 1]) is None, "그때는 둘째 줄이 없다")

    def test_줄_끝에_기다린_시간과_숫자_키가_있다(self):
        _, _, texts = render()
        rows_ = mine(texts)
        self.assertTrue(rows_[1].endswith("10분 1"), rows_[1])
        self.assertTrue(rows_[3].endswith("2분 3"), rows_[3])
        self.assertTrue(rows_[5].endswith(" 5") and "분" not in rows_[5], "설계서 줄엔 기다린 시간이 없다")
        self.assertTrue(rows_[6].endswith(" 6") and "분" not in rows_[6].split()[-2], rows_[6])
        for t in rows_[1:]:
            self.assertEqual(seat.display_width(t), 81, "숫자 키가 칸 마지막 글자다: " + t)

    def test_숫자_키는_아홉까지다(self):
        finn = [{"kind": "question", "project": "지휘", "thread": f"msg_Q{i:04d}xx", "track": None,
                 "prompt": f"질문 {i}", "since": AT - (20 - i) * 60, "stopped": False} for i in range(11)]
        threads = [{"id": f"msg_Q{i:04d}xx", "project": "지휘", "name": f"스레드 {i}", "track": None,
                    "last_at": AT} for i in range(11)]
        _, row_threads, texts = render(model(finn=finn, threads=threads), rows=60)
        self.assertEqual(row_threads, [f"msg_Q{i:04d}xx" for i in range(9)])
        rows_ = mine(texts)
        for i, t in enumerate(rows_[:9], 1):
            self.assertTrue(t.endswith(f" {i}"), t)
        for t in rows_[9:]:
            self.assertFalse(t[-1].isdigit(), "10번째부터 숫자 없음: " + t)

    def test_장식_이모지가_없고_빨강_점은_승인_창에만_있다(self):
        _, _, texts = render(rows=60)
        joined = "\n".join(texts)
        for mark in ("❓", "📄", "🔀", "⏳", "❗", "↻", "[1]"):
            self.assertNotIn(mark, joined)
        self.assertEqual([t for t in texts if "🔴" in t], [mine(texts)[0]])

    def test_최근_일은_최신_먼저고_동사_뒤_열이_맞다(self):
        recent = [{"at": AT - 300, "text": "시작 read 검증"}, {"at": AT - 200, "text": "머지 claude-dotfiles#13 제목"},
                  {"at": AT - 100, "text": "닫힘 panel 구현 2시간 10분"}]
        _, _, texts = render(model(recent=recent))
        i = next(k for k, t in enumerate(texts) if t.startswith("최근 일"))
        self.assertTrue(texts[i].endswith("오늘 끝난 결정 3 · 머지 1"), texts[i])
        got = texts[i + 1:i + 4]
        self.assertEqual(got, [f"  {hhmm(AT - 100)}  닫힘  panel 구현 2시간 10분",
                               f"  {hhmm(AT - 200)}  머지  claude-dotfiles#13 제목",
                               f"  {hhmm(AT - 300)}  시작  read 검증"])
        old = render(model(recent=[{"at": AT - 2 * 86400, "text": "깨움 옛 일"}]))[2]
        stamp = datetime.fromtimestamp(AT - 2 * 86400).strftime("%m-%d %H:%M")
        self.assertIn(f"  {stamp}  깨움  옛 일", old)

    def test_머리는_굵게_둘째_줄과_숫자_키는_흐리게_승인_창은_빨강이다(self):
        lines, _, texts = render(rows=60)
        raw = [OSC8_ANY.sub("", l) for l in lines]
        self.assertIn("\x1b[1m내 차례 7", raw[0])
        self.assertIn(f"\x1b[2m{hhmm(AT)} 기준", raw[0])
        self.assertTrue(any("\x1b[1m최근 일" in l for l in raw))
        self.assertTrue(any("\x1b[1m볼트와 릴리스" in l for l in raw))
        self.assertTrue(any("\x1b[31m🔴 승인 창" in l for l in raw))
        q = next(l for l in raw if SGR.sub("", l).startswith("  질문") and SGR.sub("", l).endswith("10분 1"))
        self.assertIn("\x1b[1m질문", q)
        self.assertIn("\x1b[2m1\x1b[0m", q)
        self.assertTrue(any(l.startswith(" " * 13) and "\x1b[2m채점 기준" in l for l in raw), "둘째 줄은 흐리게")
        self.assertIn("\x1b[2m숫자 키 = 그 줄의 Inbox 스레드 열기", raw[-1])
        for l in raw:
            for seq in SGR.findall(l):
                self.assertIn(seq, ("\x1b[0m", "\x1b[1m", "\x1b[2m", "\x1b[31m"), "색 신호는 넷만")

    def test_머리_숫자는_finn_수이고_탭_줄과_같다(self):
        _, _, texts = render()
        self.assertTrue(texts[0].startswith("내 차례 7"), texts[0])
        self.assertTrue(texts[0].endswith(f"{hhmm(AT)} 기준"), texts[0])
        self.assertEqual(seat.display_width(texts[0]), 81)
        self.assertEqual(texts[1], "", "머리 다음은 빈 줄")
        self.assertIn("Finn 7 ·", seat.bar_text(MODEL, AT))
        stale = render(now=AT + 180)[2][0]
        self.assertTrue(stale.endswith("상태판 3분 전"), stale)

    def test_스레드_링크는_자른_뒤_감싼다(self):
        long_threads = [dict(t, name=t["name"] + " 아주 긴 주제가 칸을 넘어가도록 계속 이어진다" * 3)
                        for t in MODEL["threads"]]
        lines, _, texts = render(model(threads=long_threads), width=40)
        row = next(l for l in lines if plain(l).startswith("  질문") and plain(l).endswith(" 1"))
        self.assertTrue(row.startswith(f"\x1b]8;;{URL}#thread=msg_L1llll\x1b\\"), repr(row))
        self.assertTrue(row.endswith("\x1b]8;;\x1b\\"), repr(row))
        for t in texts:
            self.assertLessEqual(seat.display_width(t), 40, t)
        blocked = next(l for l in lines if "승인 창" in l)
        self.assertNotIn("\x1b]8", blocked, "스레드 없는 줄은 링크 없음")


class Given_좁은_칸(unittest.TestCase):
    """seat-read 리뷰 1회차: 긴 어디 이름 · 낮은 칸에서도 줄 끝 숫자 키 약속을 지킨다."""

    def finn_q(self, n, track="seat-read"):
        return {"kind": "question", "project": "claude-dotfiles", "thread": f"msg_K{n:06d}", "track": track,
                "prompt": f"질문 {n}", "since": AT - 600, "stopped": False}

    def test_긴_어디_이름이_있어도_너비_40에서_줄_끝은_기다린_시간과_숫자_키다(self):
        m = model(finn=[self.finn_q(1), self.finn_q(2, "claude-dotfiles-harness-doctor")], threads=[], repo_prefixes=[])
        lines, keys = seat.render_panel(m, 40, 30, AT)
        self.assertEqual(len(keys), 2)
        texts = [plain(l) for l in lines]
        for t in texts:
            self.assertLessEqual(seat.display_width(t), 40, t)
        rows = [t for t in texts if t.startswith("  질문")]
        self.assertEqual(len(rows), 2, texts)
        for n, t in enumerate(rows, 1):
            self.assertRegex(t, rf"10분 {n}$")

    def test_칸이_낮아_잘린_줄의_숫자_키는_돌려주지_않는다(self):
        m = model(finn=[self.finn_q(n) for n in range(1, 10)], threads=[], repo_prefixes=[])
        lines, keys = seat.render_panel(m, 81, 10, AT)
        shown = [t for t in (plain(l) for l in lines) if re.search(r" \d$", t) and t.startswith("  질문")]
        self.assertGreater(len(shown), 0)
        self.assertLess(len(shown), 9)
        self.assertEqual(len(keys), len(shown), "화면에 숫자가 없는 줄의 스레드는 숫자 키로 열리지 않는다")
        self.assertEqual(shown[-1][-1], str(len(keys)))


if __name__ == "__main__":
    unittest.main()
