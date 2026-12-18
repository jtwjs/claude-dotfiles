#!/usr/bin/env python3
"""herdr seat board — 지휘 자리 상태판.

이 파일의 코어(Board · wake_line)는 시계 · 파일 · 프로세스를 부르지 않는다.
시각과 herdr `agent list` 결과는 인자로만 받는다. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

STATES = ("idle", "working", "blocked", "done", "unknown")
TIMEOUT_STATES = ("idle", "done", "unknown")  # blocked는 지휘가 못 푼다: 승인 대기 알림만(seat-fix step 1)
READY_STATES = ("idle", "done")  # 지휘가 「쉼」


def wake_line(entries) -> str:
    """[(name, state, minutes), ...] → 지휘에 넣는 한 줄. 이름 순으로 잇는다."""
    parts = [f"{name}={state}/{minutes}m" for name, state, minutes in sorted(entries, key=lambda e: e[0])]
    return "[seat] timeout " + " ".join(parts)


def _status(agent: dict) -> str:
    s = agent.get("agent_status")
    return s if s in STATES else "unknown"


def _key(agent: dict) -> str:
    name = agent.get("name")
    return name if name is not None else agent.get("pane_id")


def _iso(now: float) -> str:
    return datetime.fromtimestamp(now).astimezone().isoformat()


def _record(now: float, kind: str, entries: List[dict], reason: str) -> dict:
    return {"at": _iso(now), "kind": kind, "entries": entries, "reason": reason}


@dataclass
class _Segment:
    status: str
    start: float
    timed_out: bool = False
    notified: bool = False  # 이 구간의 승인 대기 알림을 냈나
    timed_out_at: Optional[float] = None  # 시간 초과를 세운 시각(답 뒤 다시 잴 때 비교)


@dataclass
class Tick:
    notifications: List[Tuple[str, str]] = field(default_factory=list)
    prompt_line: Optional[str] = None
    records: List[dict] = field(default_factory=list)
    rows: List[dict] = field(default_factory=list)
    conductor_status: Optional[str] = None


class Board:
    def __init__(self, conductor: str = "conductor", timeout_s: float = 900.0):
        self.conductor = conductor
        self.timeout_s = timeout_s
        self._segments: Dict[str, _Segment] = {}
        self._pending: Dict[str, float] = {}  # 미룬 깨우기: 키 → 그 구간 시작 시각
        self._last_written: Optional[tuple] = None  # (kind, 이름 묶음, reason)
        self._prompt_entries: List[dict] = []  # 직전 tick의 prompt_line 항목
        self._sibling: Dict[str, Tuple[bool, Optional[float]]] = {}  # 키 → (같은 트랙 다른 칸이 working, 그친 시각)

    def _entries(self, keys, now: float) -> List[dict]:
        out = []
        for k in sorted(keys):
            seg = self._segments[k]
            out.append({"name": k, "state": seg.status, "minutes": int((now - seg.start) // 60)})
        return out

    def _write_once(self, now: float, kind: str, entries: List[dict], reason: str) -> List[dict]:
        sig = (kind, tuple(e["name"] for e in entries), reason)
        if sig == self._last_written:
            return []
        self._last_written = sig
        return [_record(now, kind, entries, reason)]

    def tick(self, agents: list, now: float, tracks=None, waiting=None, restarts=None, track_of=None) -> Tick:
        """tracks: 알림 · 깨우기 대상 이름 집합. 빈 집합이면 아무도 대상이 아니고, None이면 지휘 밖 모든 칸이다.
        waiting: 답 대기 칸 이름 집합(이어진 Inbox 스레드에 열린 질문 · blocked step). 그 칸의 idle · done · unknown
        구간은 시간 초과로 깨우지 않는다.
        restarts: 칸 이름 → 다시 잴 시각(스레드 질문이 닫힌 시각 · blocked가 풀린 바퀴). 시간 초과는 구간 시작과
        이 시각 중 늦은 쪽부터 잰다.
        track_of: 칸 이름 → 트랙 이름. 같은 트랙의 다른 칸이 working이면 idle · done · unknown 칸은 깨우지 않고,
        그 칸이 그친 시각부터 다시 잰다(restarts와 같은 규칙). None이면 칸끼리 보지 않는다."""
        show_waiting = waiting is not None or restarts is not None  # 둘 다 None이면 줄 꼴도 지금 그대로
        waiting = waiting or set()
        restarts = restarts or {}
        t = Tick()
        self._prompt_entries = []
        conductor_status = None
        seen = set()
        track_of = track_of or {}
        # 트랙 → 이 바퀴 working인 칸 키. working이 timeout_s를 넘은 칸은 멈췄을 수 있어 세지 않는다:
        # 기다리는 칸은 그때부터 다시 재서, working에 걸린 트랙도 timeout_s 두 배에는 깨운다
        busy: Dict[str, set] = {}
        for agent in agents:
            k = _key(agent)
            tr = track_of.get(k)
            if tr is None or agent.get("name") == self.conductor or _status(agent) != "working":
                continue
            prev = self._segments.get(k)
            started = prev.start if prev is not None and prev.status == "working" else now
            if now - started < self.timeout_s:
                busy.setdefault(tr, set()).add(k)

        for agent in agents:
            if agent.get("name") == self.conductor:
                conductor_status = _status(agent)
                continue
            key = _key(agent)
            status = _status(agent)
            seen.add(key)
            seg = self._segments.get(key)
            if seg is None or seg.status != status:
                seg = _Segment(status, now)
                self._segments[key] = seg
            # 장부에 없는 칸은 줄에만 보인다. 장부에 늦게 올라온 칸도 그 구간의 알림 · 시간 초과를 한 번 받는다
            watched = tracks is None or key in tracks
            if watched and status == "blocked" and not seg.notified:
                seg.notified = True
                t.notifications.append(("승인 대기", f"{key} 승인 창에서 기다림"))
            is_waiting = key in waiting
            restart = restarts.get(key)
            tr = track_of.get(key)
            sib_busy = tr is not None and bool(busy.get(tr, set()) - {key})
            was_busy, free_at = self._sibling.get(key, (False, None))
            if was_busy and not sib_busy:
                free_at = now
            self._sibling[key] = (sib_busy, free_at)
            if free_at is not None and status in ("idle", "done", "unknown"):  # 기다리는 칸만 다시 잰다
                restart = free_at if restart is None else max(restart, free_at)
            if seg.timed_out and restart is not None and seg.timed_out_at is not None and restart > seg.timed_out_at:
                seg.timed_out = False  # 답이 시간 초과 뒤에 왔으면 답 시각부터 다시 잰다
                seg.timed_out_at = None
            since = max(seg.start, restart) if restart is not None else seg.start
            hold = (is_waiting or sib_busy) and status in ("idle", "done", "unknown")
            if hold:
                self._pending.pop(key, None)
            if watched and not hold and not seg.timed_out and now - since >= self.timeout_s:
                seg.timed_out = True
                seg.timed_out_at = now
                if status in TIMEOUT_STATES:
                    minutes = int((now - seg.start) // 60)
                    t.notifications.append(("시간 초과", f"{key} {status} {minutes}분째"))
                    self._pending[key] = seg.start
                else:
                    t.records.append(_record(now, "logged", self._entries([key], now), status))
            row = {
                "name": agent.get("name"),
                "pane_id": agent.get("pane_id"),
                "status": status,
                "minutes": int((now - seg.start) // 60),
                "timed_out": seg.timed_out,
            }
            if show_waiting:
                row["waiting"] = is_waiting
            t.rows.append(row)

        for key in list(self._segments):
            if key not in seen:
                del self._segments[key]
                self._sibling.pop(key, None)
        for key, start in list(self._pending.items()):
            seg = self._segments.get(key)
            if seg is None or seg.start != start:
                del self._pending[key]

        t.conductor_status = conductor_status
        if not self._pending:
            self._last_written = None
            return t

        entries = self._entries(self._pending, now)
        if conductor_status is None:
            t.records += self._write_once(now, "skipped", entries, "no conductor")
        elif conductor_status in READY_STATES:
            t.prompt_line = wake_line([(e["name"], e["state"], e["minutes"]) for e in entries])
            self._prompt_entries = entries
        else:
            t.records += self._write_once(now, "deferred", entries, f"conductor {conductor_status}")
        return t

    def prompt_deferred(self, reason: str, now: float) -> list:
        """직전 tick의 prompt_line을 넣지 않고 미룬다. 항목은 남기고 같은 이유가 이어지면 한 번만 쓴다."""
        entries = self._prompt_entries
        self._prompt_entries = []
        return self._write_once(now, "deferred", entries, reason)

    def prompt_result(self, ok: bool, reason: str, now: float) -> list:
        entries = self._prompt_entries
        if ok:
            for e in entries:
                self._pending.pop(e["name"], None)
            self._last_written = ("delivered", tuple(e["name"] for e in entries), reason)
            self._prompt_entries = []
            return [_record(now, "delivered", entries, reason)]
        return self._write_once(now, "failed", entries, reason)


# ---- 토큰 · 장부 · 신뢰 값 · 백업 · 상태판 글 (입출력 없음) ----

TRUST_BACKUP_KEEP = 5  # ADR-001 「결정할 것」 5번
_BACKUP_RE = re.compile(r"^claude\.json\.(\d{8}-\d{6})(?:-(\d+))?$")  # 같은 초면 -1, -2 …


def project_dir(cwd: str) -> str:
    """Claude 대화 기록 폴더 이름: 영숫자 밖 글자를 모두 `-`로."""
    return re.sub(r"[^A-Za-z0-9]", "-", cwd)


def _utc_epoch(ts) -> Optional[float]:
    if not isinstance(ts, str):
        return None
    s = ts[:-1] + "+00:00" if ts.endswith("Z") else ts
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        try:
            dt = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _epoch_of(iso) -> Optional[float]:
    try:
        return datetime.fromisoformat(iso).timestamp()
    except (TypeError, ValueError):
        return None


def _response(line) -> Optional[Tuple[Optional[str], int, Optional[float]]]:
    """대화 기록 한 줄 → (응답 id 또는 None, 출력 토큰, 시각 epoch 초). 응답 줄이 아니면 None.

    토큰 세기 규칙은 여기 한 곳이다: assistant 줄 · usage.output_tokens가 bool이 아닌 int.
    응답 id가 문자열이 아니면(없음 · 정수 등) id 없는 응답으로 본다.
    """
    try:
        obj = json.loads(line)
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict) or obj.get("type") != "assistant":
        return None
    msg = obj.get("message")
    if not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
        return None
    out = msg["usage"].get("output_tokens")
    if not isinstance(out, int) or isinstance(out, bool):
        return None
    mid = msg.get("id")
    return (mid if isinstance(mid, str) else None), out, _utc_epoch(obj.get("timestamp"))


class _Tally:
    """응답별 출력 토큰 모음. 같은 문자열 id는 가장 큰 값 하나, id 없는 응답은 줄마다 센다."""

    def __init__(self):
        self.by_id: Dict[str, Tuple[int, Optional[float]]] = {}
        self.no_id: List[Tuple[int, Optional[float]]] = []

    def add(self, line) -> None:
        r = _response(line)
        if r is None:
            return
        mid, out, ts = r
        if mid is None:
            self.no_id.append((out, ts))
            return
        prev = self.by_id.get(mid)
        if prev is None:
            self.by_id[mid] = (out, ts)
        else:
            self.by_id[mid] = (max(prev[0], out), max([t for t in (prev[1], ts) if t is not None], default=None))

    def totals(self, day_start=None) -> tuple:
        """(합계, 마지막 응답 시각). day_start가 있으면 그 시각 이후 응답만."""
        total, last = 0, None
        for out, ts in list(self.by_id.values()) + self.no_id:
            if day_start is not None and (ts is None or ts < day_start):
                continue
            total += out
            if ts is not None and (last is None or ts > last):
                last = ts
        return total, last


def output_tokens(lines, day_start=None) -> tuple:
    """대화 기록 줄에서 응답 출력 토큰 합계와 마지막 응답 시각(epoch 초)."""
    tally = _Tally()
    for line in lines:
        tally.add(line)
    return tally.totals(day_start)


def local_midnight(now: float) -> float:
    d = datetime.fromtimestamp(now)
    return d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def fmt_tokens(n) -> str:
    if n is None:
        return "?"
    if n < 1000:
        return str(n)
    if n < 1_000_000:
        return f"{n // 1000}k"
    return f"{n / 1_000_000:.1f}M"


def fmt_elapsed(seconds) -> str:
    if seconds is None:
        return "-"
    m = int(seconds) // 60
    if seconds < 3600:
        return f"{m}분"
    return f"{m // 60}시간 {m % 60}분"


def _json_lines(lines):
    for line in lines:
        try:
            obj = json.loads(line)
        except (ValueError, TypeError):
            continue
        if isinstance(obj, dict):
            yield obj


def open_tracks(ledger_lines) -> list:
    """시작 줄은 있고 합계 줄이 없는 verify · impl 트랙의 시작 줄."""
    rows = list(_json_lines(ledger_lines))
    closed = {r.get("session_id") for r in rows if r.get("kind") == "close"}
    return [r for r in rows
            if r.get("kind") == "start" and r.get("role") in ("verify", "impl")
            and r.get("session_id") not in closed]


def close_record(start: dict, total: int, last_ts, now: float) -> dict:
    started = datetime.fromisoformat(start["started_at"]).timestamp()
    end = last_ts if last_ts is not None else now
    return {
        "kind": "close",
        "name": start.get("name"),
        "session_id": start.get("session_id"),
        "output_tokens": total,
        "elapsed_s": max(0, int(end - started)),
        "closed_at": _iso(now),
    }


def _load_claude_json(text: str) -> dict:
    obj = json.loads(text)  # 깨진 JSON이면 JSONDecodeError(ValueError)
    if not isinstance(obj, dict) or not isinstance(obj.get("projects"), dict):
        raise ValueError("~/.claude.json 꼴이 아니다: 객체 · projects 객체가 필요하다")
    return obj


def _indent_of(text: str) -> Optional[int]:
    for line in text.split("\n")[1:]:
        stripped = line.lstrip(" ")
        if stripped and len(stripped) != len(line):
            return len(line) - len(stripped)
    return None


def set_trust(text: str, folder: str) -> Optional[str]:
    """`projects[folder].hasTrustDialogAccepted` 한 칸만 true로 바꾼 글. 이미 true면 None."""
    obj = _load_claude_json(text)
    entry = obj["projects"].get(folder)
    if entry is None:
        obj["projects"][folder] = {"hasTrustDialogAccepted": True}
    elif not isinstance(entry, dict):
        raise ValueError(f"projects[{folder!r}]가 객체가 아니다")
    elif entry.get("hasTrustDialogAccepted") is True:
        return None
    else:
        entry["hasTrustDialogAccepted"] = True
    out = json.dumps(obj, indent=_indent_of(text), ensure_ascii=False)
    return out + "\n" if text.endswith("\n") else out


def trust_only_changed(old_text: str, new_text: str, folder: str) -> bool:
    try:
        old = _load_claude_json(old_text)
        new = _load_claude_json(new_text)
    except ValueError:
        return False
    new_entry = new["projects"].pop(folder, None)
    if not isinstance(new_entry, dict) or new_entry.get("hasTrustDialogAccepted") is not True:
        return False
    old_entry = old["projects"].pop(folder, None)
    if old_entry is not None:
        if not isinstance(old_entry, dict):
            return False
        rest_old = {k: v for k, v in old_entry.items() if k != "hasTrustDialogAccepted"}
        rest_new = {k: v for k, v in new_entry.items() if k != "hasTrustDialogAccepted"}
        if rest_old != rest_new:
            return False
    return old == new


def backups_to_delete(names: list, keep: int) -> list:
    """`claude.json.<YYYYmmdd-HHMMSS>` 중 최근 keep개를 남기고 지울 이름(오래된 것부터)."""
    stamped = sorted((m.group(1), int(m.group(2) or 0), n) for n in names for m in [_BACKUP_RE.match(n)] if m)
    return [n for _, _, n in stamped[:max(len(stamped) - keep, 0)]]


def display_width(s: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in s)


def _fit(s: str, w: int) -> str:
    """display_width가 w를 넘으면 잘라 끝에 …를 붙인다."""
    if display_width(s) <= w:
        return s
    out, used = "", 0
    for c in s:
        cw = display_width(c)
        if used + cw > w - 1:
            break
        out += c
        used += cw
    return out + "…"


def _pad(s: str, w: int) -> str:
    s = _fit(s, w)
    return s + " " * (w - display_width(s))


_ROLE_LABEL = {"verify": "검증", "impl": "구현"}
# 트랙 칸 뒤 열 너비: 칸 · 상태 · 몇 분째 · 걸린 시간 · 출력
_COLS = (4, 7, 7, 11, 5)
_BLOCKED_MARK = "← 승인 창"


def render(header: str, rows: list, width: int = 80) -> str:
    rest = sum(_COLS) + len(_COLS) + 1 + display_width(_BLOCKED_MARK)
    names = [str(r.get("track") or "") for r in rows]
    track_w = max(4, min(max([display_width(n) for n in names] + [4]), width - rest))
    lines = [_fit(header, width)]

    def line(cells, tail=""):
        parts = [_pad(cells[0], track_w)] + [_pad(c, w) for c, w in zip(cells[1:], _COLS)]
        text = " ".join(parts)
        if tail:
            text += " " + tail
        return _fit(text.rstrip(), width)

    lines.append(line(["트랙", "칸", "상태", "몇 분째", "걸린 시간", "출력"]))
    for name, r in zip(names, rows):
        minutes = f"{r.get('minutes', 0)}분" + ("⏰" if r.get("timed_out") else "")
        cells = [name, _ROLE_LABEL.get(r.get("role"), "-"), str(r.get("status")), minutes,
                 fmt_elapsed(r.get("elapsed")), fmt_tokens(r.get("tokens"))]
        lines.append(line(cells, _BLOCKED_MARK if r.get("status") == "blocked" else ""))
    return "\n".join(lines) + "\n"


# ---- 새 상태판: 단계 읽기와 그리기 (입출력 없음) ----

def parse_phase(text: str) -> Optional[dict]:
    """phases/<p>/index.json 글 → done · total · current · complete. 깨졌으면 None."""
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return None
    steps = data.get("steps") if isinstance(data, dict) else None
    if not isinstance(steps, list):
        return None
    steps = [s for s in steps if isinstance(s, dict)]
    done = sum(1 for s in steps if s.get("status") == "completed")
    pending = [s for s in steps if s.get("status") != "completed"]
    cur = pending[0] if pending else (steps[-1] if steps else {})
    return {"done": done, "total": len(steps), "current": str(cur.get("name") or ""),
            "complete": not pending}


def progress_bar(done: int, total: int, width: int = 5) -> str:
    filled = round(width * done / total) if total else 0
    filled = max(0, min(width, filled))
    return "▓" * filled + "░" * (width - filled)


# ---- 지휘 진행판 「지금 하는 묶음」 표 읽기 (입출력 없음) ----

_PROGRESS_HEAD_RE = re.compile(r"^## 지금 하는 묶음 — (.+)$")
_PROGRESS_MARKS = ("✅", "🟡", "🧊", "⬜", "🔴")
_PROGRESS_WIDTH = 60  # 지휘 칸에서 줄이 접히지 않는 가로 상한
_PROGRESS_RANGE_MAX = 50  # `2~7` 범위가 이보다 길면 오타로 보고 칸 하나로 둔다(바퀴가 멈추지 않게)


def _table_cells(line: str) -> List[str]:
    r"""마크다운 표 줄 → 칸들. `\|`와 백틱 안의 `|`는 칸 경계로 보지 않는다."""
    cells, cur, code, i = [], "", False, 0
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            cur += "|"
            i += 2
            continue
        if ch == "`":
            code = not code
        if ch == "|" and not code:
            cells.append(cur.strip())
            cur = ""
        else:
            cur += ch
        i += 1
    if cur.strip():
        cells.append(cur.strip())
    return cells


def _progress_mark(status: str) -> str:
    s = status.strip()
    return next((m for m in _PROGRESS_MARKS if s.startswith(m)), "❔")


def _group_mark(marks: List[str]) -> str:
    """하위 줄 상태들 → 묶은 칸 상태. 다 같으면 그것, 🔴가 있으면 🔴, 그 밖은 🟡."""
    if len(set(marks)) == 1:
        return marks[0]
    return "🔴" if "🔴" in marks else "🟡"


def parse_progress(text: str) -> Optional[dict]:
    """진행판 글 → {"title", "done", "total", "cells": [{"label", "mark", "sub": [끝, 전체] | None}]}.
    「## 지금 하는 묶음 — 이름 (설명)」 아래 첫 표를 읽는다. 순서 칸: 숫자는 한 칸, `2~7`은 칸 여럿,
    `1a`는 숫자 1 칸의 하위, 그 밖(`D17`)은 보이되 전체 수에 넣지 않는다. 못 읽으면 None."""
    lines = str(text or "").splitlines()
    start = next((i for i, l in enumerate(lines) if _PROGRESS_HEAD_RE.match(l.strip())), None)
    if start is None:
        return None
    title = _PROGRESS_HEAD_RE.match(lines[start].strip()).group(1).split(" (")[0].strip()
    rows: List[List[str]] = []
    for l in lines[start + 1:]:
        s = l.strip()
        if s.startswith("## "):
            break
        if s.startswith("|"):
            rows.append(_table_cells(s))
        elif rows:
            break
    if len(rows) < 3 or not rows[0] or rows[0][0] != "순서" or "상태" not in rows[0]:
        return None
    col = rows[0].index("상태")
    cells: List[dict] = []
    groups: Dict[str, dict] = {}
    for r in rows[2:]:  # 머리 · 구분 줄 다음
        order = r[0] if r else ""
        mark = _progress_mark(r[col]) if col < len(r) else "❔"
        rng = re.fullmatch(r"(\d+)~(\d+)", order)
        sub = re.fullmatch(r"(\d+)([a-z])", order)
        if rng and 0 <= int(rng.group(2)) - int(rng.group(1)) < _PROGRESS_RANGE_MAX:
            cells += [{"label": str(n), "mark": mark, "sub": None, "count": True}
                      for n in range(int(rng.group(1)), int(rng.group(2)) + 1)]
        elif sub:
            g = groups.get(sub.group(1))
            if g is None:
                g = groups[sub.group(1)] = {"label": sub.group(1), "marks": [], "count": True}
                cells.append(g)
            g["marks"].append(mark)
        else:
            cells.append({"label": order, "mark": mark, "sub": None, "count": bool(re.fullmatch(r"\d+", order))})
    if not cells:
        return None
    for c in cells:
        if "marks" in c:
            marks = c.pop("marks")
            c["mark"] = _group_mark(marks)
            c["sub"] = [marks.count("✅"), len(marks)]
    counted = [c for c in cells if c.pop("count")]
    return {"title": title, "done": sum(1 for c in counted if c["mark"] == "✅"), "total": len(counted),
            "cells": cells}


def progress_lines(progress: Optional[dict], width: int) -> List[str]:
    """parse_progress 결과 → 상태판 맨 위 줄들(이름 · 막대 · 끝/전체, 그 아래 칸 상태). 없으면 []."""
    if not progress:
        return []
    width = min(width, _PROGRESS_WIDTH)
    done, total = progress["done"], progress["total"]
    tail = f" {progress_bar(done, total, 8)} {done}/{total}"
    title = _plain(progress["title"])
    title = _fit(title, max(1, width - display_width(tail)))
    out = [_fit(title + tail, width)]
    for c in progress["cells"]:
        part = c["mark"] + _plain(c["label"]) + (f"({c['sub'][0]}/{c['sub'][1]})" if c.get("sub") else "")
        if len(out) > 1 and display_width(out[-1] + " " + part) <= width:
            out[-1] += " " + part
        else:
            out.append(_fit(part, width))
    return out


def pick_phase(entries) -> Optional[dict]:
    """(수정 시각, index.json 글) 목록 → 단계 칸이 보일 phase의 parse_phase 결과.
    안 끝난 것 중 수정 시각 최신, 없으면 전부 중 최신. 고를 것이 없으면 None."""
    parsed = [(mtime, p) for mtime, p in ((m, parse_phase(t)) for m, t in entries or []) if p is not None]
    if not parsed:
        return None
    pool = [x for x in parsed if not x[1]["complete"]] or parsed
    return max(pool, key=lambda x: x[0])[1]


def phase_text(entries) -> str:
    """(수정 시각, index.json 글) 목록 → 트랙 줄 단계 칸 글."""
    if not entries:
        return "-"
    p = pick_phase(entries)
    if p is None:
        return "단계 ?"
    return f"{progress_bar(p['done'], p['total'])} {p['done']}/{p['total']} {p['current']}".rstrip()


def phase_blocked(text: str) -> List[str]:
    """index.json 글 → blocked step마다 사유(앞뒤 공백 뗌, 비었으면 「사유 없음」). 깨졌거나 steps가 없으면 []."""
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return []
    steps = data.get("steps") if isinstance(data, dict) else None
    if not isinstance(steps, list):
        return []
    out = []
    for s in steps:
        if isinstance(s, dict) and s.get("status") == "blocked":
            out.append(str(s.get("blocked_reason") or "").strip() or "사유 없음")
    return out


_PHASE_HEAD_RE = re.compile(r"[▓░]+ \d+/\d+")


def sidebar_step(phase: str, minutes: int) -> str:
    """사이드바 $step 글: 막대 · 완료/전체 · 몇 분째. step 이름은 뺀다(기본 폭 26칸에서 잘려서).
    몇 분째는 상태판 트랙 줄 「n분」과 같은 값이다. 단계를 못 읽으면 몇 분째만."""
    parts = str(phase or "").split(" ")
    head = " ".join(parts[:2])
    if len(parts) >= 2 and _PHASE_HEAD_RE.fullmatch(head):
        return f"{head} {minutes}분"
    return f"{minutes}분"


SIDEBAR_W = 26  # herdr 사이드바 기본 폭


def sidebar_label(ws_label, session, name) -> str:
    """사이드바 칸 이름 「워크스페이스:세션 이름」. 세션 이름은 터미널 제목(Claude 세션 이름),
    없으면 herdr 이름, 그것도 없으면 claude. 워크스페이스 label이 없으면 세션 이름만. 폭을 넘으면 자른다."""
    who = _plain(session or "").strip() or _plain(name or "").strip() or "claude"
    ws = _plain(ws_label or "").strip()
    return _fit(f"{ws}:{who}" if ws else who, SIDEBAR_W)


_CONDUCTOR_WORD = {"idle": "쉼", "done": "쉼", "working": "일함", "blocked": "승인 창", "unknown": "?"}
_BLOCKED_WORD = "🔴 승인 창"
# 상태판 트랙 표 열 너비: 칸 · 상태 · 머문 시간(열 머리 「머문 시간」)
_BOARD_ROLE_W, _BOARD_STATE_W, _BOARD_STAY_W = 6, 11, 9


def _sgr(code: int, s: str) -> str:
    """글 조각에 색 신호를 입힌다(굵게 1 · 흐리게 2 · 빨강 31). 칸 폭에 맞춘 맨글에만 쓴다."""
    return f"\x1b[{code}m{s}\x1b[0m" if s else s


def _track_word(t: dict) -> str:
    """트랙 줄 상태말. 승인 창이 답 대기보다 먼저다."""
    state = t.get("state")
    if state == "blocked":
        return _BLOCKED_WORD
    if t.get("waiting"):
        return "답 대기"
    if state == "working":
        return "쓰는 중"
    if state in ("idle", "done"):
        return "쉼"
    return "?"


def _short_track(track: str, prefixes) -> str:
    for p in prefixes or []:
        if track.startswith(p + "-") and len(track) > len(p) + 1:
            return track[len(p) + 1:]
    return track


def _hhmm(epoch) -> str:
    return datetime.fromtimestamp(epoch).strftime("%H:%M") if epoch is not None else "-"


def _fold(parts: List[str], width: int) -> List[str]:
    """「 · 」 단위로 칸 너비에 맞춰 여러 줄로 접는다."""
    out: List[str] = []
    for part in parts:
        if out and display_width(out[-1] + " · " + part) <= width:
            out[-1] += " · " + part
        else:
            out.append(_fit(part, width))
    return out


def render_board(model: dict, width: int) -> str:
    prefixes = model.get("repo_prefixes") or []
    cond = model.get("conductor")
    word = _CONDUCTOR_WORD.get((cond or {}).get("state"), "?") if cond else "없음"
    wakes = model.get("wakes") or {}
    head = [f"지휘 {word}", f"깨움 {wakes.get('today', 0)}", f"헛깨움 {wakes.get('idle', 0)}",
            f"출력 {fmt_tokens(model.get('output_today'))}"]
    if wakes.get("unknown"):
        head.append(f"판정 못 함 {wakes['unknown']}")
    head += [_plain(w) for w in model.get("warnings") or []]
    folded = _fold(head, width)
    first = folded[0]
    styled_first = _sgr(1, "지휘") + first[2:] if first.startswith("지휘") else first
    if model.get("at") is not None:
        at = _hhmm(model.get("at")) + " 기준"
        gap = width - display_width(first) - display_width(at)
        if gap >= 1:
            styled_first += " " * gap + _sgr(2, at)
    band = progress_lines(model.get("progress"), width)  # 맨 위 전체 진행 칸(진행판 없으면 빈 목록)
    out = band + ([""] if band else []) + [styled_first] + folded[1:] + [""]  # 색이 든 줄(맨글은 모두 width 안)

    tracks = [t for t in model.get("tracks") or [] if isinstance(t, dict)]
    last_of = {str(t.get("track") or ""): i for i, t in enumerate(tracks)}  # 트랙 묶음의 마지막 줄 자리
    waits: Dict[str, List[str]] = {}  # 트랙 → 기다림 사유(처음 나온 순, 한 번씩)
    for t in tracks:
        got = waits.setdefault(str(t.get("track") or ""), [])
        blocked = t.get("blocked")
        for r in blocked if isinstance(blocked, list) else []:
            r = _plain(r)  # 바깥 글: 제어 신호 · 줄바꿈을 지워 한 줄로
            if r not in got:
                got.append(r)
    names = [_plain(_short_track(str(t.get("track") or ""), prefixes)) for t in tracks]
    phases = [_plain(t.get("phase") or "-") for t in tracks]
    if tracks:
        # 긴 이름 하나가 상태 · 머문 시간 열을 칸 밖으로 밀어내지 않게 이름 열에 상한을 둔다
        name_w = min(max([display_width(n) for n in names] + [4]) + 2,
                     max(6, width - _BOARD_ROLE_W - _BOARD_STATE_W - _BOARD_STAY_W - 3))
        fixed = name_w + _BOARD_ROLE_W + _BOARD_STATE_W
        phase_w = max(3, min(max(display_width(p) for p in phases) + 2, width - fixed - _BOARD_STAY_W))

        def row(cells) -> str:
            """이름 · 칸 · 상태 · 단계 칸을 채운 앞부분(단계는 한 칸 이상 띄운다)."""
            return (_pad(cells[0], name_w) + _pad(cells[1], _BOARD_ROLE_W) + _pad(cells[2], _BOARD_STATE_W)
                    + _pad(_fit(cells[3], phase_w - 1), phase_w))

        out.append(_sgr(2, _fit(row(["트랙", "칸", "상태", "단계"]) + "머문 시간", width)))
        for i, t in enumerate(tracks):
            track = str(t.get("track") or "")
            role = _ROLE_LABEL.get(t.get("role"), "-")
            state_word = _track_word(t)
            plain = _fit(row([names[i], role, state_word, phases[i]]) + f"{t.get('minutes', 0)}분", width)
            lead = _pad(names[i], name_w) + _pad(role, _BOARD_ROLE_W)
            if state_word == _BLOCKED_WORD and plain.startswith(lead + state_word):
                plain = lead + _sgr(31, state_word) + plain[len(lead) + len(state_word):]
            out.append(plain)
            if last_of[track] == i:
                out += [_fit(f"   ⏸ {r}", width) for r in waits[track]]
    else:
        out.append("열린 트랙 없음")

    cleanup = model.get("cleanup")
    if cleanup is None:
        out.append("정리 지휘 설정 없음")
    else:
        a, b = (list(cleanup.get("verify") or [0, 0]) + [0, 0])[:2]
        n = len(cleanup.get("worktrees") or [])
        out.append(_fit(f"정리 지울 worktree {n or '없음'} · 검사 도는 중 {a} (상한 {b})", width))

    return "\n".join(out) + "\n"


def board_frame(text: str, rows: int) -> str:
    """상태판 글 → 화면에 쓸 글. 화면 지우기 없이 줄마다 덮어쓰고, 칸 높이를 넘는 줄은 빼고, 남은 아래를 지운다."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    lines = lines[:max(rows, 0)]
    body = "".join(f"\x1b[{i};1H\x1b[2K{l}\x1b[0m" for i, l in enumerate(lines, 1))
    if len(lines) < rows:  # 칸을 다 채웠는데 아래를 지우면 마지막 줄이 지워진다(herdr 칸 실측)
        body += f"\x1b[{len(lines) + 1};1H\x1b[J"
    return body


# ---- 오른쪽 칸: 내 일과 지난 일 (입출력 없음) ----

_STRAY_ESC_RE = re.compile(r"\x1b\[[0-9;:?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]?|\x07")


def _plain(s) -> str:
    """바깥 글 → 화면에 낼 맨글. safe_term으로 거른 뒤 남은 신호(색 · 링크)와 BEL도 지운다."""
    return _STRAY_ESC_RE.sub("", safe_term(str(s if s is not None else "")))


def wait_age(minutes) -> str:
    """기다린 분 → 「n분」(60 미만) · 「n시간」(하루 미만) · 「n일」. 모두 버림. 음수 · 숫자 아님은 「0분」."""
    if isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or minutes < 0:
        return "0분"
    m = int(minutes)
    if m < 60:
        return f"{m}분"
    if m < 1440:
        return f"{m // 60}시간"
    return f"{m // 1440}일"


_PANEL_KIND = {"blocked": (0, _BLOCKED_WORD), "question": (1, "질문"), "doc": (2, "설계서"), "merge": (3, "머지")}
_PANEL_KIND_W = 11
_PANEL_KEYS_HINT = "숫자 키 = 그 줄의 Inbox 스레드 열기"


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _styled_head(left: str, right: str, width: int, extra: str = "") -> str:
    """굵은 left(+ 맨 extra) · 오른쪽 끝 흐린 right. right가 들어가지 않으면 뺀다."""
    plain = _fit(left + extra, width)
    styled = _sgr(1, left) + extra if plain == left + extra else _sgr(1, plain)
    gap = width - display_width(plain) - display_width(right)
    if right and gap >= 1:
        styled += " " * gap + _sgr(2, right)
    return styled


def render_panel(model: dict, width: int, rows: int, now: float) -> Tuple[List[str], List[Optional[str]]]:
    """board.json 모형 → (보는 칸 줄들, 숫자 키 n마다 스레드 id). 줄 수는 rows 이하.
    내 차례(급한 순) → 최근 일(최신 먼저) → 볼트와 릴리스 순으로 쌓고, 넘치면 뒤부터 자른다."""
    prefixes = model.get("repo_prefixes") or []
    finn = [f for f in model.get("finn") or [] if isinstance(f, dict)]
    tracks = [t for t in model.get("tracks") or [] if isinstance(t, dict)]
    threads = [t for t in model.get("threads") or [] if isinstance(t, dict)]
    name_of = {t.get("id"): _plain(t.get("name")) for t in threads}
    inbox = model.get("inbox") or {}
    url = inbox.get("url") if isinstance(inbox.get("url"), str) else None

    # 1. 머리
    at = model.get("at")
    right = ""
    if _num(at):
        right = f"상태판 {int((now - at) // 60)}분 전" if now - at > BAR_STALE_S else f"{_hhmm(at)} 기준"
    lines: List[str] = [_styled_head(f"내 차례 {len(finn)}", right, width)]
    if not inbox.get("ok"):
        lines.append("Inbox 없음")
    lines.append("")

    # 2. 내 차례: 종류 → 질문은 오래 기다린 것 먼저 → board.json 순서
    def order(f: dict):
        rank = _PANEL_KIND.get(f.get("kind"), (4, ""))[0]
        since = f.get("since")
        return (rank, (0, since) if f.get("kind") == "question" and _num(since) else (1, 0))

    items = sorted(finn, key=order)
    wheres = []
    for f in items:
        track = f.get("track")
        wheres.append(_plain(_short_track(str(track), prefixes)) if track else _plain(f.get("project")))
    def wait_of(f: dict) -> str:
        if f.get("kind") == "question" and _num(f.get("since")):
            return wait_age((now - f["since"]) // 60)
        if f.get("kind") == "blocked":
            return wait_age(f.get("minutes", 0))
        return ""

    waits = [wait_of(f) for f in items]
    tail_max = max([display_width(w) + 2 for w in waits] + [2])
    # 긴 어디 하나가 줄 끝(기다린 시간 · 숫자 키)을 칸 밖으로 밀어내지 않게 어디 열에 상한을 둔다
    where_w = min(max([display_width(w) for w in wheres] + [4]) + 2,
                  max(6, width - 2 - _PANEL_KIND_W - tail_max - 8))
    what_col = 2 + _PANEL_KIND_W + where_w
    row_threads: List[Optional[str]] = []
    key_rows: List[int] = []  # 숫자 키 n의 첫 줄이 lines에서 몇째 줄인지
    for f, where, wait in zip(items, wheres, waits):
        kind = f.get("kind")
        word = _PANEL_KIND.get(kind, (4, "?"))[1]
        if kind == "question":
            detail = _plain(f.get("prompt"))
        elif kind == "doc":
            n = f.get("open") or 0
            detail = _plain(f.get("name")) + (f" · 정할 것 {n}" if n else "")
        elif kind == "merge":
            detail = f"{_plain(f.get('ref'))} {_plain(f.get('title'))}"
        else:
            detail = "트랙 칸에 확인 창이 떠 있다"
        thread = f.get("thread") if isinstance(f.get("thread"), str) and f.get("thread") else None
        what = name_of.get(thread, "") if thread else ""
        if what.startswith(f"{where} · "):
            what = what[len(where) + 3:]
        second = True
        if not what:
            what, second = detail, False
        key = ""
        if thread and len(row_threads) < 9:
            row_threads.append(thread)
            key_rows.append(len(lines))
            key = str(len(row_threads))
        tail_w = display_width(wait) + 1 + max(1, len(key))
        lead = "  " + _pad(word, _PANEL_KIND_W) + _pad(where, where_w)
        what = _fit(what, max(1, width - display_width(lead) - tail_w - 1))
        fill = width - display_width(lead) - display_width(what) - tail_w
        plain = lead + what + " " * max(1, fill) + wait + " " + (key or " ")
        if display_width(plain) > width:  # 칸이 아주 좁을 때
            styled = _fit(plain, width)
        else:
            mark = _sgr(31, word) if kind == "blocked" else _sgr(1, word)
            styled = ("  " + mark + plain[2 + len(word):len(plain) - len(wait) - 1 - max(1, len(key))]
                      + _sgr(2, wait) + " " + (_sgr(2, key) if key else " "))
        if thread and url:
            styled = f"\x1b]8;;{url}#thread={_plain(thread)}\x1b\\{styled}\x1b]8;;\x1b\\"
        lines.append(styled)
        if second and detail:
            lines.append(" " * what_col + _sgr(2, _fit(detail, max(1, width - what_col))))
    if not items:
        n = len({str(t.get("track") or t.get("name") or "") for t in tracks})
        lines.append(_sgr(2, _fit(f"  없음 · 트랙 {n}개는 쓰는 중(위 상태판)" if n else "  없음", width)))

    # 3. 최근 일(최신 먼저)
    done = model.get("done_today") or {}
    lines += ["", _styled_head("최근 일", f"오늘 끝난 결정 {done.get('decisions', 0)} · 머지 {done.get('merges', 0)}",
                               width)]
    today = datetime.fromtimestamp(now).date()
    for r in reversed(model.get("recent") or []):
        rat = r.get("at") if isinstance(r, dict) else None
        if not _num(rat):
            continue
        d = datetime.fromtimestamp(rat)
        stamp = d.strftime("%H:%M") if d.date() == today else d.strftime("%m-%d %H:%M")
        parts = _plain(r.get("text")).split(" ", 1)
        plain = _fit("  " + stamp + "  " + _pad(parts[0], 6) + (parts[1] if len(parts) > 1 else ""), width)
        if plain.startswith("  " + stamp):
            plain = "  " + _sgr(2, stamp) + plain[2 + len(stamp):]
        lines.append(plain)

    # 4. 볼트와 릴리스(0인 줄은 뺀다)
    def q(v) -> str:
        return "?" if v is None else _plain(v)

    ahead = (model.get("vault") or {}).get("ahead")
    harness = model.get("harness") or {}
    behind = (model.get("dotfiles") or {}).get("behind")
    vault: List[str] = []
    if ahead != 0:
        vault.append(f"볼트 push 안 한 커밋 {q(ahead)}")
    if harness.get("unreleased") != 0:
        vault.append(f"하네스 릴리스 대기 PR {q(harness.get('unreleased'))} · 설치본 {q(harness.get('installed'))}")
    if isinstance(behind, int) and not isinstance(behind, bool) and behind > 0:
        vault.append(f"dotfiles sync 필요 · 새 커밋 {behind}")
    gh = model.get("gh") or {}
    if vault or gh.get("ok") is False:
        extra = f"  gh 실패(마지막 {_hhmm(gh.get('last_ok'))})" if gh.get("ok") is False else ""
        lines += ["", _styled_head("볼트와 릴리스", "", width, extra)]
        lines += [_fit("  " + v, width) for v in vault]

    # 5. 높이: 숫자 키가 있으면 맨 아래 줄은 안내
    # 화면에 남은 줄의 숫자 키만 돌려준다(잘린 줄의 숫자는 보이지 않으니 열리지도 않아야 한다)
    rows = max(0, rows)
    kept = [t for t, i in zip(row_threads, key_rows) if i < rows - 1]
    if not kept:
        return lines[:rows], [t for t, i in zip(row_threads, key_rows) if i < rows]
    row_threads = kept
    body = lines[:rows - 1]
    body += [""] * (rows - 1 - len(body))
    return body + [_sgr(2, _fit(_PANEL_KEYS_HINT, width))], row_threads


# ---- 상태판 판정 규칙 (입출력 없음) ----

_WORK_RES = (re.compile(r"\bseat\.py\s+track\b"), re.compile(r"\bherdr\s+pane\s+close\b"))


def transcript_events(line: str) -> list:
    """대화 기록 한 줄 → 도구 부름(tool) · 응답 끝(end) 목록. 곁가지 · assistant 밖 줄은 빈 목록."""
    try:
        obj = json.loads(line)
    except (ValueError, TypeError):
        return []
    if not isinstance(obj, dict) or obj.get("type") != "assistant" or obj.get("isSidechain"):
        return []
    at = _utc_epoch(obj.get("timestamp"))
    msg = obj.get("message")
    if at is None or not isinstance(msg, dict):
        return []
    out = []
    content = msg.get("content")
    for block in content if isinstance(content, list) else []:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            inp = block.get("input") if isinstance(block.get("input"), dict) else {}
            cmd = inp.get("command")
            out.append({"at": at, "kind": "tool", "name": str(block.get("name") or ""),
                        "command": cmd if isinstance(cmd, str) else ""})
    if msg.get("stop_reason") == "end_turn":
        out.append({"at": at, "kind": "end", "name": "", "command": ""})
    return out


def _work_tool(ev: dict) -> bool:
    if ev.get("name") == "SendMessage":
        return True
    return ev.get("name") == "Bash" and any(r.search(ev.get("command") or "") for r in _WORK_RES)


def wake_verdicts(wakes: list, events: list, readable: bool) -> dict:
    """깨움마다 그 뒤 첫 응답 끝까지의 도구로 할 일 있음 · 헛깨움 · 판정 못 함을 센다."""
    idle = unknown = 0
    evs = sorted(events, key=lambda e: e["at"])
    for w in wakes:
        if not readable:
            unknown += 1
            continue
        worked, ended = False, False
        for ev in evs:
            if ev["at"] < w:
                continue
            if ev["kind"] == "end":
                ended = True
                break
            worked = worked or _work_tool(ev)
        if worked:
            continue
        if ended:
            idle += 1
        else:
            unknown += 1
    return {"today": len(wakes), "idle": idle, "unknown": unknown}


def parse_worktrees(porcelain: str) -> list:
    """`git worktree list --porcelain` 글 → path · head · branch · locked · main 목록."""
    out: List[dict] = []
    cur: Optional[dict] = None
    for line in porcelain.splitlines():
        if not line.strip():
            cur = None
            continue
        key, _, val = line.partition(" ")
        if key == "worktree":
            cur = {"path": val, "head": None, "branch": None, "locked": False, "main": not out}
            out.append(cur)
        elif cur is None:
            continue
        elif key == "HEAD":
            cur["head"] = val
        elif key == "branch":
            cur["branch"] = val[len("refs/heads/"):] if val.startswith("refs/heads/") else val
        elif key == "locked":
            cur["locked"] = True
    return out


def head_branch(local: str, upstream_ref: Optional[str]) -> str:
    """머지된 PR을 찾을 브랜치 이름. upstream이 refs/remotes/<원격>/<이름>이면 <이름>, 아니면 로컬 이름."""
    parts = (upstream_ref or "").split("/", 3)
    if len(parts) == 4 and parts[0] == "refs" and parts[1] == "remotes" and parts[3]:
        return parts[3]
    return local


def cleanup_candidates(worktrees: list, merged: dict, dirty: set, seat_dir: str,
                       unfinished: frozenset = frozenset()) -> list:
    """주 worktree 아님 · 지휘 자리 아님 · 잠기지 않음 · 바뀐 파일 없음 · 머지된 PR 머리와 HEAD가 같음 ·
    끝나지 않은(또는 못 읽은) phase가 없음. phase 하나를 PR 둘로 내면 앞 PR 머지 뒤에도 아직 일하는 worktree다."""
    return [w for w in worktrees
            if not w.get("main") and w.get("path") != seat_dir and not w.get("locked")
            and w.get("path") not in dirty and w.get("path") not in unfinished and w.get("branch") in merged
            and merged[w["branch"]] == w.get("head")]


# 검사 수 — 하네스 hooks/lib/verify_busy.py와 같은 규칙(그 파일을 부르지 않고 규칙만 옮긴다)
_VERIFY_ALWAYS = ["pnpm verify", "pnpm run verify", "npm run verify"]
_VERIFY_TRIVIAL = {"true", "false", ":", "exit", "echo", "test", "["}
_VERIFY_HEAD = r"(?:^|[;&|(]\s*|\s-c\s+['\"]?|/|\bnode\s+)"
_VERIFY_HEAD_PATH = r"(?:^|[\s;&|(]|\s-c\s+['\"]?)"


def verify_cmds_of(harness_json_text: Optional[str]) -> List[str]:
    cmds = list(_VERIFY_ALWAYS)
    if harness_json_text is None:
        return cmds
    try:
        v = json.loads(harness_json_text).get("verify") or {}
        groups = [m for k, m in v.items() if not k.startswith("$") and isinstance(m, dict)] or [v]
    except (ValueError, AttributeError):
        return cmds
    for g in groups:
        for k, c in g.items():
            if not k.startswith("$") and isinstance(c, str) and c.strip() and c.strip() not in cmds:
                cmds.append(c.strip())
    return cmds


def _verify_hit(text: str, cmds) -> bool:
    return any(re.search((_VERIFY_HEAD_PATH if c.startswith("./") else _VERIFY_HEAD) + re.escape(c)
                         + r"(?=$|[\s;&|)'\"])", text) for c in cmds)


def verify_running(ps_rows: list, cmds: list) -> int:
    """(pid, ppid, command) 목록에서 검사 실행 수. 조상 중 검사가 있는 줄은 세지 않는다."""
    cmds = [c for c in cmds if c.split() and c.split()[0] not in _VERIFY_TRIVIAL]
    parent = {pid: ppid for pid, ppid, _ in ps_rows}
    hits = {pid for pid, _, c in ps_rows if "verify_busy.py" not in c and _verify_hit(c, cmds)}

    def under_hit(pid):
        seen, p = set(), parent.get(pid)
        while p is not None and p not in seen:
            if p in hits:
                return True
            seen.add(p)
            p = parent.get(p)
        return False

    return sum(1 for pid in hits if not under_hit(pid))


# ---- Inbox 자료 읽기 (입출력 없음) ----
# plannotator Inbox 파일은 줄마다 {"v", "seq", "at", "kind", "id", "record"}. 같은 record.id면 seq가 가장 큰 줄이 지금 값.


def inbox_question_state(record: dict, archived: bool) -> str:
    """질문 상태(plannotator 규칙 순서 그대로). 사람 몫은 open · picked."""
    def sent() -> bool:
        rev = record.get("revision") or 0
        return isinstance(rev, int) and rev > 0 and record.get("sent_revision") == rev

    if record.get("superseded_by"):
        return "superseded"
    if record.get("answered_in_reply"):
        return "answered_in_reply"
    result = record.get("action_result")
    is_action = record.get("kind") == "action"
    if is_action and isinstance(result, dict) and result.get("by") == "agent":
        return "closed"
    if archived or record.get("set_aside"):
        return "closed"
    if is_action:
        if not result:
            return "open"
        return "sent" if sent() else "picked"
    if record.get("answer") is None:
        return "open"
    return "sent" if sent() else "picked"


_INBOX_MINE = ("open", "picked")


def _inbox_rows(lines) -> Tuple[Dict[str, List[dict]], int]:
    """줄들 → (record.id → seq 순 줄 목록, 깨진 줄 수). 깨진 줄: JSON 아님 · dict 아님 · record · record.id 없음."""
    rows: Dict[str, List[dict]] = {}
    bad = 0
    for line in lines:
        if not str(line).strip():
            continue
        try:
            obj = json.loads(line)
        except (ValueError, TypeError):
            bad += 1
            continue
        rec = obj.get("record") if isinstance(obj, dict) else None
        if not isinstance(rec, dict) or not rec.get("id"):
            bad += 1
            continue
        seq = obj.get("seq")
        obj["seq"] = seq if isinstance(seq, int) and not isinstance(seq, bool) else 0
        rows.setdefault(str(rec["id"]), []).append(obj)
    for v in rows.values():
        v.sort(key=lambda o: o["seq"])
    return rows, bad


def inbox_project(project_text, message_lines, question_lines, pull_lines) -> Tuple[Optional[dict], List[dict], int]:
    """Inbox 프로젝트 폴더 하나의 글 → (프로젝트 {name, root} 또는 None, 스레드 목록, 깨진 줄 수)."""
    proj_rows, _ = _inbox_rows(str(project_text or "").splitlines())
    project = None
    if proj_rows:
        rec = max((v[-1] for v in proj_rows.values()), key=lambda o: o["seq"])["record"]
        project = {"name": rec.get("name"), "root": rec.get("root")}
    msgs, bad_m = _inbox_rows(message_lines)
    qs, bad_q = _inbox_rows(question_lines)
    pulls, bad_p = _inbox_rows(pull_lines)

    by_thread: Dict[str, List[str]] = {}
    for mid, rows in msgs.items():
        by_thread.setdefault(str(rows[-1]["record"].get("thread_id") or mid), []).append(mid)

    archive: Dict[str, Tuple[int, Optional[float]]] = {}  # 스레드 → (보관 줄 seq, 보관 줄 시각)
    for th in by_thread:
        cur = None
        prev = None
        for o in msgs.get(th, []):
            r = o["record"].get("resolved_at")
            if prev is None and r is not None:
                cur = (o["seq"], _utc_epoch(o.get("at")))
            prev = r
        if cur is not None and prev is not None:
            archive[th] = cur

    q_of: Dict[str, List[Tuple[str, str]]] = {}  # 메시지 → [(질문 id, 상태)]
    q_info: Dict[str, dict] = {}
    for qid, rows in qs.items():
        rec = rows[-1]["record"]
        mid = str(rec.get("message_id") or "")
        if mid not in msgs:
            continue
        th = str(msgs[mid][-1]["record"].get("thread_id") or mid)
        arch = archive.get(th)
        archived = arch is not None and msgs[mid][0]["seq"] < arch[0]
        state = inbox_question_state(rec, archived)
        closed_at = None
        if state not in _INBOX_MINE:
            by_agent = rec.get("kind") == "action" and (rec.get("action_result") or {}).get("by") == "agent"
            by_archive = archived and state == "closed" and not by_agent  # 보관으로 닫힘: 보관 줄 시각
            closed_at = arch[1] if by_archive else _utc_epoch(rows[-1].get("at"))
        q_info[qid] = {"thread": th, "rec": rec, "state": state, "since": _utc_epoch(rows[0].get("at")),
                       "closed_at": closed_at}
        q_of.setdefault(mid, []).append((qid, state))

    threads: List[dict] = []
    for th, mids in by_thread.items():
        recs = [msgs[m][-1]["record"] for m in mids]
        root = msgs[th][-1]["record"] if th in msgs else {}
        mine = [(qid, i) for qid, i in q_info.items() if i["thread"] == th and i["state"] in _INBOX_MINE]
        done = [i for i in q_info.values() if i["thread"] == th and i["state"] not in _INBOX_MINE]
        opened = sorted(({"id": qid, "prompt": i["rec"].get("prompt"), "since": i["since"],
                          "stopped": bool(i["rec"].get("stopped"))} for qid, i in mine),
                        key=lambda o: (o["since"] is None, o["since"] or 0))
        closed = [i["closed_at"] for i in done if i["closed_at"] is not None]
        picked = [e for e in (_utc_epoch(i["rec"].get("picked_at")) for i in done) if e is not None]
        created = {r.get("id"): _utc_epoch(r.get("created_at")) for r in recs}
        people = [created[r.get("id")] for r in recs
                  if (r.get("author") or {}).get("kind") == "person" and created[r.get("id")] is not None]
        doc = None
        best = None
        for r in recs:
            at = created[r.get("id")]
            md = [a for a in r.get("attachments") or [] if isinstance(a, dict) and a.get("kind") == "markdown"]
            if (r.get("author") or {}).get("kind") != "agent" or not md or at is None:
                continue
            if any(p > at for p in people):
                continue
            if best is None or at > best:
                best = at
                n = sum(1 for _, st in q_of.get(r.get("id"), []) if st in _INBOX_MINE)
                doc = {"name": md[0].get("name"), "open": n}
        paths: List[str] = []
        for r in recs:
            for a in r.get("attachments") or []:
                p = a.get("path") if isinstance(a, dict) else None
                if isinstance(p, str) and p not in paths:
                    paths.append(p)
        prs = [rows[-1]["record"] for rows in sorted(pulls.values(), key=lambda v: v[0]["seq"])
               if rows[-1]["record"].get("thread_id") == th]
        lasts = [e for e in created.values() if e is not None]
        threads.append({
            "id": th,
            "name": str(root.get("thread_name") or root.get("subject") or ""),
            "last_at": max(lasts) if lasts else None,
            "open": opened,
            "closed_at": max(closed) if closed else None,
            "picked": picked,
            "doc": doc,
            "pulls": [{"ref": p.get("pull"), "title": p.get("title"), "state": p.get("state"), "head": p.get("head")}
                      for p in prs],
            "paths": paths,
        })
    return project, threads, bad_m + bad_q + bad_p


track_short = _short_track  # 트랙 이름 → 짧은 이름(레포 이름 앞머리를 뗀 것). 스레드 잇기 · 칸 그리기가 같이 쓴다


def link_threads(projects: List[dict], tracks: List[dict]) -> Dict[str, str]:
    """Inbox 스레드 id → 트랙 이름. 트랙 하나 = 스레드 하나(ADR-003).
    같은 레포 프로젝트(root == 트랙 repo, 끝 / 뗌)의 트랙만 후보로, 스레드마다 ① 이름 앞머리 「<짧은 이름> · 」
    ② PR 머리 브랜치 == 트랙 브랜치 ③ 첨부 경로가 트랙 worktree 안 순으로 보고, 단계마다 tracks 순서의 첫 트랙."""
    def bare(p) -> str:
        return str(p).rstrip("/") if isinstance(p, str) else ""

    rules = (
        lambda th, t: str(th.get("name") or "").startswith(f"{t.get('short')} · "),
        lambda th, t: t.get("branch") is not None
        and any(isinstance(p, dict) and p.get("head") == t.get("branch") for p in th.get("pulls") or []),
        lambda th, t: bool(bare(t.get("worktree")))
        and any(isinstance(x, str) and (x == bare(t.get("worktree")) or x.startswith(bare(t.get("worktree")) + "/"))
                for x in th.get("paths") or []),
    )
    out: Dict[str, str] = {}
    for proj in projects or []:
        info = proj.get("project") if isinstance(proj, dict) else None
        if not isinstance(info, dict) or not bare(info.get("root")):
            continue
        cands = [t for t in tracks or [] if isinstance(t, dict) and bare(t.get("repo")) == bare(info.get("root"))]
        for th in proj.get("threads") or []:
            if not isinstance(th, dict):
                continue
            hit = next((t for rule in rules for t in cands if rule(th, t)), None)
            if hit is not None:
                out[str(th.get("id"))] = str(hit.get("track"))
    return out


# ---- 최근 일 · 릴리스 재료 (입출력 없음) ----

def count_newer(shas: List[str], sha: Optional[str]) -> Optional[int]:
    """최신부터 늘어선 sha 목록에서 sha(같은 것)의 자리 = 그보다 새 커밋 수. 없거나 sha가 None이면 None."""
    if sha is None or sha not in shas:
        return None
    return shas.index(sha)


def count_first_parent(commits, sha: Optional[str]) -> Optional[int]:
    """gh api 커밋 목록(최신부터, 항목마다 sha · parents)에서 첫 항목부터 첫 부모를 따라 sha까지 걸음 수.
    머지 커밋 하나가 데려온 브랜치 커밋은 세지 않는다. sha가 None · 빈 목록 · 목록 밖 · 꼴이 틀림 · 고리면 None."""
    if sha is None or not isinstance(commits, list) or not commits:
        return None
    by_sha = {c.get("sha"): c for c in commits if isinstance(c, dict) and c.get("sha")}
    cur = commits[0]
    for steps in range(len(commits)):  # 걸음 수를 목록 길이로 막는다(고리에서 끝없이 돌지 않게)
        if not isinstance(cur, dict):
            return None
        if cur.get("sha") == sha:
            return steps
        parents = cur.get("parents")
        first = parents[0] if isinstance(parents, list) and parents else None
        nxt = first.get("sha") if isinstance(first, dict) else None
        if not nxt or nxt not in by_sha:
            return None
        cur = by_sha[nxt]
    return None


def _name_role(name: str) -> Tuple[str, Optional[str]]:
    """칸 이름 <트랙>-verify|impl|impl<숫자> → (트랙, 역할 글). 역할이 없으면 (이름, None)."""
    m = re.search(r"-(verify|impl)\d*$", name)
    if m and (m.group(1) == "impl" or m.end(1) == len(name)):  # 숫자 꼬리는 구현만(둘째 구현 세션 -impl2)
        return name[:m.start()], _ROLE_LABEL[m.group(1)]
    return name, None


def recent_lines(wakes, ledger, merged, prefixes, n: int = 6) -> List[dict]:
    """깨움 기록 · 장부 · 머지 목록 → {at, text} 시각 순(같은 시각은 들어온 순) 마지막 n개. 시각을 못 읽는 줄은 건너뛴다."""
    rows: List[Tuple[float, str]] = []

    def who(name) -> str:
        track, role = _name_role(str(name or ""))
        return " ".join(x for x in (_short_track(track, prefixes), role) if x)

    for w in wakes or []:
        if not isinstance(w, dict) or w.get("kind") != "delivered":
            continue
        at = _epoch_of(w.get("at"))
        if at is None:
            continue
        if w.get("wake") == "cleanup":
            rows.append((at, f"정리 깨움 {w.get('repo')} {os.path.basename(str(w.get('path') or '').rstrip('/'))}"))
            continue
        if "wake" in w or not isinstance(w.get("entries"), list):
            continue
        for e in w["entries"]:
            if isinstance(e, dict):
                rows.append((at, f"깨움 {who(e.get('name'))} {e.get('state')} {e.get('minutes', 0)}분"))
    for r in ledger or []:
        if not isinstance(r, dict):
            continue
        if r.get("kind") == "start" and r.get("role") in _ROLE_LABEL:
            at = _epoch_of(r.get("started_at"))
            if at is not None:
                short = _short_track(str(r.get("track") or _name_role(str(r.get("name") or ""))[0]), prefixes)
                rows.append((at, f"시작 {short} {_ROLE_LABEL[r['role']]}"))
        elif r.get("kind") == "close":
            at = _epoch_of(r.get("closed_at"))
            if at is not None:
                rows.append((at, f"닫힘 {who(r.get('name'))} {fmt_elapsed(r.get('elapsed_s'))}"))
    for m in merged or []:
        at = m.get("merged_at") if isinstance(m, dict) else None
        if isinstance(at, (int, float)) and not isinstance(at, bool):
            rows.append((float(at), f"머지 {m.get('repo')}#{m.get('number')} {m.get('title')}"))
    rows.sort(key=lambda x: x[0])  # 안정 정렬: 같은 시각은 들어온 순
    return [{"at": at, "text": text} for at, text in rows[-n:]] if n > 0 else []


# ---- 지휘 입력 줄 판정 (입출력 없음) ----

_ESC_RE = re.compile(r"\x1b(?:\[([0-9;:?]*)([@-~])|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")
_RULE_RE = re.compile(r"─{3,}")


def _sgr_dim(params: str, dim: bool) -> bool:
    """SGR 파라미터를 읽어 흐림 여부를 돌려준다. 색 지정(38 · 48 · 58) 안의 숫자는 흐림 판정에 쓰지 않는다."""
    parts = params.split(";")  # : 가 든 파라미터(콜론 묶음)는 통째로 하나 — 흐림도 끔도 아니고 뒤를 건너뛰지도 않는다
    i = 0
    while i < len(parts):
        p = parts[i]
        if p in ("38", "48", "58") and i + 1 < len(parts):
            i += {"5": 3, "2": 5}.get(parts[i + 1], 1)  # 5;n · 2;r;g;b 를 건너뛴다
            continue
        if p in ("", "0", "22"):
            dim = False
        elif p == "2":
            dim = True
        i += 1
    return dim


def _cells(raw: str, dim: bool) -> Tuple[List[Tuple[str, bool]], bool]:
    """한 줄의 보이는 글자와 흐림 여부. SGR 2로 흐림을 켜고 0 · 22(또는 빈 SGR)로 끈다."""
    out: List[Tuple[str, bool]] = []
    pos = 0
    for m in _ESC_RE.finditer(raw):
        out += [(c, dim) for c in raw[pos:m.start()] if c != "\r"]
        pos = m.end()
        if m.group(2) == "m":
            dim = _sgr_dim(m.group(1) or "", dim)
    out += [(c, dim) for c in raw[pos:] if c != "\r"]
    return out, dim


def input_state(screen: str) -> str:
    """Claude 화면 글(ANSI)에서 입력창 상태: "empty" · "draft" · "unknown"."""
    raws = screen.split("\n")
    plains = [_ESC_RE.sub("", r).replace("\r", "") for r in raws]
    is_rule = [bool(_RULE_RE.fullmatch(p.strip())) for p in plains]
    found = None
    for i, p in enumerate(plains):
        if not p.lstrip().startswith("❯"):
            continue
        above = next((j for j in range(i - 1, -1, -1) if plains[j].strip()), None)
        if above is not None and is_rule[above]:
            found = i
    if found is None:
        return "unknown"
    dim = False
    for k in range(found, len(raws)):
        if k > found and is_rule[k]:
            break
        cells, dim = _cells(raws[k], dim)
        if k == found:  # ❯와 바로 뒤 공백 하나 다음부터
            while cells and cells[0][0].isspace():
                cells.pop(0)
            cells = cells[1:]
            if cells and cells[0][0].isspace():
                cells = cells[1:]
        if any(not d and not c.isspace() for c, d in cells):
            return "draft"
    return "empty"


# ---- 셸: herdr · 파일 · 시계 (여기부터 입출력이 있다) ----

SEAT_LABEL = "seat"
TAB_COMMAND, TAB_BACK = "지휘", "뒤"  # 트랙 탭은 트랙을 열 때 트랙 이름으로 생긴다
ROLES = ("verify", "impl")
NAME_RE = re.compile(r"[a-z][a-z0-9_-]{0,31}")


class HerdrError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code


class Herdr:
    """herdr CLI 부르기. session이 있으면 늘 `--session`을 붙인다."""

    def __init__(self, session: Optional[str], timeout_s: float = 10.0):
        self.session = session
        self.timeout_s = timeout_s

    def _run(self, args) -> subprocess.CompletedProcess:
        cmd = ["herdr"] + (["--session", self.session] if self.session else []) + list(args)
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout_s)
        except subprocess.TimeoutExpired:
            raise HerdrError("timeout", f"herdr {' '.join(args[:2])}가 {self.timeout_s:g}초 안에 끝나지 않았다")

    def text(self, *args: str) -> str:
        """결과가 JSON이 아닌 명령(pane read · agent read): 성공하면 stdout 그대로."""
        r = self._run(args)
        if r.returncode == 0:
            return r.stdout
        try:
            err = json.loads(r.stdout or r.stderr).get("error") or {}
            code = str(err.get("code"))
        except (ValueError, AttributeError):
            code = "herdr_failed"
        raise HerdrError(code, (r.stderr or r.stdout).strip()[:300])

    def __call__(self, *args: str) -> Any:
        r = self._run(args)
        data = None
        for text in (r.stdout, r.stderr):
            try:
                data = json.loads(text)
                break
            except ValueError:
                continue
        if r.returncode == 0 and isinstance(data, dict) and "result" in data:
            return data["result"]
        if r.returncode == 0 and not r.stdout.strip():  # pane run처럼 성공하면 아무것도 안 쓰는 명령
            return {}
        err = data.get("error") if isinstance(data, dict) else None
        if isinstance(err, dict):
            raise HerdrError(str(err.get("code")), str(err.get("message", "")))
        raise HerdrError("herdr_failed", (r.stderr or r.stdout).strip()[:300])


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _state_dir() -> str:
    return os.environ.get("SEAT_STATE_DIR") or os.path.expanduser("~/.local/state/herdr-seat")


def _claude_json_path() -> str:
    return os.environ.get("SEAT_CLAUDE_JSON") or os.path.expanduser("~/.claude.json")


def _append_jsonl(path: str, obj: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def _ledger_start(name, track, role, session_id, cwd, pane_id) -> None:
    _append_jsonl(os.path.join(_state_dir(), "tracks.jsonl"), {
        "kind": "start", "name": name, "track": track, "role": role, "session_id": session_id,
        "cwd": cwd, "pane_id": pane_id, "started_at": _now_iso(),
    })


def _warn(msg: str) -> None:
    print(f"seat: {msg}", file=sys.stderr)


def _seat_workspace(h: Herdr) -> Optional[str]:
    for w in h("workspace", "list").get("workspaces", []):
        if w.get("label") == SEAT_LABEL:
            return w.get("workspace_id")
    return None


def write_trust(folder: str) -> bool:
    """신뢰 파일에 folder의 신뢰 값을 쓴다(백업 → 임시 파일 → 이름 바꾸기 → 다시 읽어 확인).

    쓸 것이 없거나 성공하면 True, 실패하면 경고를 쓰고 False. 깨진 파일은 건드리지 않는다.
    """
    path = os.path.realpath(_claude_json_path())  # 링크면 링크가 가리키는 파일을 바꾼다
    try:
        with open(path, encoding="utf-8") as f:
            original = f.read()
            read_stat = os.fstat(f.fileno())
        new = set_trust(original, folder)
    except (OSError, ValueError) as e:
        _warn(f"신뢰 실패: {path}를 읽지 못했다({e}). 파일은 그대로 둔다")
        return False
    if new is None:
        return True
    backup_dir = os.path.join(_state_dir(), "backup")
    tmp = None
    try:
        os.makedirs(backup_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = os.path.join(backup_dir, "claude.json." + stamp)
        # 같은 초 백업은 지금 있는 것 중 가장 큰 번호 다음을 쓴다(지워진 번호를 다시 쓰면 시각 순이 꼬인다)
        used = [int(m.group(2) or 0) for m in map(_BACKUP_RE.match, os.listdir(backup_dir))
                if m and m.group(1) == stamp]
        n = max(used) + 1 if used else 0
        backup = f"{base}-{n}" if n else base
        while True:  # 이미 있는 백업은 덮지 않는다
            try:
                fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                break
            except FileExistsError:
                n += 1
                backup = f"{base}-{n}"
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(original)
        mode = os.stat(path).st_mode & 0o7777
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".claude.json.seat-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            os.fchmod(f.fileno(), mode)
            f.write(new)
        now_stat = os.stat(path)
        if (now_stat.st_size, now_stat.st_mtime_ns) != (read_stat.st_size, read_stat.st_mtime_ns):
            _warn(f"신뢰 실패: 읽은 뒤 {path}가 바뀌었다. 덮지 않는다")
            os.unlink(tmp)
            return False
        os.replace(tmp, path)
        tmp = None
        with open(path, encoding="utf-8") as f:
            reread = f.read()
    except (OSError, ValueError) as e:  # ValueError: 인코딩할 수 없는 글자 등
        _warn(f"신뢰 실패: 쓰기 중 오류({e.__class__.__name__}: {e})")
        return False
    finally:
        if tmp is not None and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
    if not trust_only_changed(original, reread, folder):
        _warn(f"신뢰 실패: 다시 읽은 {path}에 신뢰 값 말고도 바뀐 것이 있다. 백업: {backup}")
        return False
    for name in backups_to_delete(os.listdir(backup_dir), TRUST_BACKUP_KEEP):
        try:
            os.unlink(os.path.join(backup_dir, name))
        except OSError:
            pass
    return True


# 지휘의 herdr 이름 = Claude 세션 이름(-n). 꺼진 옛 원격 세션 `conductor`와 겹치지 않게 고유하게 둔다
CONDUCTOR = "conductor-seat"


# 지휘 탭 칸 비율(PRD 「결정」 seat-layout). `pane split --ratio r`이면 원래 칸이 r을 갖는다
UP_CONDUCTOR_SPLIT = 0.5  # 왼쪽 지휘 50 : 오른쪽 열 50
UP_BOARD_RATIO = 0.25  # 오른쪽 열에서 위 상태판 25 : 아래 보는 칸 75


def cmd_up(h: Herdr, a) -> int:
    cwd = os.path.realpath(a.cwd)
    if _seat_workspace(h) is not None:
        _warn("seat 워크스페이스가 이미 있다")
        return 2
    created = h("workspace", "create", "--label", SEAT_LABEL, "--cwd", cwd, "--no-focus")
    ws = created["workspace"]["workspace_id"]
    root_pane = created["root_pane"]["pane_id"]
    h("tab", "rename", created["tab"]["tab_id"], TAB_COMMAND)
    h("tab", "create", "--workspace", ws, "--label", TAB_BACK, "--cwd", cwd, "--no-focus")
    # 오른쪽 열을 먼저 떼어야 지휘 칸이 영역 높이 전체를 갖는다. 다음에 오른쪽 열 아래를 보는 칸으로
    board_pane = h("pane", "split", root_pane, "--direction", "right", "--ratio", f"{UP_CONDUCTOR_SPLIT:g}",
                   "--cwd", cwd, "--no-focus")["pane"]["pane_id"]
    view_pane = h("pane", "split", board_pane, "--direction", "down", "--ratio", f"{UP_BOARD_RATIO:g}",
                  "--cwd", cwd, "--no-focus")["pane"]["pane_id"]
    board_cmd = " ".join(shlex.quote(x) for x in [
        sys.executable, os.path.abspath(__file__), "board", "--conductor", a.conductor,
        "--timeout-min", f"{a.timeout_min:g}", "--interval", f"{a.interval:g}",
        "--gh-interval", f"{a.gh_interval:g}"])
    h("pane", "run", board_pane, board_cmd)
    h("pane", "run", view_pane, " ".join(shlex.quote(x) for x in [sys.executable, os.path.abspath(__file__), "view"]))
    sid = str(uuid.uuid4())
    not_ready = False
    try:
        h("agent", "start", a.conductor, "--kind", "claude", "--pane", root_pane, "--",
          "--session-id", sid, "-n", a.conductor, *a.claude_args)
    except HerdrError as e:
        if e.code != "agent_not_ready":
            raise
        not_ready = True
    _ledger_start(a.conductor, None, "conductor", sid, cwd, root_pane)
    if not_ready:
        print(f"지휘 칸 {root_pane}이 시작 중 막혔다. 그 칸을 확인해 달라")
        return 3
    print(f"seat 준비: 지휘 {root_pane} · 상태판 {board_pane} · 보는 칸 {view_pane}")
    return 0


def _track_name(track: str, role: str, claude_args: List[str]) -> str:
    """herdr 칸 이름. 구현은 claude 인자 -n이 <트랙>-impl<숫자>면 그 이름(같은 트랙 둘째 구현 세션), 아니면 <트랙>-<역할>."""
    n = None
    for i, x in enumerate(claude_args):
        if x in ("-n", "--name") and i + 1 < len(claude_args):
            n = claude_args[i + 1]
        elif x.startswith("--name="):
            n = x[len("--name="):]
    if role == "impl" and n and re.fullmatch(re.escape(f"{track}-impl") + r"\d+", n):
        return n
    return f"{track}-{role}"


def cmd_track(h: Herdr, a) -> int:
    name = _track_name(a.track, a.role, a.claude_args)
    cwd = os.path.realpath(a.cwd)
    ws = _seat_workspace(h)
    if ws is None:
        _warn("seat 워크스페이스가 없다. seat up을 먼저 부른다")
        return 2
    # 이름 검사는 탭을 만들기 전에 한다
    agents = h("agent", "list").get("agents", [])
    if any(ag.get("name") == name for ag in agents):
        _warn(f"{name} 에이전트가 이미 있다")
        return 2
    # 트랙 탭 = seat 워크스페이스에서 라벨이 트랙 이름인 탭
    tab = next((t.get("tab_id") for t in h("tab", "list", "--workspace", ws).get("tabs", [])
                if t.get("label") == a.track), None)
    if tab is None and a.role == "impl":
        _warn(f"「{a.track}」 탭이 없다. 검증을 먼저 띄운다")
        return 2

    trust_ok = write_trust(cwd)

    created_tab = None
    if tab is None:  # 검증, 트랙 탭 없음: 새 탭의 첫 칸에 띄운다(더 나누지 않는다)
        created = h("tab", "create", "--workspace", ws, "--label", a.track, "--cwd", cwd, "--no-focus")
        created_tab = created["tab"]["tab_id"]
        new_pane = created["root_pane"]["pane_id"]
    else:
        panes = [p for p in h("pane", "list", "--workspace", ws).get("panes", []) if p.get("tab_id") == tab]
        if a.role == "impl":  # 같은 트랙 검증 칸(없으면 탭 첫 칸)의 오른쪽 반
            vpane = next((ag.get("pane_id") for ag in agents if ag.get("name") == f"{a.track}-verify"), None)
            base = vpane if vpane in {p.get("pane_id") for p in panes} else panes[0]["pane_id"]
            new_pane = h("pane", "split", base, "--direction", "right", "--ratio", "0.5", "--cwd", cwd,
                         "--no-focus")["pane"]["pane_id"]
        else:  # 다시 연 검증(드문 일): 지금 나누기 규칙, 자리는 맞추지 않는다
            direction = "right" if len(panes) % 2 == 1 else "down"
            new_pane = h("pane", "split", panes[-1]["pane_id"], "--direction", direction, "--cwd", cwd,
                         "--no-focus")["pane"]["pane_id"]
    sid = str(uuid.uuid4())
    not_ready = False
    try:
        h("agent", "start", name, "--kind", "claude", "--pane", new_pane, "--",
          "--session-id", sid, *a.claude_args)
    except HerdrError as e:
        if e.code != "agent_not_ready":
            if created_tab is not None:
                _warn(f"{name} 시작 실패({e}). 이 명령이 만든 탭 {created_tab}을 닫는다")
                try:
                    h("tab", "close", created_tab)
                except HerdrError as close_err:
                    _warn(f"탭 {created_tab} 닫기 실패({close_err})")
                return 1
            _warn(f"{name} 시작 실패({e}). 이 명령이 만든 칸 {new_pane}을 닫는다")
            try:
                h("pane", "close", new_pane)
            except HerdrError as close_err:
                _warn(f"칸 {new_pane} 닫기 실패({close_err})")
            return 1
        not_ready = True
        print(f"{new_pane}에서 확인 필요: {name}이 시작 중 막혔다"
              + (". 프롬프트는 넣지 않았다" if a.prompt else ""))
    if not not_ready and a.prompt:
        try:
            h("agent", "prompt", name, a.prompt)
        except HerdrError as e:
            _warn(f"{name}에 프롬프트를 넣지 못했다({e})")
    _ledger_start(name, a.track, a.role, sid, cwd, new_pane)
    if not trust_ok:
        return 4
    if not_ready:
        return 3
    print(f"{name} 띄움: {new_pane}")
    return 0


def _projects_dir() -> str:
    return os.environ.get("SEAT_CLAUDE_PROJECTS") or os.path.expanduser("~/.claude/projects")


def _read_lines(path: str) -> List[str]:
    try:
        # 못 읽는 바이트는 대체 글자로: 그 줄만 JSON이 아니게 되어 건너뛰고 다른 줄은 그대로 쓴다
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except OSError:
        return []


class _Transcript(_Tally):
    """대화 기록 하나의 이어 읽기 상태: 읽은 바이트 위치 + 응답 모음(_Tally와 같은 규칙)."""

    def __init__(self):
        super().__init__()
        self.pos = 0
        self.events: List[dict] = []  # 도구 부름 · 응답 끝(헛깨움 판정용)

    def add(self, line) -> None:
        super().add(line)
        self.events.extend(transcript_events(line))

    def feed(self, path: str) -> None:
        size = os.path.getsize(path)
        if size < self.pos:  # 줄어들었으면 처음부터
            self.__init__()
        if size == self.pos:
            return
        with open(path, "rb") as f:
            f.seek(self.pos)
            chunk = f.read()
        end = chunk.rfind(b"\n")
        if end < 0:  # 줄바꿈 없는 끝 줄은 완성된 뒤 센다
            return
        self.pos += end + 1
        for raw in chunk[:end].split(b"\n"):
            try:
                self.add(raw.decode("utf-8"))
            except UnicodeDecodeError:
                continue


META_TTL_MS = 60000  # 칸 메타데이터가 이 시간 뒤 사라진다(상태판이 멈추면 사이드바도 비워진다)
META_REFRESH_S = 30  # 값이 같아도 이 간격으로 다시 보고해 TTL 안에 둔다


class BoardLoop:
    """상태판 한 바퀴: herdr 읽기 → 판정 → 알림 · 깨우기 · 기록 → 그리기."""

    def __init__(self, h: Herdr, conductor: str, timeout_min: float, gh_interval: float = 300):
        self.h = h
        self.gh_interval = gh_interval
        self._gh: Optional[dict] = None  # 마지막 gh_scan 결과(메모리에만)
        self._gh_at: Optional[float] = None
        self._gh_thread: Optional[threading.Thread] = None
        self._meta: Dict[str, Tuple[tuple, float]] = {}  # 칸 → (지난 보고 값, 보고 시각)
        self._cleanup_sig: Optional[tuple] = None  # (경로, 종류, 이유) 같은 이유가 이어지면 한 번만 쓴다
        self._inbox_cache: dict = {}  # Inbox 폴더 → (네 파일 표식, 읽은 결과)
        self._repo_of: Dict[str, Optional[str]] = {}  # worktree → 레포 경로(git 공통 폴더의 부모)
        self._seen_q: set = set()  # 본 Stopped 질문 id
        self._first_q = True  # 첫 바퀴는 이미 있던 질문으로 울리지 않는다
        self._blocked_prev: set = set()  # 지난 바퀴 blocked step이 있던 트랙
        self._unblocked_at: Dict[str, float] = {}  # 트랙 → blocked가 풀린 것을 본 바퀴 시각
        self.conductor = conductor
        self.timeout_min = timeout_min
        self.board = Board(conductor, timeout_s=timeout_min * 60)
        self.state = _state_dir()
        self.ledger_path = os.path.join(self.state, "tracks.jsonl")
        self.wake_path = os.path.join(self.state, "wake.jsonl")
        self.notify_log = os.environ.get("SEAT_NOTIFY_LOG")
        self._transcripts: Dict[str, _Transcript] = {}
        self._procs: List[Tuple[str, subprocess.Popen]] = []
        # 켤 때 이미 깨운 worktree를 다시 채운다: 다시 켜도 같은 경로로 두 번 깨우지 않는다
        self._woken = {r.get("path") for r in _json_lines(_read_lines(self.wake_path))
                       if r.get("kind") == "delivered" and r.get("wake") == "cleanup" and r.get("path")}

    # ── 알림 ──
    def _notify(self, title: str, body: str, warnings: List[str]) -> None:
        if self.notify_log:
            _append_jsonl(self.notify_log, {"at": _now_iso(), "title": title, "body": body})
            return
        try:
            # 제목 · 본문은 스크립트 글에 끼우지 않고 인자로 넘긴다
            self._procs.append(("osascript", subprocess.Popen(
                ["osascript", "-e", "on run argv",
                 "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
                 "-e", "end run", title, body],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)))
            self._procs.append(("afplay", subprocess.Popen(
                ["afplay", "/System/Library/Sounds/Glass.aiff"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)))
        except OSError as e:
            warnings.append(f"알림 실패({e.__class__.__name__})")

    def _reap(self, warnings: List[str]) -> None:
        alive = []
        for kind, p in self._procs:
            rc = p.poll()
            if rc is None:
                alive.append((kind, p))
            elif rc != 0 and kind == "osascript":
                warnings.append(f"알림 실패(osascript {rc})")
        self._procs = alive

    # ── 토큰 ──
    def _tokens(self, start: Optional[dict], day_start=None) -> tuple:
        """(total, last_ts). 대화 기록이 없으면 (None, None). 늘어난 만큼만 이어 읽는다."""
        if not start or not isinstance(start.get("session_id"), str) or not isinstance(start.get("cwd"), str):
            return None, None
        path = os.path.join(_projects_dir(), project_dir(start["cwd"]), f"{start['session_id']}.jsonl")
        tr = self._transcripts.setdefault(path, _Transcript())
        try:
            tr.feed(path)
        except OSError:
            self._transcripts.pop(path, None)
            return None, None
        return tr.totals(day_start)

    # ── gh 조회 (뒤에서: 레포 넷에 4초쯤 걸려 바퀴를 멈추지 않게) ──
    def _gh_poll(self, conf: Optional[dict], now: float) -> None:
        if conf is None:
            return
        th = self._gh_thread
        if th is not None:
            if th.is_alive():
                return
            self._gh_thread = None
        if self._gh_at is not None and now - self._gh_at < self.gh_interval:
            return
        self._gh_at = now
        prev = self._gh

        def run():
            try:
                self._gh = gh_scan(conf, prev, now)
            except Exception:  # noqa: BLE001 — 뒤 조회가 죽어도 상태판은 돈다. 실패로 보인다
                self._gh = _gh_failed(prev)

        self._gh_thread = threading.Thread(target=run, daemon=True)
        self._gh_thread.start()

    # ── 한 바퀴 ──
    def once(self, now: float, width: int = 80) -> str:
        """한 바퀴를 돌고 그린 글을 돌려준다. 뜻밖의 예외는 밖으로 내지 않고 머리줄 경고로 그린다."""
        try:
            return self._once(now, width)
        except Exception as e:  # noqa: BLE001 — 상태판은 죽지 않고 다음 바퀴에 처음부터 다시 돈다
            return render_board(self._bare_model(now, [f"상태판 오류({e.__class__.__name__})"]), width)

    def _bare_model(self, now: float, warnings: List[str]) -> dict:
        return {"at": now, "conductor": None, "wakes": {"today": 0, "idle": 0, "unknown": 0},
                "output_today": None, "warnings": warnings, "repo_prefixes": [], "projects": [], "finn": [],
                "tracks": [], "threads": [], "done_today": {"decisions": 0, "merges": 0},
                "inbox": {"ok": False, "url": None}, "cleanup": None, "gh": {"ok": True, "last_ok": None}}

    @staticmethod
    def _phase(cwd) -> str:
        return track_phase(cwd)["text"]

    def _wakes_today(self, now: float) -> List[float]:
        """오늘(로컬 자정 뒤) 넣은 timeout 깨움 시각들. cleanup 깨움(wake 키 있음)은 빼고 센다."""
        mid = local_midnight(now)
        out = []
        for r in _json_lines(_read_lines(self.wake_path)):
            at = _epoch_of(r.get("at"))
            if r.get("kind") == "delivered" and "wake" not in r and at is not None and at >= mid:
                out.append(at)
        return out

    def _conductor_events(self, start: Optional[dict]) -> Tuple[list, bool]:
        """(지휘 대화 기록의 도구 · 응답 끝, 읽었나). _tokens가 이어 읽은 상태를 같이 쓴다."""
        if not start or not isinstance(start.get("session_id"), str) or not isinstance(start.get("cwd"), str):
            return [], False
        path = os.path.join(_projects_dir(), project_dir(start["cwd"]), f"{start['session_id']}.jsonl")
        tr = self._transcripts.get(path)
        if tr is None or not os.path.exists(path):
            return [], False
        return tr.events, True

    def _report_meta(self, pane: str, label: str, now: float, warnings: List[str],
                     step: Optional[str] = None, waiting: Optional[str] = None) -> None:
        """사이드바 칸 메타데이터: 보이는 이름(label), 트랙 칸이면 단계 · 기다림 토큰도.
        값이 같고 30초가 안 지났으면 다시 보고하지 않는다."""
        value = (label, step, waiting)
        last = self._meta.get(pane)
        if last is not None and last[0] == value and now - last[1] < META_REFRESH_S:
            return
        args = ["pane", "report-metadata", pane, "--source", "seat", "--display-agent", label]
        if step is not None:
            args += ["--token", f"step={step}", "--token", f"waiting={waiting or ''}"]
        else:  # herdr는 같은 source의 토큰을 합친다: 트랙에서 빠진 칸의 지난 단계가 남지 않게 지운다(실측)
            args += ["--clear-token", "step", "--clear-token", "waiting"]
        try:
            self.h(*args, "--ttl-ms", str(META_TTL_MS))
        except HerdrError:
            self._meta.pop(pane, None)
            if "사이드바 보고 실패" not in warnings:
                warnings.append("사이드바 보고 실패")
            return
        self._meta[pane] = (value, now)

    def _ws_labels(self) -> Dict[str, str]:
        """워크스페이스 id → label. 못 읽으면 빈 사전(사이드바 이름이 세션 이름만 된다)."""
        try:
            listed = self.h("workspace", "list")
        except HerdrError:
            return {}
        spaces = listed.get("workspaces") if isinstance(listed, dict) else None
        return {str(w.get("workspace_id")): str(w.get("label") or "")
                for w in spaces if isinstance(w, dict)} if isinstance(spaces, list) else {}

    def _wake_cleanup(self, candidates: list, conductor_status: Optional[str], now: float) -> List[dict]:
        """새 지울 후보 하나로 지휘를 깨운다. 넣기 규칙은 timeout과 같다. 돌려줌: wake.jsonl에 쓸 줄들."""
        new = next((c for c in candidates if c.get("path") and c["path"] not in self._woken), None)
        if new is None:
            return []
        repo, path = new.get("repo"), new["path"]
        reason = None
        if conductor_status is None:
            reason = "no conductor"
        elif conductor_status not in READY_STATES:
            reason = f"conductor {conductor_status}"
        else:
            try:
                state = input_state(self.h.text("agent", "read", self.conductor, "--source", "visible",
                                                "--format", "ansi"))
            except HerdrError:
                state = "unknown"
            if state == "draft":
                reason = "conductor typing"
            elif state != "empty":
                reason = "conductor input unknown"
        if reason is None:
            # 넣기 직전 다시 본다: 스캔 뒤(또는 gh 실패로 남은 지난 후보) worktree가 바뀌었으면 넣지 않는다.
            # git이 실패해도 넣지 않는다. 깨운 집합에 넣지 않아 다시 깨끗해지면 깨운다
            head = _run(["git", "--no-optional-locks", "-C", path, "rev-parse", "HEAD"])
            if not _worktree_clean(path) or head is None or head.strip() != new.get("head"):
                reason = "worktree changed"
        base = {"at": _iso(now), "wake": "cleanup", "repo": repo, "path": path}
        if reason is None:
            try:
                self.h("agent", "prompt", self.conductor, f"[seat] cleanup {repo}={_tilde(path)}")
            except HerdrError as e:
                reason = f"prompt failed {e.code}"
                kind = "failed"
            else:
                self._woken.add(path)
                self._cleanup_sig = None
                return [dict(base, kind="delivered", reason="")]
        else:
            kind = "deferred"
        sig = (path, kind, reason)
        if sig == self._cleanup_sig:
            return []
        self._cleanup_sig = sig
        return [dict(base, kind=kind, reason=reason)]

    def _write_model(self, model: dict, warnings: List[str]) -> None:
        path = os.path.join(self.state, "board.json")
        try:
            os.makedirs(self.state, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".board-", suffix=".json", dir=self.state)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(model, f, ensure_ascii=False)
                os.replace(tmp, path)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
        except OSError as e:
            warnings.append(f"board.json 쓰기 실패({e.__class__.__name__})")

    def _repo(self, cwd: str) -> Optional[str]:
        """worktree → 레포 실제 경로(git 공통 폴더의 부모). worktree로 캐시하고 실패면 None."""
        if cwd not in self._repo_of:
            out = _run(["git", "--no-optional-locks", "-C", cwd, "rev-parse", "--path-format=absolute",
                        "--git-common-dir"])
            common = out.strip() if out else ""
            self._repo_of[cwd] = os.path.realpath(os.path.dirname(common.rstrip("/"))) if common else None
        return self._repo_of[cwd]

    @staticmethod
    def _branch(cwd: str) -> Optional[str]:
        out = _run(["git", "--no-optional-locks", "-C", cwd, "branch", "--show-current"])
        return out.strip() or None if out else None

    @staticmethod
    def _visible(inbox: dict, conf: Optional[dict]) -> List[Tuple[str, dict]]:
        """보이는 Inbox 프로젝트: root가 지휘 설정 레포나 지휘 자리인 것. (보일 이름, 프로젝트) 목록."""
        if conf is None:
            return []
        repos = list(conf.get("repos") or [])
        out = []
        for p in inbox.get("projects") or []:
            root = (p.get("project") or {}).get("root")
            if not isinstance(root, str) or not root:
                continue
            real = os.path.realpath(root)
            if real in repos:
                out.append((os.path.basename(real.rstrip("/")), p))
            elif conf.get("seat") and real == conf["seat"]:
                out.append(("지휘", p))
        return out

    def _once(self, now: float, width: int) -> str:
        warnings: List[str] = []
        self._reap(warnings)
        # 장부를 agent list보다 먼저 읽는다: 그 사이 track이 쓴 시작 줄을 「닫힘」으로 잘못 보지 않게
        ledger = _read_lines(self.ledger_path)
        try:
            listed = self.h("agent", "list")
            # 기본값 없이 읽는다: agents가 없으면 아래 꼴 검사에 걸려 그 바퀴는 판정 · 장부 닫기를 하지 않는다
            agents = listed.get("agents") if isinstance(listed, dict) else None
        except HerdrError:
            return render_board(self._bare_model(now, ["herdr 연결 안 됨"]), width)

        if not isinstance(agents, list) or not all(isinstance(ag, dict) for ag in agents):
            # 꼴이 다른 바퀴는 판정하지 않는다: tick 중간 예외로 구간 표시만 찍히고 알림이 빠지는 일을 막는다
            raise ValueError("agent list 꼴이 다르다")
        opened = open_tracks(ledger)
        conf = conductor_conf()
        prefixes = [os.path.basename(r.rstrip("/")) for r in (conf or {}).get("repos") or []]

        # 트랙 정보: 칸 이름 → 단계, 트랙 → 레포 · 브랜치 · worktree(처음 본 칸의 것)
        phase_of: Dict[str, dict] = {}
        names_of: Dict[str, set] = {}
        info_of: Dict[str, dict] = {}
        for t in opened:
            name, cwd = t.get("name"), t.get("cwd")
            track = str(t.get("track") or name)
            phase_of[name] = track_phase(cwd)
            names_of.setdefault(track, set()).add(name)
            if track not in info_of and isinstance(cwd, str):
                info_of[track] = {"track": track, "short": _short_track(track, prefixes), "repo": self._repo(cwd),
                                  "worktree": os.path.realpath(cwd), "branch": self._branch(cwd)}

        inbox = inbox_load(_inbox_dir(), self._inbox_cache)
        if not inbox["ok"]:
            warnings.append("Inbox 없음")
        elif inbox["bad"]:
            warnings.append(f"Inbox {inbox['bad']}줄 못 읽음")
        visible = self._visible(inbox, conf)
        links = link_threads([p for _, p in visible], [i for i in info_of.values() if i["repo"]])

        # 답 대기: 이어진 스레드에 열린 질문이 있거나 blocked step이 있는 트랙. 다시 재기: 닫힌 시각 · 풀린 바퀴
        blocked_now = {track for track, names in names_of.items() if any(phase_of[n]["blocked"] for n in names)}
        for track in self._blocked_prev - blocked_now:
            self._unblocked_at[track] = now
        self._blocked_prev = blocked_now
        waiting_tracks = set(blocked_now)
        restart_of: Dict[str, float] = dict(self._unblocked_at)
        thread_of: Dict[str, Tuple[float, str]] = {}  # 트랙 → (last_at, 스레드 id) 가장 늦은 이어진 스레드
        for _, p in visible:
            for th in p.get("threads") or []:
                track = links.get(str(th.get("id")))
                if track is None:
                    continue
                if th.get("open"):
                    waiting_tracks.add(track)
                if th.get("closed_at") is not None:
                    restart_of[track] = max(restart_of.get(track, th["closed_at"]), th["closed_at"])
                last = th.get("last_at") or 0
                if track not in thread_of or last > thread_of[track][0]:
                    thread_of[track] = (last, str(th.get("id")))
        waiting = {n for track in waiting_tracks for n in names_of.get(track, set())}
        restarts = {n: at for track, at in restart_of.items() for n in names_of.get(track, set())}

        tick = self.board.tick(agents, now, tracks={t.get("name") for t in opened},
                               waiting=waiting, restarts=restarts,
                               track_of={t.get("name"): t.get("track") or t.get("name") for t in opened})
        for title, body in tick.notifications:
            self._notify(title, body, warnings)

        # 「결정 대기」: 보이는 프로젝트의 사람 몫 Stopped 질문 중 처음 본 것. 첫 바퀴는 울리지 않는다
        for pname, p in visible:
            for th in p.get("threads") or []:
                for oq in th.get("open") or []:
                    if not oq.get("stopped") or oq.get("id") in self._seen_q:
                        continue
                    self._seen_q.add(oq.get("id"))
                    if not self._first_q:
                        self._notify("결정 대기", f"{pname} {th.get('name')}: {oq.get('prompt')}", warnings)
        if inbox["ok"] and conf is not None:  # Inbox와 지휘 설정이 처음 보인 바퀴는 채우기만
            self._first_q = False

        records = list(tick.records)
        if tick.prompt_line:
            # 넣기 전에 지휘 입력 줄을 본다: 초안이 있으면 agent prompt가 초안 뒤에 붙여 Enter까지 보낸다
            try:
                state = input_state(self.h.text("agent", "read", self.conductor, "--source", "visible",
                                                "--format", "ansi"))
            except HerdrError:
                state = "unknown"
            if state == "draft":
                warnings.append("지휘 입력 중 · 깨우기 미룸")
                records += self.board.prompt_deferred("conductor typing", now)
            elif state != "empty":
                warnings.append("지휘 입력 줄을 못 읽음")
                records += self.board.prompt_deferred("conductor input unknown", now)
            else:
                try:
                    self.h("agent", "prompt", self.conductor, tick.prompt_line)
                    records += self.board.prompt_result(True, "", now)
                except HerdrError as e:
                    records += self.board.prompt_result(False, e.code, now)
        for rec in records:
            _append_jsonl(self.wake_path, rec)

        alive = {ag.get("name") for ag in agents}
        for start in opened:
            if start.get("name") not in alive:
                total, last_ts = self._tokens(start)
                try:
                    rec = close_record(start, total or 0, last_ts, now)
                except (KeyError, TypeError, ValueError):
                    warnings.append(f"장부 줄 꼴이 다름({start.get('name')})")
                    continue
                _append_jsonl(self.ledger_path, rec)

        self._gh_poll(conf, now)
        gh = self._gh or {}
        if not tick.prompt_line:  # timeout과 겹치면 timeout만 넣고 cleanup은 다음 바퀴에
            for rec in self._wake_cleanup(list(gh.get("candidates") or []), tick.conductor_status, now):
                _append_jsonl(self.wake_path, rec)

        starts = [r for r in _json_lines(ledger) if r.get("kind") == "start"]
        latest = {}
        for r in starts:
            latest[r.get("name")] = r
        watched = {t.get("name") for t in opened}
        finn: List[dict] = []
        tracks: List[dict] = []
        ws_labels = self._ws_labels()
        labels = {ag["pane_id"]: sidebar_label(ws_labels.get(str(ag.get("workspace_id"))),
                                               ag.get("terminal_title_stripped"), ag.get("name"))
                  for ag in agents if isinstance(ag.get("pane_id"), str)}
        for row in tick.rows:
            # 트랙 줄은 장부에 열린 트랙만. 칸이 뜬 바퀴에 장부 줄이 아직 없으면 다음 바퀴에 보인다
            if row["name"] not in watched:
                continue
            name = row["name"]
            start = latest.get(name) or {}
            cwd = start.get("cwd")
            track = str(start.get("track") or name)
            repo = (info_of.get(track) or {}).get("repo")
            project = os.path.basename(repo.rstrip("/")) if repo else None
            thread = thread_of[track][1] if track in thread_of else None
            if row["status"] == "blocked":
                finn.append({"kind": "blocked", "name": name, "minutes": row["minutes"], "project": project,
                             "thread": thread, "track": track})
            tp = phase_of.get(name) or track_phase(cwd)
            phase = tp["text"]
            waiting_word = "승인 창" if row["status"] == "blocked" else ("답 대기" if row.get("waiting") else "")
            if row.get("pane_id"):
                self._report_meta(row["pane_id"], labels.pop(row["pane_id"], None) or sidebar_label(None, None, name),
                                  now, warnings, sidebar_step(phase, row["minutes"]), waiting_word)
            tracks.append({
                "name": name,
                "track": track,
                "role": start.get("role"),
                "project": project,
                "thread": thread,
                "state": row["status"],
                "phase": phase,
                "step": tp["step"],
                "blocked": tp["blocked"],
                "waiting": bool(row.get("waiting")),
                "minutes": row["minutes"],
                "worktree": _tilde(cwd) if isinstance(cwd, str) else None,
            })
        for pane, label in labels.items():  # 트랙이 아닌 칸(지휘 · 손으로 연 세션)은 이름만
            self._report_meta(pane, label, now, warnings)
        # 스레드 · Finn 차례: 보이는 프로젝트에서 이어졌거나 사람 몫(열린 질문 · 설계서 · 열린 PR)이 있는 스레드
        threads: List[dict] = []
        decisions = 0
        midnight = local_midnight(now)
        merged = [m for m in gh.get("merged") or [] if isinstance(m, dict)]
        for pname, p in visible:
            for th in p.get("threads") or []:
                tid = str(th.get("id"))
                track = links.get(tid)
                decisions += sum(1 for at in th.get("picked") or [] if at >= midnight)
                open_prs = [pr for pr in th.get("pulls") or [] if pr.get("state") == "open"]
                if track is None and not (th.get("open") or th.get("doc") or open_prs):
                    continue
                threads.append({"id": tid, "project": pname, "name": th.get("name"), "track": track,
                                "last_at": th.get("last_at")})
                where = {"project": pname, "thread": tid, "track": track}
                for oq in th.get("open") or []:
                    finn.append(dict(where, kind="question", prompt=oq.get("prompt"), since=oq.get("since"),
                                     stopped=bool(oq.get("stopped"))))
                doc = th.get("doc")
                if doc:
                    finn.append(dict(where, kind="doc", name=doc.get("name"), open=doc.get("open", 0)))
                for pr in open_prs:
                    finn.append(dict(where, kind="merge", ref=pr.get("ref"), title=pr.get("title")))

        conductor_start = next((r for r in reversed(starts)
                                if r.get("role") == "conductor" and r.get("name") == self.conductor), None)
        today, _ = self._tokens(conductor_start, day_start=local_midnight(now))
        events, readable = self._conductor_events(conductor_start)
        wakes = wake_verdicts(self._wakes_today(now), events, readable)
        cleanup = None
        if conf is not None:
            running, limit = verify_count(conf)
            cleanup = {"worktrees": list(gh.get("candidates") or []), "verify": [running, limit]}
        model = {
            "at": now,
            "conductor": ({"name": self.conductor, "state": tick.conductor_status}
                          if tick.conductor_status is not None else None),
            "wakes": wakes,
            "output_today": today,
            "warnings": warnings,
            "repo_prefixes": prefixes,
            "projects": prefixes,
            "finn": finn,
            "tracks": tracks,
            "threads": threads,
            "done_today": {"decisions": decisions,
                           "merges": sum(1 for m in merged if m.get("merged_at", 0) >= midnight)},
            "recent": recent_lines(_json_lines(_read_lines(self.wake_path)), _json_lines(ledger), merged, prefixes),
            "vault": gh.get("vault") or {"ahead": None},
            "harness": {"unreleased": (gh.get("harness") or {}).get("unreleased"), "installed": harness_installed()},
            "dotfiles": gh.get("dotfiles") or {"behind": None},
            "inbox": {"ok": inbox["ok"], "url": inbox["url"]},
            "cleanup": cleanup,
            "gh": {"ok": gh.get("ok", True), "last_ok": gh.get("last_ok")},
            "progress": conductor_progress(conf),
        }
        self._write_model(model, warnings)
        return render_board(model, width)


def cmd_board(h: Herdr, a) -> int:
    loop = BoardLoop(h, a.conductor, a.timeout_min, a.gh_interval)
    fout = sys.stdout.fileno()
    try:
        # 대체 화면: 바퀴마다 그린 묶음이 지난 기록에 쌓이지 않게 한다
        _write_all(fout, b"\x1b[?1049h\x1b[?25l")
        while True:
            # 마지막 칸에 닿으면 접히는 터미널이 있어 한 칸 남긴다
            size = shutil.get_terminal_size((81, 24))
            width, rows = max(20, size.columns - 1), max(3, size.lines)
            text = loop.once(time.time(), width)
            _write_all(fout, board_frame(text, rows).encode("utf-8"))
            time.sleep(a.interval)
    except KeyboardInterrupt:
        return 0
    finally:
        try:
            _write_all(fout, b"\x1b[0m\x1b[?25h\x1b[?1049l")
        except OSError:
            pass


# ---- 지휘 설정 · 머지된 worktree 찾기 · 검사 수 (셸, 아무것도 지우지 않는다) ----

SCAN_TIMEOUT_S = 10


def conductor_conf() -> Optional[dict]:
    """지휘 설정 → {"seat": 실제 경로, "repos": [실제 경로 …], "vault": 실제 경로 | None}. 없거나 깨졌으면 None."""
    path = os.environ.get("SEAT_CONDUCTOR_CONF") or os.path.expanduser("~/.claude/conductor.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("repos"), list):
        return None

    def real(p) -> str:
        return os.path.realpath(os.path.expanduser(str(p)))

    seat_dir = data.get("seat")
    brain = data.get("secondBrain")
    vault = brain.get("path") if isinstance(brain, dict) else None
    return {"seat": real(seat_dir) if seat_dir else None,
            "repos": [real(r) for r in data["repos"] if isinstance(r, str) and r],
            "vault": real(vault) if isinstance(vault, str) and vault else None}


def conductor_progress(conf: Optional[dict]) -> Optional[dict]:
    """지휘 자리 docs/progress.md → parse_progress 결과. 없거나 못 읽으면 None(상태판은 칸만 숨긴다)."""
    seat_dir = (conf or {}).get("seat")
    if not seat_dir:
        return None
    try:
        with open(os.path.join(seat_dir, "docs", "progress.md"), encoding="utf-8", errors="replace") as f:
            return parse_progress(f.read())
    except Exception:  # noqa: BLE001 — 진행판 하나 때문에 상태판 바퀴가 오류로 끝나지 않게
        return None


def _run(args: List[str], cwd: Optional[str] = None) -> Optional[str]:
    """바깥 명령 출력. 실행 파일 없음 · 시간 초과 · 종료 0 아님이면 None."""
    try:
        # 못 읽는 바이트는 바꿈 글자로: ps 줄 하나 때문에 바퀴가 오류로 끝나지 않게
        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=SCAN_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


class _GhFailed(Exception):
    pass


def _gh_json(args: List[str], cwd: str) -> list:
    out = _run(["gh", *args], cwd)
    if out is None:
        raise _GhFailed(" ".join(args))
    try:
        data = json.loads(out)
    except ValueError:
        raise _GhFailed(" ".join(args))
    if not isinstance(data, list):
        raise _GhFailed(" ".join(args))
    return data


def _worktree_clean(path: str) -> bool:
    """바뀐 파일(추적 안 된 것 포함)이 없으면 참. --no-optional-locks: 트랙의 git commit과 index.lock을 다투지 않는다."""
    status = _run(["git", "--no-optional-locks", "-C", path, "status", "--porcelain"])
    return status is not None and not status.strip()


def branch_phase_names(path: str) -> Optional[set]:
    """origin 기본 브랜치에서 갈라진 뒤 이 브랜치가 바꾼 phases/*/index.json의 phase 이름(커밋 · 작업 중 · 추적 안 된 것).
    git이 하나라도 실패하면 None. --no-optional-locks: 트랙의 git commit과 index.lock을 다투지 않는다."""
    git = ["git", "--no-optional-locks", "-C", path]
    base = _run(git + ["merge-base", "HEAD", "origin/HEAD"])
    if base is None or not base.strip():
        return None
    # -z: core.quotePath면 비ASCII 경로가 따옴표 · 8진수로 나와 이름 비교가 빗나간다(안 끝난 phase를 빠뜨림)
    changed = _run(git + ["diff", "-z", "--name-only", base.strip(), "--", "phases"])
    untracked = _run(git + ["ls-files", "-z", "--others", "--exclude-standard", "--", "phases"])
    if changed is None or untracked is None:
        return None
    names = set()
    for line in (changed + untracked).split("\0"):
        parts = line.split("/")
        if len(parts) == 3 and parts[0] == "phases" and parts[2] == "index.json":
            names.add(parts[1])
    return names


def phase_index_paths(path: str) -> List[str]:
    """정리 판정이 볼 phases/*/index.json. 이 브랜치가 바꾼 phase만 본다(사용자 결정 2026-12-05).
    바뀐 phase가 없거나 · git이 실패하거나 · 걸러서 남는 파일이 없으면 전부(옛 phase까지 보아 「안 끝남」 쪽으로)."""
    paths = glob.glob(os.path.join(glob.escape(path), "phases", "*", "index.json"))
    names = branch_phase_names(path)
    mine = [p for p in paths if os.path.basename(os.path.dirname(p)) in names] if names else []
    return mine or paths


def _phases_done(path: str) -> bool:
    """이 브랜치의 phase(phase_index_paths)가 다 끝났으면 참. 없으면 참, 못 읽으면 거짓."""
    for p in phase_index_paths(path):
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                ph = parse_phase(f.read())
        except OSError:
            return False
        if ph is None or not ph["complete"]:
            return False
    return True


def track_phase(cwd) -> dict:
    """트랙 줄 단계: 그 브랜치가 바꾼 phase만 본다(다른 phase를 보이지 않는다).
    바뀐 phase가 없으면 「설계 중」, git이 실패하거나 하나도 못 읽으면 「단계 ?」."""
    out = {"text": "-", "step": "", "blocked": []}
    if not isinstance(cwd, str):
        return out
    names = branch_phase_names(cwd)
    if names is None:
        return dict(out, text="단계 ?")
    if not names:
        return dict(out, text="설계 중")
    entries = []
    blocked: List[str] = []
    for name in sorted(names):
        path = os.path.join(cwd, "phases", name, "index.json")
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
            entries.append((os.path.getmtime(path), text))
        except OSError:
            continue
        blocked += phase_blocked(text)
    if not entries:
        return dict(out, text="단계 ?")
    p = pick_phase(entries)
    return {"text": phase_text(entries), "step": p["current"] if p else "", "blocked": blocked}


def gh_scan(conf: dict, prev: Optional[dict], now: float) -> dict:
    """지울 worktree 후보 · 머지 목록 · 하네스 릴리스 · dotfiles sync · 볼트.
    gh가 하나라도 실패하면 이전 값을 그대로 두고 ok=False(하네스 · dotfiles 커밋 조회 실패는 그 칸만 None)."""
    candidates: List[dict] = []
    merged_all: List[dict] = []
    harness: Dict[str, Optional[int]] = {"unreleased": None}
    dotfiles: Dict[str, Optional[int]] = {"behind": None}
    try:
        for repo in conf.get("repos") or []:
            porcelain = _run(["git", "-C", repo, "worktree", "list", "--porcelain"])
            if porcelain is None:
                continue  # git이 실패한 레포만 건너뛴다
            name = os.path.basename(repo.rstrip("/"))
            for pr in _gh_json(["pr", "list", "--state", "merged", "--limit", "10", "--json", "number,title,mergedAt"],
                               repo):
                at = _utc_epoch(pr.get("mergedAt")) if isinstance(pr, dict) else None
                if at is not None:
                    merged_all.append({"repo": name, "number": pr.get("number"), "title": pr.get("title"),
                                       "merged_at": at})
            if name == "claude-harness":
                release = _commit_shas(["api", "repos/{owner}/{repo}/commits?path=plugins/claude-harness/"
                                               ".claude-plugin/plugin.json&per_page=1"], repo)
                commits = _commit_rows(["api", "repos/{owner}/{repo}/commits?per_page=100"], repo)
                if release and commits is not None:
                    harness = {"unreleased": count_first_parent(commits, release[0])}
            elif name == "claude-dotfiles":
                shas = _commit_shas(["api", "repos/{owner}/{repo}/commits?per_page=100"], repo)
                head = _run(["git", "--no-optional-locks", "-C", repo, "rev-parse", "HEAD"])
                if shas is not None and head:
                    dotfiles = {"behind": count_newer(shas, head.strip())}
            worktrees = parse_worktrees(porcelain)
            for w in worktrees:
                w["path"] = os.path.realpath(w["path"])
            upstream: Dict[str, str] = {}
            refs = _run(["git", "-C", repo, "for-each-ref", "--format=%(refname:lstrip=2)%09%(upstream)", "refs/heads"])
            for line in (refs or "").splitlines():
                local, _, up = line.partition("\t")
                upstream[local] = up
            main_branch = next((w["branch"] for w in worktrees if w["main"]), None)
            merged: Dict[str, str] = {}
            dirty = set()
            unfinished = set()
            for w in worktrees:
                if w["main"] or not w["branch"]:
                    continue
                head = head_branch(w["branch"], upstream.get(w["branch"]))
                if head == main_branch:  # branch.autoSetupMerge면 origin/main에서 딴 브랜치의 upstream이 main이다
                    head = w["branch"]
                got = _gh_json(["pr", "list", "--head", head, "--state", "merged",
                                "--json", "number,headRefOid,mergedAt", "--limit", "1"], repo)
                if got and isinstance(got[0], dict) and got[0].get("headRefOid"):
                    merged[w["branch"]] = got[0]["headRefOid"]
                if not _worktree_clean(w["path"]):
                    dirty.add(w["path"])  # 상태를 못 읽으면 바뀐 파일이 있다고 본다
                if not _phases_done(w["path"]):
                    unfinished.add(w["path"])
            for w in cleanup_candidates(worktrees, merged, dirty, conf.get("seat") or "", frozenset(unfinished)):
                candidates.append({"repo": name, "path": w["path"], "head": w.get("head")})
    except _GhFailed:
        return _gh_failed(prev)
    ahead = None
    if conf.get("vault"):
        out = _run(["git", "--no-optional-locks", "-C", conf["vault"], "rev-list", "--count", "@{u}..HEAD"])
        ahead = int(out.strip()) if out and out.strip().isdigit() else None
    merged_all.sort(key=lambda m: m["merged_at"], reverse=True)
    return {"ok": True, "last_ok": now, "candidates": candidates, "merged": merged_all, "harness": harness,
            "dotfiles": dotfiles, "vault": {"ahead": ahead}}


def _gh_failed(prev: Optional[dict]) -> dict:
    """gh 실패 바퀴의 결과: 지난 값을 그대로, 없으면 빈 값."""
    prev = prev or {}
    return {"ok": False, "last_ok": prev.get("last_ok"), "candidates": prev.get("candidates") or [],
            "merged": prev.get("merged") or [], "harness": prev.get("harness") or {"unreleased": None},
            "dotfiles": prev.get("dotfiles") or {"behind": None}, "vault": prev.get("vault") or {"ahead": None}}


def _commit_rows(args: List[str], cwd: str) -> Optional[list]:
    """gh api 커밋 목록 원래 꼴(최신부터). 실패면 None."""
    try:
        return _gh_json(args, cwd)
    except _GhFailed:
        return None


def _commit_shas(args: List[str], cwd: str) -> Optional[List[str]]:
    """gh api 커밋 목록 → sha 목록(최신부터). 실패면 None."""
    rows = _commit_rows(args, cwd)
    if rows is None:
        return None
    return [str(r.get("sha")) for r in rows if isinstance(r, dict) and r.get("sha")]


def harness_installed() -> Optional[str]:
    """설치된 하네스 플러그인 버전(플러그인 목록 첫 항목). 못 읽으면 None."""
    path = os.environ.get("SEAT_PLUGINS_JSON") or os.path.expanduser("~/.claude/plugins/installed_plugins.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        version = data["plugins"]["claude-harness@jtwjs-plugins"][0]["version"]
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None
    return version if isinstance(version, str) else None


def _ps_rows() -> List[Tuple[int, int, str]]:
    """하네스 verify_busy.py와 같은 꼴. CLAUDE_VERIFY_PS 파일이 있으면 그 줄들."""
    fake = os.environ.get("CLAUDE_VERIFY_PS")
    if fake:
        try:
            with open(fake, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except OSError:
            return []
    else:
        out = _run(["ps", "-Ao", "pid=,ppid=,command="])
        lines = out.splitlines() if out is not None else []
    rows = []
    for i, line in enumerate(lines):
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            rows.append((int(parts[0]), int(parts[1]), parts[2]))
        elif line.strip():
            rows.append((-1 - i, 0, line))
    return rows


def verify_count(conf: dict) -> Tuple[int, int]:
    """(도는 검사 수, 상한). 명령은 레포마다 harness.json verify를 합친다."""
    cmds: List[str] = []
    for repo in conf.get("repos") or []:
        try:
            with open(os.path.join(repo, ".claude", "harness.json"), encoding="utf-8") as f:
                text: Optional[str] = f.read()
        except OSError:
            text = None
        for c in verify_cmds_of(text):
            if c not in cmds:
                cmds.append(c)
    if not cmds:
        cmds = verify_cmds_of(None)
    try:
        limit = int(os.environ.get("CLAUDE_VERIFY_MAX", 2))
    except ValueError:
        limit = 2
    if limit < 1:
        limit = 2
    return verify_running(_ps_rows(), cmds), limit


def _tilde(path: str) -> str:
    home = os.path.expanduser("~").rstrip("/")
    if home and (path == home or path.startswith(home + "/")):
        return "~" + path[len(home):]
    return path


BAR_STALE_S = 10


def bar_text(model, now: float) -> str:
    """board.json 모형 → 탭 줄 한 줄. 꼴이 다르면 「seat -」."""
    if not isinstance(model, dict):
        return "seat -"
    at, finn, wakes = model.get("at"), model.get("finn"), model.get("wakes")
    if isinstance(at, bool) or not isinstance(at, (int, float)) or not isinstance(finn, list) \
            or not isinstance(wakes, dict):
        return "seat -"
    try:
        text = f"Finn {len(finn)} · 깨움 {wakes.get('today', 0)} · {datetime.fromtimestamp(at).strftime('%H:%M')}"
    except (OverflowError, OSError, ValueError):
        return "seat -"
    if now - at > BAR_STALE_S:
        text += f" · 상태판 {int((now - at) // 60)}분 전"
    return text


def cmd_bar(a) -> int:
    try:
        with open(os.path.join(_state_dir(), "board.json"), encoding="utf-8") as f:
            model = json.load(f)
    except (OSError, ValueError):
        model = None
    print(bar_text(model, time.time()))
    return 0


# ---- Inbox 자료 읽기 (셸, 읽기만 한다) ----

_INBOX_FILES = ("project.json", "messages.jsonl", "questions.jsonl", "pulls.jsonl")


def _inbox_dir() -> str:
    return os.environ.get("SEAT_INBOX_DIR") or os.path.expanduser("~/.plannotator/inbox")


def _file_sig(path: str) -> Optional[Tuple[int, int]]:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


def inbox_load(root: str, cache: dict) -> dict:
    """Inbox 폴더 → {ok, url, projects: [{dir, project, threads}], bad}. 네 파일이 그대로인 폴더는 cache의 지난 결과를 쓴다.
    inbox.json은 url만 꺼낸다(토큰 등 다른 칸은 돌려주지 않는다). 아무 파일도 쓰지 않는다."""
    base = os.path.join(root, "projects")
    try:
        names = sorted(n for n in os.listdir(base) if os.path.isdir(os.path.join(base, n)))
    except OSError:
        return {"ok": False, "url": None, "projects": [], "bad": 0}
    url = None
    try:
        with open(os.path.join(root, "inbox.json"), encoding="utf-8") as f:
            info = json.load(f)
        if isinstance(info, dict) and isinstance(info.get("url"), str):
            url = info["url"]
    except (OSError, ValueError):
        pass
    projects: List[dict] = []
    bad = 0
    for name in names:
        d = os.path.join(base, name)
        sig = tuple(_file_sig(os.path.join(d, f)) for f in _INBOX_FILES)
        hit = cache.get(name)
        if hit is None or hit[0] != sig:
            try:
                with open(os.path.join(d, "project.json"), encoding="utf-8", errors="replace") as f:
                    ptext = f.read()
            except OSError:
                ptext = ""
            try:
                got: Optional[tuple] = inbox_project(ptext, *(_read_lines(os.path.join(d, f))
                                                              for f in _INBOX_FILES[1:]))
            except Exception:  # noqa: BLE001 — 꼴이 틀린 레코드: 그 폴더만 건너뛴다(파일이 바뀌면 다시 읽는다)
                got = None
            hit = cache[name] = (sig, got)
        if hit[1] is None:
            bad += 1
            continue
        project, threads, n = hit[1]
        projects.append({"dir": name, "project": project, "threads": threads})
        bad += n
    for gone in [k for k in cache if k not in names]:
        del cache[gone]
    return {"ok": True, "url": url, "projects": projects, "bad": bad}


# ---- 보는 칸 (seat.py view): 읽기 전용 터미널 앱. curses 없이 직접 그린다 ----

_ANSI_TOKEN_RE = re.compile(r"\x1b\[[0-9;:?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]")


def clip_ansi(line: str, width: int) -> str:
    """보이는 글자(ANSI 0칸 · 한글 2칸)가 width를 넘으면 신호는 지키며 잘라 …를 붙인다. 끝은 늘 ESC[0m."""
    parts: List[Tuple[bool, str]] = []  # (신호인가, 조각)
    pos = 0
    for m in _ANSI_TOKEN_RE.finditer(line):
        if m.start() > pos:
            parts.append((False, line[pos:m.start()]))
        parts.append((True, m.group(0)))
        pos = m.end()
    if pos < len(line):
        parts.append((False, line[pos:]))
    if sum(display_width(t) for sig, t in parts if not sig) <= width:
        return line + "\x1b[0m"
    out, used = "", 0
    for sig, t in parts:
        if sig:
            out += t
            continue
        for c in t:
            cw = display_width(c)
            if used + cw > width - 1:
                return out + "…\x1b[0m"
            out += c
            used += cw
    return out + "…\x1b[0m"


# OSC 8 링크는 칸마다 보이는 ASCII만 받는다(매개변수 칸엔 ; 없음 — 끝맺음 없는 ; 덩어리에서 시간이 제곱으로 늘지 않게)
_SAFE_KEEP_RE = re.compile(r"\x1b\[[0-9;]*m|\x1b\]8;[\x20-\x3a\x3c-\x7e]*;[\x20-\x7e]*(?:\x07|\x1b\\)")
_SAFE_DROP_RE = re.compile(
    r"\x1b\[[0-?]*[ -/]*[@-~]?"  # CSI(커서 · 화면 지우기 · 보고 요청 등)
    r"|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?"  # OSC(클립보드 52 · 창 제목 등)
    r"|\x1b[P_^X][\s\S]*?(?:\x1b\\|$)"  # DCS · APC(그림) · PM · SOS
    r"|\x1b[\s\S]?"  # 두 글자 ESC · 홀로 남은 ESC
)
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f\x80-\x9f]")  # C0 · DEL · C1(8비트 CSI · OSC · ST 등)


def safe_term(s: str) -> str:
    """바깥 글을 화면에 내기 전에 거른다: 색(SGR)과 링크(OSC 8)만 남기고 다른 신호 · 제어 글자는 지운다."""
    s = s.expandtabs(4)
    out: List[str] = []
    pos = 0
    while pos < len(s):
        i = s.find("\x1b", pos)
        if i < 0:
            out.append(_CTRL_RE.sub("", s[pos:]))
            break
        out.append(_CTRL_RE.sub("", s[pos:i]))
        keep = _SAFE_KEEP_RE.match(s, i)
        if keep:
            out.append(keep.group(0))
            pos = keep.end()
            continue
        drop = _SAFE_DROP_RE.match(s, i)
        pos = drop.end() if drop and drop.end() > i else i + 1
    return "".join(out)


VIEW_POLL_S = 0.5  # 키가 없어도 이 간격으로 파일 수정 시각을 본다
VIEW_ESC_WAIT_S = 0.05  # Esc 뒤 이만큼 글자가 없으면 Esc 하나(화살표 신호와 가른다)
_VIEW_KEYS = {b"\x1b[A": "up", b"\x1b[B": "down", b"\x1b[C": "right", b"\x1b[D": "left",
              b"\x1bOA": "up", b"\x1bOB": "down", b"\x1bOC": "right", b"\x1bOD": "left",
              b"\x1b[5~": "pgup", b"\x1b[6~": "pgdn", b"\t": "tab", b"\r": "enter", b"\n": "enter",
              b" ": "space", b"j": "down", b"k": "up", b"q": "quit", b"\x03": "quit",
              **{str(d).encode(): str(d) for d in range(1, 10)}}
_VIEW_SEQ_RE = re.compile(rb"\x1b(?:\[[0-9;?]*[@-~]|O[@-~])")


def parse_keys(buf: bytes) -> Tuple[List[str], bytes]:
    """받은 바이트 → (키 이름들, 남은 바이트). 끝이 Esc 하나뿐이면 남겨 둔다(뒤에 신호가 올 수 있다)."""
    keys: List[str] = []
    i = 0
    while i < len(buf):
        if buf[i:i + 1] == b"\x1b":
            m = _VIEW_SEQ_RE.match(buf, i)
            if m:
                keys.append(_VIEW_KEYS.get(m.group(0), "other"))
                i = m.end()
                continue
            if i + 1 == len(buf) or (buf[i + 1:i + 2] in (b"[", b"O")
                                     and re.fullmatch(rb"[0-9;?]*", buf[i + 2:])):
                return keys, buf[i:]  # 덜 온 신호일 수 있다
            keys.append("esc")
            i += 1
            continue
        keys.append(_VIEW_KEYS.get(buf[i:i + 1], "other"))
        i += 1
    return keys, b""


_THREAD_ID_RE = re.compile(r"msg_[0-9A-Za-z]{6,64}")
_INBOX_URL_RE = re.compile(r"http://(?:localhost|127\.0\.0\.1):[0-9]{1,5}/?")  # 이 맥의 Inbox 주소만 브라우저로 넘긴다
VIEW_MSG_S = 3.0  # 연 뒤 이만큼 지나면 「스레드 엶」을 지운다(실패 문구는 남긴다)
VIEW_OPEN_TIMEOUT_S = 5.0  # 주소 받기 · 브라우저 띄우기 각각 이보다 오래 걸리면 못 엶


class Viewer:
    """오른쪽 칸(내 일과 지난 일) 상태와 그리기. board.json만 읽고 어떤 파일에도 쓰지 않는다."""

    def __init__(self):
        self.state = _state_dir()
        self.board_path = os.path.join(self.state, "board.json")
        self.board: Optional[dict] = None
        self._mtime_seen: Optional[float] = -1.0
        self.row_threads: List[Optional[str]] = []  # 지난 frame의 번호 [n]마다 스레드 id
        self.message = ""
        self.message_until: Optional[float] = None  # 이 시각이 지나면 문구를 지운다(None이면 남긴다)

    # ── 읽기 ──
    def reload(self) -> bool:
        """board.json 수정 시각이 바뀌었으면 다시 읽는다. 돌려줌: 바뀌었나."""
        try:
            m: Optional[float] = os.path.getmtime(self.board_path)
        except OSError:
            m = None
        if m == self._mtime_seen:
            return False
        self._mtime_seen = m
        try:
            with open(self.board_path, encoding="utf-8") as f:
                data = json.load(f)
            self.board = data if isinstance(data, dict) else None
        except (OSError, ValueError):
            self.board = None
        return True

    # ── 키 ──
    def key(self, k: str) -> bool:
        """키 하나를 처리한다. 돌려줌: 끝내나. 숫자 키만 그 줄 스레드를 plannotator로 연다."""
        if k == "quit":
            return True
        if k in tuple("123456789"):
            self.message, ok = self._open(int(k))
            self.message_until = time.time() + VIEW_MSG_S if ok else None
        return False

    def _open(self, n: int) -> Tuple[str, bool]:
        """그 줄 스레드를 브라우저 앞으로 띄운다. 돌려줌: (문구, 열었나).

        `plannotator inbox --open <스레드>`는 이미 열린 Inbox 창의 스레드만 바꾸고 브라우저를 앞으로 가져오지 않는다
        (2026-12-06 실측). 그래서 탭을 열지 않는 --background로 주소만 받아 macOS open으로 띄운다.
        """
        tid = self.row_threads[n - 1] if n <= len(self.row_threads) else None
        if not isinstance(tid, str) or not _THREAD_ID_RE.fullmatch(tid):
            return "열 스레드 없음", False
        for exe in ("plannotator", "open"):
            if shutil.which(exe) is None:
                return f"못 엶 · {exe} 없음", False
        try:
            cp = subprocess.run(["plannotator", "inbox", "--background"], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=VIEW_OPEN_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            return "못 엶 · Inbox 응답 없음", False
        except OSError:
            return "못 엶 · plannotator 실행 실패", False
        first = (cp.stdout or "").strip().splitlines()[:1]
        if cp.returncode != 0 or not first or not _INBOX_URL_RE.fullmatch(first[0]):
            return "못 엶 · Inbox 주소 없음", False
        url = first[0].rstrip("/") + "/#thread=" + tid
        try:
            cp = subprocess.run(["open", url], stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=VIEW_OPEN_TIMEOUT_S)
        except (subprocess.TimeoutExpired, OSError):
            return "못 엶 · 브라우저 실행 실패", False
        if cp.returncode != 0:
            return "못 엶 · 브라우저 실행 실패", False
        return "스레드 엶", True

    # ── 그리기 ──
    def frame(self, width: int, rows: int, now: float) -> List[str]:
        if self.board is None:
            lines, self.row_threads = ["내 차례", "상태판 기록 없음"], []
        else:
            lines, self.row_threads = render_panel(self.board, width, rows, now)
        if self.message_until is not None and now >= self.message_until:
            self.message, self.message_until = "", None
        if self.message:
            lines = lines[:rows - 1] + [""] * (rows - 1 - len(lines)) + [self.message]
        # 화면 줄이 모두 지나는 한 곳: 바깥 글의 신호를 거른 뒤 신호는 0칸으로 세어 자른다
        lines = [clip_ansi(safe_term(l), width) for l in lines[:rows]]
        return lines + [""] * (rows - len(lines))


def _write_all(fd: int, data: bytes) -> None:
    """남은 바이트가 없을 때까지 쓴다. 신호(SIGWINCH)로 일부만 쓰이거나 끊겨도 나머지를 다시 쓴다."""
    view = memoryview(data)
    while view:
        try:
            n = os.write(fd, view)
        except InterruptedError:
            continue
        view = view[n:]


def _view_draw(fd: int, lines: List[str]) -> None:
    out = "".join(f"\x1b[{i + 1};1H\x1b[2K{line}\x1b[0m" for i, line in enumerate(lines))
    _write_all(fd, out.encode("utf-8", "replace"))


def cmd_view(a) -> int:
    import select
    import signal
    import termios
    import tty

    fin, fout = sys.stdin.fileno(), sys.stdout.fileno()
    is_tty = os.isatty(fin)
    old = termios.tcgetattr(fin) if is_tty else None
    resized = [True]

    def on_term(signum, frame):
        raise SystemExit(0)

    def on_winch(signum, frame):
        resized[0] = True

    prev_term = signal.signal(signal.SIGTERM, on_term)
    prev_winch = signal.signal(signal.SIGWINCH, on_winch)
    viewer = Viewer()
    try:
        if is_tty:
            tty.setraw(fin)
        _write_all(fout, b"\x1b[?1049h\x1b[?25l\x1b[2J")
        last: Optional[List[str]] = None
        buf = b""
        while True:
            changed = viewer.reload()
            size = shutil.get_terminal_size((80, 24))
            width, rows = max(10, size.columns), max(3, size.lines)
            if resized[0]:
                resized[0] = False
                last = None
                _write_all(fout, b"\x1b[2J")
            frame = viewer.frame(width, rows, time.time())
            if changed or frame != last:
                _view_draw(fout, frame)
                last = frame
            try:
                ready, _, _ = select.select([fin], [], [], VIEW_POLL_S)
            except InterruptedError:
                continue
            if not ready:
                continue
            else:
                chunk = os.read(fin, 1024)
                if not chunk:
                    return 0
                buf += chunk
                keys, buf = parse_keys(buf)
            for k in keys:
                if viewer.key(k):
                    return 0
            if buf:
                more, _, _ = select.select([fin], [], [], VIEW_ESC_WAIT_S)
                if not more:  # 뒤에 글자가 없으면 Esc 하나(돌아가기)
                    buf = b""
                    if viewer.key("esc"):
                        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        # q · 예외 · Ctrl-C · SIGTERM 모두 터미널을 되돌린다
        try:
            _write_all(fout, b"\x1b[0m\x1b[?25h\x1b[?1049l")
        except OSError:
            pass
        if old is not None:
            termios.tcsetattr(fin, termios.TCSANOW, old)  # 출력이 막혀도 기다리지 않는다
        signal.signal(signal.SIGTERM, prev_term)
        signal.signal(signal.SIGWINCH, prev_winch)


LOCAL_CMDS = {"bar": cmd_bar, "view": cmd_view}


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="seat.py", description="herdr 지휘 자리")
    sub = p.add_subparsers(dest="cmd", required=True)
    up = sub.add_parser("up", help="seat 워크스페이스와 지휘 · 상태판 칸을 만든다")
    tr = sub.add_parser("track", help="트랙 칸을 띄운다")
    bd = sub.add_parser("board", help="상태판")
    sub.add_parser("bar", help="탭 줄 오른쪽 한 줄(board.json만 읽는다)")
    sub.add_parser("view", help="오른쪽 칸: 내 일과 지난 일(읽기 전용, 숫자 키로 스레드 열기)")
    for sp in (up, tr, bd):
        sp.add_argument("--session")
    for sp in (up, tr):
        sp.add_argument("--cwd", default=os.getcwd())
    for sp in (up, bd):
        sp.add_argument("--conductor", default=CONDUCTOR)
        sp.add_argument("--timeout-min", type=float, default=15)
        sp.add_argument("--interval", type=float, default=2)
        sp.add_argument("--gh-interval", type=float, default=300)
    tr.add_argument("track")
    tr.add_argument("--role", required=True)
    tr.add_argument("--prompt")
    return p


def main(argv) -> int:
    argv = list(argv)
    claude_args: List[str] = []
    if "--" in argv:
        i = argv.index("--")
        argv, claude_args = argv[:i], argv[i + 1:]
    a = _parser().parse_args(argv)
    a.claude_args = claude_args
    if a.cmd in LOCAL_CMDS:  # herdr를 부르지 않아 칸 밖에서도 돈다
        return LOCAL_CMDS[a.cmd](a)
    if a.cmd == "up" and any(x in ("-n", "--name") or x.startswith("--name=") for x in claude_args):
        _warn("claude 세션 이름은 herdr 이름과 같게 seat가 준다. -n 대신 --conductor로 정한다")
        return 2
    if a.cmd == "track":
        if a.role not in ROLES:
            _warn(f"--role은 verify · impl 중 하나다: {a.role!r}")
            return 2
        name = _track_name(a.track, a.role, a.claude_args)
        if not NAME_RE.fullmatch(name):
            _warn(f"이름 {name}이 [a-z][a-z0-9_-]{{0,31}}에 맞지 않는다")
            return 2
    if os.environ.get("HERDR_ENV") != "1" and not a.session:
        _warn("herdr 칸 밖이다. 기본 세션을 건드리지 않으려고 --session 없이는 herdr를 부르지 않는다")
        return 2
    h = Herdr(a.session)
    try:
        return {"up": cmd_up, "track": cmd_track, "board": cmd_board}[a.cmd](h, a)
    except HerdrError as e:
        _warn(f"herdr 오류: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
