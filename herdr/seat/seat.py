#!/usr/bin/env python3
"""herdr seat board — 지휘 자리 상태판.

이 파일의 코어(Board · wake_line)는 시계 · 파일 · 프로세스를 부르지 않는다.
시각과 herdr `agent list` 결과는 인자로만 받는다. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import argparse
import base64
import glob
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import struct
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
        waiting: 열린 질문이 있는 칸 이름 집합. 그 칸의 idle · done · unknown 구간은 시간 초과로 깨우지 않는다.
        restarts: 칸 이름 → 그 트랙 질문이 닫힌 시각. 시간 초과는 구간 시작과 닫힌 시각 중 늦은 쪽부터 잰다.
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


LABEL_RE = re.compile(r"F([1-9][0-9]*)")


def questions_state(lines) -> dict:
    """질문 파일 줄 → asks(이름표 → 질문 줄) · closed(이름표 → 처음 닫은 줄) · bad(못 읽은 줄 수)."""
    asks: Dict[str, dict] = {}
    closed: Dict[str, dict] = {}
    bad = 0
    for line in lines:
        if not str(line).strip():
            continue
        try:
            obj = json.loads(line)
        except (ValueError, TypeError):
            bad += 1
            continue
        if not isinstance(obj, dict) or not obj.get("type") or not obj.get("label"):
            bad += 1
            continue
        kind, label = obj["type"], obj["label"]
        if kind == "ask":
            asks.setdefault(label, obj)
        elif kind in ("answer", "withdraw"):
            closed.setdefault(label, obj)
    return {"asks": asks, "closed": closed, "bad": bad}


def open_questions(state: dict) -> list:
    return [q for label, q in state["asks"].items() if label not in state["closed"]]


def next_label(state: dict) -> str:
    nums = [int(m.group(1)) for m in (LABEL_RE.fullmatch(str(k)) for k in state["asks"]) if m]
    return f"F{max(nums, default=0) + 1}"


def validate_ask(fields: dict) -> Optional[str]:
    for k in ("track", "repo", "title", "question"):
        if not str(fields.get(k) or "").strip():
            return f"--{k}가 비었다"
    options = fields.get("options") or []
    if len(options) < 2:
        return "선택지(--option)가 2개 이상이어야 한다"
    keys = [o.get("key") for o in options]
    if len(set(keys)) != len(keys):
        return f"선택지 키가 겹친다: {keys}"
    if fields.get("recommend") not in keys:
        return f"추천 {fields.get('recommend')!r}이 선택지 키 {keys}에 없다"
    return None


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


def phase_text(entries) -> str:
    """(수정 시각, index.json 글) 목록 → 트랙 줄 단계 칸 글."""
    if not entries:
        return "-"
    parsed = [(mtime, p) for mtime, p in ((m, parse_phase(t)) for m, t in entries) if p is not None]
    if not parsed:
        return "단계 ?"
    pool = [x for x in parsed if not x[1]["complete"]] or parsed
    p = max(pool, key=lambda x: x[0])[1]
    return f"{progress_bar(p['done'], p['total'])} {p['done']}/{p['total']} {p['current']}".rstrip()


_PHASE_HEAD_RE = re.compile(r"[▓░]+ \d+/\d+")


def sidebar_step(phase: str, minutes: int) -> str:
    """사이드바 $step 글: 막대 · 완료/전체 · 몇 분째. step 이름은 뺀다(기본 폭 26칸에서 잘려서).
    몇 분째는 상태판 트랙 줄 「n분」과 같은 값이다. 단계를 못 읽으면 몇 분째만."""
    parts = str(phase or "").split(" ")
    head = " ".join(parts[:2])
    if len(parts) >= 2 and _PHASE_HEAD_RE.fullmatch(head):
        return f"{head} {minutes}분"
    return f"{minutes}분"


_CONDUCTOR_WORD = {"idle": "쉼", "done": "쉼", "working": "일함", "blocked": "승인 창", "unknown": "?"}
_TRACK_MARK = {"working": "▶", "idle": "·", "done": "✓", "blocked": "!", "unknown": "?"}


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
    head = [_hhmm(model.get("at")), f"지휘 {word}",
            f"깨움 {wakes.get('today', 0)}(헛 {wakes.get('idle', 0)})",
            f"출력 {fmt_tokens(model.get('output_today'))}"]
    if wakes.get("unknown"):
        head.append(f"판정 못 함 {wakes['unknown']}")
    head += [str(w) for w in model.get("warnings") or []]
    lines = _fold(head, width)

    finn = model.get("finn") or []
    gh = model.get("gh") or {}
    gh_ok = gh.get("ok", True)

    def finn_line(f: dict) -> str:
        kind = f.get("kind")
        if kind == "blocked":
            return f" 승인 {f.get('name')}  {f.get('minutes', 0)}분"
        if kind == "question":
            mark = " ⛔" if f.get("blocks") else ""
            return f" {f.get('label')}{mark} {_short_track(str(f.get('track') or ''), prefixes)}: {f.get('title')}"
        return f" PR {f.get('repo')}#{f.get('number')} {f.get('title')}"

    order = {"blocked": 1, "question": 2, "pr": 3}

    def rank(f: dict) -> int:
        if f.get("kind") == "question" and f.get("blocks"):
            return 0
        return order.get(f.get("kind"), 3)

    items = sorted((f for f in finn if gh_ok or f.get("kind") != "pr"), key=rank)
    rows = [finn_line(f) for f in items]
    if not gh_ok:
        rows.append(f" PR gh 확인 실패 (마지막 {_hhmm(gh.get('last_ok'))})")
    if items:
        lines.append(f"Finn 차례 {len(items)}")
    elif not gh_ok:
        lines.append("Finn 차례")
    else:
        lines.append("Finn 차례 없음")
    lines += rows

    lines.append("트랙")
    for t in model.get("tracks") or []:
        track = str(t.get("track") or "")
        name = _short_track(track, prefixes)
        role = _ROLE_LABEL.get(t.get("role"))
        if role:
            name += " " + role
        phase = str(t.get("phase") or "-")
        if t.get("waiting"):
            parts = phase.split(" ", 2)
            phase = " ".join(parts[:2] + ["답 대기"]) if len(parts) >= 2 and "/" in parts[1] else "답 대기"
        mark = _TRACK_MARK.get(t.get("state"), "?")
        lines.append(f" {mark} {name} {phase} {t.get('minutes', 0)}분")

    cleanup = model.get("cleanup")
    if cleanup is None:
        lines.append("정리 지휘 설정 없음")
    else:
        a, b = (list(cleanup.get("verify") or [0, 0]) + [0, 0])[:2]
        lines.append(f"정리 지울 worktree {len(cleanup.get('worktrees') or [])} · 검사 {a}/{b}")

    return "\n".join(_fit(l, width) for l in lines) + "\n"


# ---- 상태판 판정 규칙 (입출력 없음) ----

def new_alerts(seen: set, open_qs: list, first: bool) -> Tuple[list, set]:
    """처음 본 이름표 중 트랙을 멈추는 질문과 새 seen. 첫 바퀴면 울리지 않고 seen만 채운다."""
    seen = set(seen)
    alerts = []
    for q in open_qs:
        label = q.get("label")
        if label in seen:
            continue
        seen.add(label)
        if not first and q.get("blocks"):
            alerts.append(q)
    return alerts, seen


_WORK_RES = (re.compile(r"\bseat\.py\s+(ask|track)\b"), re.compile(r"\bherdr\s+pane\s+close\b"))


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
UP_CONDUCTOR_RATIO = 0.4  # 지휘 40 : 오른쪽 60
UP_BOARD_RATIO = 0.25  # 오른쪽 위 상태판 25 : 아래 보는 칸 75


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
    board_pane = h("pane", "split", root_pane, "--direction", "right", "--ratio", f"{UP_CONDUCTOR_RATIO:g}",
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


def cmd_track(h: Herdr, a) -> int:
    name = f"{a.track}-{a.role}"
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


def _epoch_of(iso) -> Optional[float]:
    try:
        return datetime.fromisoformat(iso).timestamp()
    except (TypeError, ValueError):
        return None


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
        self._seen: set = set()  # 본 질문 이름표
        self._first = True  # 첫 바퀴는 이미 있던 질문으로 울리지 않는다
        self._meta: Dict[str, Tuple[tuple, float]] = {}  # 칸 → (지난 보고 값, 보고 시각)
        self._cleanup_sig: Optional[tuple] = None  # (경로, 종류, 이유) 같은 이유가 이어지면 한 번만 쓴다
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
                p = prev or {}
                self._gh = {"ok": False, "last_ok": p.get("last_ok"), "prs": p.get("prs") or [],
                            "candidates": p.get("candidates") or []}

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
                "output_today": None, "warnings": warnings, "repo_prefixes": [], "finn": [], "tracks": [],
                "cleanup": None, "gh": {"ok": True, "last_ok": None}}

    def _questions(self, opened: list, warnings: List[str]) -> Tuple[list, set, dict]:
        """(열린 질문, waiting 칸 이름들, restarts 칸 이름 → 닫힌 시각)."""
        state = questions_state(_read_lines(os.path.join(self.state, "questions.jsonl")))
        if state["bad"]:
            warnings.append(f"질문 파일 {state['bad']}줄 못 읽음")
        open_qs = open_questions(state)
        names_of: Dict[str, set] = {}
        for t in opened:
            if t.get("track"):
                names_of.setdefault(t["track"], set()).add(t.get("name"))
        waiting = set()
        for q in open_qs:
            waiting |= names_of.get(q.get("track"), set())
        closed_at: Dict[str, float] = {}
        for label, row in state["closed"].items():
            track = state["asks"].get(label, {}).get("track")
            at = _epoch_of(row.get("at"))
            if track and at is not None:
                closed_at[track] = max(closed_at.get(track, at), at)
        restarts = {name: at for track, at in closed_at.items() for name in names_of.get(track, set())}
        return open_qs, waiting, restarts

    @staticmethod
    def _phase(cwd) -> str:
        if not isinstance(cwd, str):
            return "-"
        entries = []
        for path in phase_index_paths(cwd):
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    entries.append((os.path.getmtime(path), f.read()))
            except OSError:
                continue
        return phase_text(entries)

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

    def _report_meta(self, pane: str, step: str, waiting: str, now: float, warnings: List[str]) -> None:
        """사이드바 칸 메타데이터. 값이 같고 30초가 안 지났으면 다시 보고하지 않는다."""
        value = (step, waiting)
        last = self._meta.get(pane)
        if last is not None and last[0] == value and now - last[1] < META_REFRESH_S:
            return
        try:
            self.h("pane", "report-metadata", pane, "--source", "seat", "--token", f"step={step}",
                   "--token", f"waiting={waiting}", "--ttl-ms", str(META_TTL_MS))
        except HerdrError:
            self._meta.pop(pane, None)
            if "사이드바 보고 실패" not in warnings:
                warnings.append("사이드바 보고 실패")
            return
        self._meta[pane] = (value, now)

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
        open_qs, waiting, restarts = self._questions(opened, warnings)
        tick = self.board.tick(agents, now, tracks={t.get("name") for t in opened},
                               waiting=waiting, restarts=restarts,
                               track_of={t.get("name"): t.get("track") or t.get("name") for t in opened})
        for title, body in tick.notifications:
            self._notify(title, body, warnings)
        alerts, self._seen = new_alerts(self._seen, open_qs, first=self._first)
        self._first = False
        for q in alerts:
            self._notify("결정 대기", f"{q.get('label')} {q.get('track')}: {q.get('title')}", warnings)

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

        conf = conductor_conf()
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
        for row in tick.rows:
            # 트랙 줄은 장부에 열린 트랙만. 칸이 뜬 바퀴에 장부 줄이 아직 없으면 다음 바퀴에 보인다
            if row["name"] not in watched:
                continue
            name = row["name"]
            start = latest.get(name) or {}
            if row["status"] == "blocked":
                finn.append({"kind": "blocked", "name": name, "minutes": row["minutes"]})
            cwd = start.get("cwd")
            phase = self._phase(cwd)
            waiting_word = "승인 창" if row["status"] == "blocked" else ("답 대기" if row.get("waiting") else "")
            if row.get("pane_id"):
                self._report_meta(row["pane_id"], sidebar_step(phase, row["minutes"]), waiting_word, now, warnings)
            tracks.append({
                "name": name,
                "track": start.get("track") or name,
                "role": start.get("role"),
                "state": row["status"],
                "phase": phase,
                "waiting": bool(row.get("waiting")),
                "minutes": row["minutes"],
                "worktree": _tilde(cwd) if isinstance(cwd, str) else None,
            })
        for q in open_qs:
            finn.append({"kind": "question", "label": q.get("label"), "track": q.get("track"),
                         "title": q.get("title"), "blocks": bool(q.get("blocks"))})
        for pr in gh.get("prs") or []:
            finn.append(dict(pr, kind="pr"))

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
            "repo_prefixes": [os.path.basename(r.rstrip("/")) for r in (conf or {}).get("repos") or []],
            "finn": finn,
            "tracks": tracks,
            "cleanup": cleanup,
            "gh": {"ok": gh.get("ok", True), "last_ok": gh.get("last_ok")},
        }
        self._write_model(model, warnings)
        return render_board(model, width)


def cmd_board(h: Herdr, a) -> int:
    loop = BoardLoop(h, a.conductor, a.timeout_min, a.gh_interval)
    try:
        while True:
            # 마지막 칸에 닿으면 접히는 터미널이 있어 한 칸 남긴다
            width = max(20, shutil.get_terminal_size((81, 24)).columns - 1)
            text = loop.once(time.time(), width)
            sys.stdout.write("\x1b[H\x1b[2J" + text)
            sys.stdout.flush()
            time.sleep(a.interval)
    except KeyboardInterrupt:
        return 0


# ---- 지휘 설정 · 머지된 worktree 찾기 · 검사 수 (셸, 아무것도 지우지 않는다) ----

SCAN_TIMEOUT_S = 10


def conductor_conf() -> Optional[dict]:
    """지휘 설정 → {"seat": 실제 경로, "repos": [실제 경로 …]}. 없거나 깨졌으면 None."""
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
    return {"seat": real(seat_dir) if seat_dir else None,
            "repos": [real(r) for r in data["repos"] if isinstance(r, str) and r]}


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
    """진행도 · 정리 판정이 볼 phases/*/index.json. 이 브랜치가 바꾼 phase만 본다(사용자 결정 2026-12-05).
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


def gh_scan(conf: dict, prev: Optional[dict], now: float) -> dict:
    """머지 대기 PR과 지울 worktree 후보. gh가 하나라도 실패하면 이전 값을 그대로 두고 ok=False."""
    prs: List[dict] = []
    candidates: List[dict] = []
    try:
        for repo in conf.get("repos") or []:
            porcelain = _run(["git", "-C", repo, "worktree", "list", "--porcelain"])
            if porcelain is None:
                continue  # git이 실패한 레포만 건너뛴다
            name = os.path.basename(repo.rstrip("/"))
            for pr in _gh_json(["pr", "list", "--state", "open", "--json", "number,title,isDraft,headRefName"], repo):
                if isinstance(pr, dict) and not pr.get("isDraft"):
                    prs.append({"repo": name, "number": pr.get("number"), "title": pr.get("title")})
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
        prev = prev or {}
        return {"ok": False, "last_ok": prev.get("last_ok"), "prs": prev.get("prs") or [],
                "candidates": prev.get("candidates") or []}
    return {"ok": True, "last_ok": now, "prs": prs, "candidates": candidates}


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


def _questions_path() -> str:
    return os.path.join(_state_dir(), "questions.jsonl")


def _questions() -> dict:
    return questions_state(_read_lines(_questions_path()))


def _tilde(path: str) -> str:
    home = os.path.expanduser("~").rstrip("/")
    if home and (path == home or path.startswith(home + "/")):
        return "~" + path[len(home):]
    return path


def cmd_ask(a) -> int:
    options = []
    for opt in a.option or []:
        if not 2 <= len(opt) <= 3:
            _warn(f"--option은 <키> <글> [<고르면 생기는 일>]이다: {opt}")
            return 2
        o = {"key": opt[0], "text": opt[1]}
        if len(opt) == 3:
            o["effect"] = opt[2]
        options.append(o)
    fields = {"track": a.track, "repo": a.repo, "title": a.title, "question": a.question,
              "options": options, "recommend": a.recommend}
    err = validate_ask(fields)
    if err:
        _warn(err)
        return 2
    label = next_label(_questions())
    row = {"type": "ask", "label": label, "at": _now_iso(), **fields, "reason": a.reason}
    if a.doc:
        row["doc"] = _tilde(a.doc)
    row["blocks"] = bool(a.blocks)
    _append_jsonl(_questions_path(), row)
    print(label)
    return 0


def _open_ask(state: dict, label: str) -> Optional[dict]:
    q = state["asks"].get(label)
    if q is None:
        _warn(f"모르는 이름표다: {label}")
        return None
    if label in state["closed"]:
        _warn(f"이미 닫힌 질문이다: {label} ({state['closed'][label].get('type')})")
        return None
    return q


def cmd_answer(a) -> int:
    q = _open_ask(_questions(), a.label)
    if q is None:
        return 1
    keys = [o.get("key") for o in q.get("options") or []]
    if a.key not in keys:
        _warn(f"{a.label}의 선택지 {keys}에 {a.key!r}가 없다")
        return 1
    _append_jsonl(_questions_path(), {"type": "answer", "label": a.label, "at": _now_iso(),
                                      "choice": a.key, "reason": a.reason, "by": a.by})
    return 0


def cmd_withdraw(a) -> int:
    if _open_ask(_questions(), a.label) is None:
        return 1
    _append_jsonl(_questions_path(), {"type": "withdraw", "label": a.label, "at": _now_iso(),
                                      "reason": a.reason})
    return 0


def cmd_label(a) -> int:
    state = _questions()
    q = state["asks"].get(a.label)
    if q is None:
        _warn(f"모르는 이름표다: {a.label}")
        return 1
    out = {k: q.get(k) for k in ("label", "track", "repo", "title", "doc", "options", "recommend")}
    out["blocks"] = bool(q.get("blocks"))
    out["open"] = a.label not in state["closed"]
    print(json.dumps(out, ensure_ascii=False))
    return 0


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


# ---- 보는 칸 (seat.py view): 읽기 전용 터미널 앱. curses 없이 직접 그린다 ----

_FENCE_RE = re.compile(r"\s{0,3}(`{3,}|~{3,})")
_IMAGE_LINE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_ANSI_TOKEN_RE = re.compile(r"\x1b\[[0-9;:?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]")


def split_doc(text: str) -> List[Tuple[str, str]]:
    """설계서 글 → (text, 글 덩어리) · (image, 그림 줄) · (mermaid, 울타리까지 든 블록 원문).
    그림 줄은 코드 울타리 밖에서 줄 전체가 이미지 하나인 줄. mermaid 블록은 여는 줄 정보 글이 mermaid인 닫힌 울타리.
    빈칸 · 빈 줄만 있는 글 덩어리는 넣지 않는다."""
    out: List[Tuple[str, str]] = []
    buf: List[str] = []
    fence: Optional[str] = None
    mmd: Optional[int] = None  # 지금 mermaid 블록이 buf에서 시작한 자리

    def flush():
        if buf and "\n".join(buf).strip():
            out.append(("text", "\n".join(buf)))
        buf.clear()

    for line in text.splitlines():
        m = _FENCE_RE.match(line)
        if fence is None and m:
            fence = m.group(1)[0] * 3
            if line[m.end():].strip() == "mermaid":
                mmd = len(buf)
        elif fence is not None and m and m.group(1).startswith(fence):
            fence = None
            if mmd is not None:
                block = buf[mmd:] + [line]
                del buf[mmd:]
                mmd = None
                flush()
                out.append(("mermaid", "\n".join(block)))
                continue
        elif fence is None and _IMAGE_LINE_RE.fullmatch(line.strip()):
            flush()
            out.append(("image", line.strip()))
            continue
        buf.append(line)
    flush()
    return out


def _mermaid_source(block: str) -> str:
    """split_doc의 mermaid 블록(여는 · 닫는 울타리 포함) → 안쪽 원문."""
    return "\n".join(block.splitlines()[1:-1])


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


GLOW_TIMEOUT_S = 10
GLOW_MISSING = "서식을 보려면 glow가 필요하다: brew install glow"

# ---- 보는 칸 그림: worktree 안 PNG · SVG를 Kitty 그래픽으로 ----

RSVG_TIMEOUT_S = 10
RSVG_WIDTH = 1600
RSVG_MISSING = "SVG를 그리려면 rsvg-convert가 필요하다: brew install librsvg"
MMDC_TIMEOUT_S = 60  # mmdc는 브라우저를 띄워 그려서 rsvg보다 오래 걸린다(추정)
MMDC_WIDTH = 1600  # --size(가로 최대). mermaid-cli 12.2.0에는 -w가 없다(종료 1, 2026-12-06 실측)
MMDC_TERM_WAIT_S = 3  # SIGTERM 뒤 puppeteer가 브라우저를 끌 때까지 기다리는 시간
MMDC_MISSING = "mermaid 그림을 보려면 mmdc가 필요하다: brew install mermaid-cli"
MMDC_BUSY = "mermaid 그림 만드는 중"
MMDC_FAILED = "mermaid 그림 변환 실패"
KITTY_CHUNK = 4096
KITTY_DELETE = b"\x1b_Ga=d\x1b\\"
_PNG_SIG = b"\x89PNG\r\n\x1a\n"


def image_path(doc_path: str, link: str, root: str) -> Tuple[Optional[str], str]:
    """그림 링크 → (풀린 실제 경로 또는 None, ok · outside · missing). 파일을 열지 않는다(realpath · stat만)."""
    if "://" in link or os.path.isabs(link):
        return None, "outside"
    real = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(doc_path)), link))
    top = os.path.realpath(root)
    if real != top and not real.startswith(top.rstrip(os.sep) + os.sep):
        return None, "outside"
    if not os.path.isfile(real):
        return None, "missing"
    return real, "ok"


def png_size(data: bytes) -> Optional[Tuple[int, int]]:
    """PNG 머리(IHDR)의 (가로, 세로). PNG가 아니면 None."""
    if len(data) < 24 or not data.startswith(_PNG_SIG) or data[12:16] != b"IHDR":
        return None
    w, h = struct.unpack(">II", data[16:24])
    return (w, h) if w > 0 and h > 0 else None


def fit_cells(img_w: int, img_h: int, cols: int, rows: int, cell_w: int, cell_h: int) -> Tuple[int, int]:
    """비율을 지켜 cols × rows 칸 안에 맞는 (c, r). 둘 다 1 이상."""
    cols, rows = max(1, cols), max(1, rows)
    scale = min(cols * cell_w / img_w, rows * cell_h / img_h)
    c = min(cols, max(1, int(round(img_w * scale / cell_w))))
    r = min(rows, max(1, int(round(img_h * scale / cell_h))))
    return c, r


def kitty_chunks(png: bytes, c: int, r: int) -> List[bytes]:
    """PNG를 Kitty 그래픽 신호 덩어리로. 덩어리마다 base64 4096바이트 이하, 마지막만 m=0."""
    data = base64.b64encode(png)
    pieces = [data[i:i + KITTY_CHUNK] for i in range(0, len(data), KITTY_CHUNK)] or [b""]
    out = []
    for i, piece in enumerate(pieces):
        more = b"1" if i < len(pieces) - 1 else b"0"
        head = b"a=T,f=100,c=%d,r=%d,q=2,m=%s" % (c, r, more) if i == 0 else b"m=" + more
        out.append(b"\x1b_G" + head + b";" + piece + b"\x1b\\")
    return out


def _git_root(path: str) -> str:
    """path가 든 worktree 루트(.git이 있는 가장 가까운 위 폴더). 없으면 path의 폴더."""
    start = d = os.path.dirname(os.path.realpath(path))
    while True:
        if os.path.exists(os.path.join(d, ".git")):
            return d
        up = os.path.dirname(d)
        if up == d:
            return start
        d = up

VIEW_POLL_S = 0.5  # 키가 없어도 이 간격으로 파일 수정 시각을 본다
VIEW_ESC_WAIT_S = 0.05  # Esc 뒤 이만큼 글자가 없으면 Esc 하나(화살표 신호와 가른다)
_VIEW_KEYS = {b"\x1b[A": "up", b"\x1b[B": "down", b"\x1b[C": "right", b"\x1b[D": "left",
              b"\x1bOA": "up", b"\x1bOB": "down", b"\x1bOC": "right", b"\x1bOD": "left",
              b"\x1b[5~": "pgup", b"\x1b[6~": "pgdn", b"\t": "tab", b"\r": "enter", b"\n": "enter",
              b" ": "space", b"j": "down", b"k": "up", b"q": "quit", b"\x03": "quit",
              b"n": "next", b"p": "prev"}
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


def _finn_order(item: dict) -> int:
    kind = item.get("kind")
    if kind == "question":
        return 0 if item.get("blocks") else 1
    return {"blocked": 2, "pr": 3}.get(kind, 4)


def _item_key(item: dict) -> str:
    kind = item.get("kind")
    if kind == "question":
        return f"q:{item.get('label')}"
    if kind == "blocked":
        return f"b:{item.get('name')}"
    return f"p:{item.get('repo')}#{item.get('number')}"


def _newest_doc(worktree) -> Optional[str]:
    if not isinstance(worktree, str):
        return None
    root = os.path.expanduser(worktree)
    docs = glob.glob(os.path.join(glob.escape(root), "docs", "*", "DESIGN-DOC.md"))
    best = None
    for d in docs:
        try:
            m = os.path.getmtime(d)
        except OSError:
            continue
        if best is None or m > best[0]:
            best = (m, d)
    return best[1] if best else None


class Viewer:
    """보는 칸 상태와 그리기. 파일은 읽기만 한다."""

    def __init__(self):
        self.state = _state_dir()
        self.board_path = os.path.join(self.state, "board.json")
        self.q_path = os.path.join(self.state, "questions.jsonl")
        self.board: Optional[dict] = None
        self.questions = questions_state([])
        self._mtimes: Dict[str, Optional[float]] = {}
        self.tab = "finn"
        self.selected: Optional[str] = None  # 고른 항목 열쇠(목록이 바뀌어도 같은 항목을 따라간다)
        self.initial: Optional[set] = None  # 켤 때 있던 질문 이름표
        self.visited: set = set()  # 고른 적 있는 질문 이름표
        self.message = ""
        self.doc_override: Optional[Tuple[str, str]] = None  # (트랙, 경로) 질문에서 Enter로 연 설계서
        self.doc_index = 0
        self.doc_open = False  # 설계서 탭: False면 목록, True면 상세(본문)
        self._summaries: Dict[str, Tuple[List[str], Tuple[str, int]]] = {}  # 경로 → (원문 줄, (제목, 그림 수))
        self.scroll = 0
        self._doc_cache: Dict[str, Tuple[float, List[str]]] = {}
        self._glow_cache: Dict[Tuple[str, int], List[str]] = {}  # (덩어리 sha256, 너비) → 줄(메모리에만)
        self._image_rows: List[int] = []  # 지금 설계서 몸통에서 그림 줄 자리
        self._image_links: List[str] = []  # 같은 순서의 그림 링크(mermaid 블록이면 그 원문 블록)
        self._image_mmd: List[bool] = []  # 같은 순서로, mermaid 블록인가
        self._mmd_failed: set = set()  # 변환이 실패한 mermaid 원문 sha256(이 보는 칸이 도는 동안 코드 그대로)
        self.pending_mmd: Optional[str] = None  # 안내 줄을 그린 뒤 변환할 mermaid 원문
        self.showing: Optional[bytes] = None  # 지금 보이는 그림 PNG
        self.drawn_at: Optional[Tuple[int, int]] = None  # 그림을 그린 칸 크기(바뀌면 다시 그린다)
        self.dismissed = False  # 그림을 막 닫았다(지우는 신호 · 글 화면 다시 그리기)
        self.page = 10

    # ── 읽기 ──
    def _mtime(self, path: str) -> Optional[float]:
        try:
            return os.path.getmtime(path)
        except OSError:
            return None

    def reload(self) -> bool:
        """두 파일 중 바뀐 것만 다시 읽는다. 돌려줌: 바뀌었나."""
        changed = False
        m = self._mtime(self.board_path)
        if m != self._mtimes.get("board", -1):
            self._mtimes["board"] = m
            try:
                with open(self.board_path, encoding="utf-8") as f:
                    data = json.load(f)
                self.board = data if isinstance(data, dict) else None
            except (OSError, ValueError):
                self.board = None
            changed = True
        m = self._mtime(self.q_path)
        if m != self._mtimes.get("q", -1):
            self._mtimes["q"] = m
            self.questions = questions_state(_read_lines(self.q_path))
            changed = True
        if self.initial is None:
            self.initial = {i.get("label") for i in self.items() if i.get("kind") == "question"}
        return changed

    def items(self) -> List[dict]:
        finn = (self.board or {}).get("finn")
        rows = [i for i in finn if isinstance(i, dict)] if isinstance(finn, list) else []
        return sorted(rows, key=_finn_order)

    def _sel_index(self, items: List[dict]) -> int:
        keys = [_item_key(i) for i in items]
        if self.selected in keys:
            return keys.index(self.selected)
        return 0

    def _is_new(self, item: dict) -> bool:
        label = item.get("label")
        return (item.get("kind") == "question" and self.initial is not None and label not in self.initial
                and label not in self.visited)

    def track_docs(self) -> List[Tuple[str, str]]:
        prefixes = (self.board or {}).get("repo_prefixes") or []
        out = []
        tracks = (self.board or {}).get("tracks")
        for t in tracks if isinstance(tracks, list) else []:
            if not isinstance(t, dict):
                continue
            doc = _newest_doc(t.get("worktree"))
            if doc and doc not in [d for _, d in out]:
                out.append((_short_track(str(t.get("track") or t.get("name") or ""), prefixes), doc))
        return out

    def current_doc(self) -> Optional[Tuple[str, str]]:
        if self.doc_override:
            return self.doc_override
        docs = self.track_docs()
        if not docs:
            return None
        self.doc_index %= len(docs)
        return docs[self.doc_index]

    def doc_lines(self, path: str) -> Optional[List[str]]:
        m = self._mtime(path)
        if m is None:
            return None
        cached = self._doc_cache.get(path)
        if cached and cached[0] == m:
            return cached[1]
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                lines = f.read().expandtabs(4).splitlines()
        except OSError:
            return None
        self._doc_cache[path] = (m, lines)
        return lines

    # ── 키 ──
    def key(self, k: str) -> bool:
        """키 하나를 처리한다. 돌려줌: 끝내나."""
        self.message = ""
        if k == "quit":
            return True
        if self.showing is not None:  # 그림을 보는 중이면 어떤 키든 닫기만 한다
            self.showing, self.drawn_at, self.dismissed = None, None, True
            return False
        if k == "tab":
            self.tab = "doc" if self.tab == "finn" else "finn"
            self.doc_override = None
            self.doc_open = False
            self.scroll = 0
            return False
        if self.tab == "finn":
            items = self.items()
            if k in ("up", "down") and items:
                i = self._sel_index(items) + (1 if k == "down" else -1)
                i = max(0, min(len(items) - 1, i))
                self.selected = _item_key(items[i])
                if items[i].get("kind") == "question":
                    self.visited.add(items[i].get("label"))
            elif k == "enter" and items:
                item = items[self._sel_index(items)]
                self.selected = _item_key(item)
                if item.get("kind") == "question":
                    self.visited.add(item.get("label"))
                ask = self.questions["asks"].get(item.get("label")) if item.get("kind") == "question" else None
                doc = (ask or {}).get("doc")
                path = os.path.expanduser(doc) if isinstance(doc, str) and doc else None
                if path is None or not os.path.isfile(path):
                    self.message = "근거 설계서 없음"
                else:
                    prefixes = (self.board or {}).get("repo_prefixes") or []
                    self.doc_override = (_short_track(str(item.get("track") or ""), prefixes), path)
                    self.tab = "doc"
                    self.doc_open = True
                    self.scroll = 0
            return False
        # 설계서 탭 — 목록
        if not self.doc_open:
            if k == "esc":
                self.tab = "finn"
            elif k in ("up", "down"):
                n = len(self.track_docs())
                self.doc_index = max(0, min(n - 1, self.doc_index + (1 if k == "down" else -1)))
            elif k == "enter" and self.track_docs():
                self.doc_open = True
                self.scroll = 0
            return False
        # 설계서 탭 — 상세
        if k == "esc":
            self.doc_open = False
            self.doc_override = None
            self.scroll = 0
        elif k in ("left", "right") and not self.doc_override:
            self.doc_index += 1 if k == "right" else -1
            self.scroll = 0
        elif k == "up":
            self.scroll = max(0, self.scroll - 1)
        elif k == "down":
            self.scroll += 1
        elif k == "pgup":
            self.scroll = max(0, self.scroll - self.page)
        elif k in ("pgdn", "space"):
            self.scroll += self.page
        elif k == "enter" and self._image_rows:
            i = min(range(len(self._image_rows)), key=lambda j: abs(self._image_rows[j] - self.scroll))
            if self._image_mmd[i]:
                self.open_mermaid(_mermaid_source(self._image_links[i]))
            else:
                self.open_image(self._image_links[i])
        elif k == "next":
            self.scroll = next((r for r in self._image_rows if r > self.scroll), self.scroll)
        elif k == "prev":
            self.scroll = next((r for r in reversed(self._image_rows) if r < self.scroll), self.scroll)
        return False

    # ── 그림 ──
    def open_image(self, link: str) -> None:
        """그림 줄 링크를 PNG로 풀어 self.showing에 둔다. 안 되면 안내 한 줄(self.message)."""
        cur = self.current_doc()
        if cur is None:
            return
        path, why = image_path(cur[1], link, _git_root(cur[1]))
        if why == "outside":
            self.message = "worktree 밖 그림"
            return
        if path is None:
            self.message = f"그림 파일 없음: {link}"
            return
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            self.message = f"그림 파일 없음: {link}"
            return
        if path.lower().endswith(".svg"):
            data = self._svg_png(path, data, link)
            if data is None:
                return
        if png_size(data) is None:
            self.message = f"그림 변환 실패: {link}"
            return
        self.showing, self.drawn_at = data, None

    def _mmd_cache(self, src: str) -> str:
        return os.path.join(self.state, "img", "mmd-" + hashlib.sha256(src.encode("utf-8")).hexdigest() + ".png")

    def open_mermaid(self, src: str) -> None:
        """캐시가 있으면 바로 보이고, 없으면 안내 줄을 먼저 그리게 하고 변환을 미룬다(run_pending)."""
        if os.path.isfile(self._mmd_cache(src)):
            self._show_mermaid(src)
            return
        self.message = MMDC_BUSY
        self.pending_mmd = src

    def run_pending(self) -> None:
        """미룬 mermaid 변환을 한다. 화면 그리기 뒤에 부른다(안내 줄이 먼저 보인다)."""
        src, self.pending_mmd = self.pending_mmd, None
        if src is None:
            return
        cache = self._mmd_cache(src)
        if not os.path.isfile(cache) and not self._convert_mermaid(src, cache):
            self._mmd_failed.add(hashlib.sha256(src.encode("utf-8")).hexdigest())
            self.message = MMDC_FAILED
            return
        self.message = ""
        self._show_mermaid(src)

    def _show_mermaid(self, src: str) -> None:
        try:
            with open(self._mmd_cache(src), "rb") as f:
                data = f.read()
        except OSError:
            data = b""
        if png_size(data) is None:
            self._mmd_failed.add(hashlib.sha256(src.encode("utf-8")).hexdigest())
            self.message = MMDC_FAILED
            return
        self.showing, self.drawn_at = data, None

    @staticmethod
    def _convert_mermaid(src: str, cache: str) -> bool:
        """원문을 같은 폴더 임시 .mmd 파일로 넘겨 mmdc로 임시 PNG를 만들고, 끝까지 된 PNG만 캐시 이름으로 옮긴다.
        원문은 셸 · 인자에 넣지 않는다. 실패 · 시간 초과면 임시 파일을 지운다."""
        tmps: List[str] = []
        try:
            folder = os.path.dirname(cache)
            os.makedirs(folder, exist_ok=True)
            fd, mmd = tempfile.mkstemp(dir=folder, prefix=".", suffix=".mmd")
            tmps.append(mmd)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(src + "\n")
            fd, png = tempfile.mkstemp(dir=folder, prefix=".", suffix=".png")
            os.close(fd)
            tmps.append(png)
            # mmdc는 브라우저(puppeteer)를 새 프로세스 묶음으로 띄워 묶음째 SIGKILL해도 브라우저엔 닿지 않는다.
            # 시간 초과 · 끝내기면 SIGTERM으로 puppeteer가 브라우저를 끄게 하고, 그래도 남으면 SIGKILL한다
            p = subprocess.Popen(["mmdc", "-i", mmd, "-o", png, "--size", str(MMDC_WIDTH)], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            try:
                code = p.wait(timeout=MMDC_TIMEOUT_S)
            finally:
                if p.poll() is None:
                    try:
                        os.killpg(p.pid, signal.SIGTERM)
                        p.wait(timeout=MMDC_TERM_WAIT_S)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except OSError:
                        pass
                    p.wait()
            with open(png, "rb") as f:
                ok = code == 0 and png_size(f.read(24)) is not None
            if ok:
                os.replace(png, cache)
                tmps.remove(png)
            return ok
        except (OSError, subprocess.TimeoutExpired):
            return False
        finally:
            for t in tmps:
                try:
                    os.unlink(t)
                except OSError:
                    pass

    @staticmethod
    def _convert_svg(path: str, cache: str) -> bool:
        """rsvg-convert로 같은 폴더 임시 파일에 쓰고, 끝까지 된 PNG만 캐시 이름으로 옮긴다.
        실패 · 시간 초과 · 끝내기(SystemExit)면 임시 파일을 지운다(subprocess.run이 자식을 먼저 죽인다)."""
        tmp = None
        try:
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(cache), prefix=".", suffix=".png")
            os.close(fd)
            r = subprocess.run(["rsvg-convert", "-w", str(RSVG_WIDTH), "-o", tmp, path],
                               capture_output=True, timeout=RSVG_TIMEOUT_S)
            with open(tmp, "rb") as f:
                ok = r.returncode == 0 and png_size(f.read(24)) is not None
            if ok:
                os.replace(tmp, cache)
                tmp = None
            return ok
        except (OSError, subprocess.TimeoutExpired):
            return False
        finally:
            if tmp is not None:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

    def _svg_png(self, path: str, svg: bytes, link: str) -> Optional[bytes]:
        """SVG → PNG(상태 폴더 img/<sha256>.png에 캐시). 실패면 안내 한 줄과 None."""
        cache = os.path.join(self.state, "img", hashlib.sha256(svg).hexdigest() + ".png")
        if not os.path.isfile(cache):
            if shutil.which("rsvg-convert") is None:
                self.message = RSVG_MISSING
                return None
            if not self._convert_svg(path, cache):
                self.message = f"그림 변환 실패: {link}"
                return None
        try:
            with open(cache, "rb") as f:
                return f.read()
        except OSError:
            self.message = f"그림 변환 실패: {link}"
            return None

    # ── 설계서 글 서식 ──
    def _glow(self, chunk: str, width: int) -> List[str]:
        """글 덩어리 하나를 glow로 그린다. 같은 덩어리 · 같은 너비면 다시 부르지 않는다(실패도 기억)."""
        key = (hashlib.sha256(chunk.encode("utf-8")).hexdigest(), width)
        if key in self._glow_cache:
            return self._glow_cache[key]
        try:
            r = subprocess.run(["glow", "-s", "dark", "-w", str(max(1, width - 2)), "-"], input=chunk,
                               capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=GLOW_TIMEOUT_S)
            ok = r.returncode == 0
            out = r.stdout.splitlines() if ok else []
        except (OSError, subprocess.TimeoutExpired):
            ok, out = False, []
        lines = out if ok else chunk.splitlines() + ["글 서식 실패"]
        self._glow_cache[key] = lines
        return lines

    def render_doc(self, raw: List[str], width: int) -> List[str]:
        """설계서 원문 줄 → 화면 몸통 줄. glow가 없으면 원문과 설치 안내 한 줄.
        mermaid 블록은 mmdc가 있으면 그림 줄, 없거나 변환이 실패했으면 앞뒤 글과 한 덩어리로 코드 그대로."""
        has_glow = shutil.which("glow") is not None
        body: List[str] = [] if has_glow else [GLOW_MISSING]
        parts = split_doc("\n".join(raw))
        has_mmd = any(k == "mermaid" for k, _ in parts)
        has_mmdc = has_mmd and shutil.which("mmdc") is not None
        if has_mmd and not has_mmdc:
            body.append(MMDC_MISSING)
        merged: List[Tuple[str, str]] = []
        for kind, value in parts:
            if kind == "mermaid" and not (
                    has_mmdc and hashlib.sha256(_mermaid_source(value).encode("utf-8")).hexdigest()
                    not in self._mmd_failed):
                kind = "text"
            if kind == "text" and merged and merged[-1][0] == "text":
                merged[-1] = ("text", merged[-1][1] + "\n" + value)
            else:
                merged.append((kind, value))
        self._image_rows = []
        self._image_links = []
        self._image_mmd = []
        n = 0
        for kind, value in merged:
            if kind in ("image", "mermaid"):
                n += 1
                if kind == "mermaid":
                    link, alt = value, "mermaid"
                else:
                    m = _IMAGE_LINE_RE.fullmatch(value)
                    link = m.group(2) if m else value
                    alt = (m.group(1) if m else "") or os.path.basename(link)
                self._image_rows.append(len(body))
                self._image_links.append(link)
                self._image_mmd.append(kind == "mermaid")
                body.append(f"그림 {n} · {alt} · Enter로 보기")
            elif has_glow:
                body += self._glow(value, width)
            else:
                body += value.splitlines()
        return body

    # ── 그리기 ──
    def _stale(self, now: float) -> str:
        at = (self.board or {}).get("at")
        if isinstance(at, (int, float)) and not isinstance(at, bool) and now - at > BAR_STALE_S:
            return f"상태판 {int((now - at) // 60)}분 전"
        return ""

    def _head(self, left: str, right: str, width: int) -> str:
        if right and display_width(left) + 2 + display_width(right) <= width:
            return left + " " * (width - display_width(left) - display_width(right)) + right
        return left

    def _finn_lines(self, width: int, now: float) -> List[str]:
        stale = self._stale(now)
        right = "  ".join(x for x in (stale, "Tab 바꿈 · Enter 근거") if x)
        lines = [self._head("[Finn 차례]  설계서", right, width)]
        if self.board is None:
            lines.append("상태판 기록 없음")
            return lines
        items = self.items()
        if not items:
            lines.append("기다리는 것 없음")
            return lines
        prefixes = self.board.get("repo_prefixes") or []
        sel = self._sel_index(items)
        for i, it in enumerate(items):
            mark = "●" if i == sel else " "
            kind = it.get("kind")
            if kind == "question":
                stop = " ⛔" if it.get("blocks") else ""
                text = f"{mark} {it.get('label')}{stop} {_short_track(str(it.get('track') or ''), prefixes)}: " \
                       f"{it.get('title')}"
            elif kind == "blocked":
                text = f"{mark} 승인 {it.get('name')}  {it.get('minutes', 0)}분"
            else:
                text = f"{mark} PR {it.get('repo')}#{it.get('number')} {it.get('title')}"
            if self._is_new(it):
                text = _fit(text, max(1, width - 3)) + " 새"
            lines.append(text)
        lines.append("─" * max(1, width))
        lines += self._detail(items[sel])
        return lines

    def _detail(self, it: dict) -> List[str]:
        kind = it.get("kind")
        if kind == "blocked":
            return [f"승인 창: {it.get('name')}", f"{it.get('minutes', 0)}분째 기다림"]
        if kind == "pr":
            return [f"머지 대기 PR: {it.get('repo')}#{it.get('number')}", str(it.get("title") or "")]
        label = it.get("label")
        ask = self.questions["asks"].get(label)
        if ask is None:
            return [f"{label} {it.get('title')}", "질문 파일에 아직 이 질문이 없다"]
        out = [f"{label} {ask.get('title')}"]
        if ask.get("question"):
            out.append(str(ask.get("question")))
        out.append("")
        rec = ask.get("recommend")
        for o in ask.get("options") or []:
            if not isinstance(o, dict):
                continue
            line = f"  {o.get('key')}  {o.get('text')}"
            if o.get("effect"):
                line += f" — {o.get('effect')}"
            if o.get("key") == rec:
                line += "  ← 추천"
            out.append(line)
        out.append("")
        out.append(f"이유: {ask.get('reason') or '-'}")
        if label in self.questions["closed"]:
            out.append(f"닫힘: {self.questions['closed'][label].get('type')}")
        else:
            out.append(f"답: 지휘 채팅에 「{label} {rec}」")
        return out

    def _summary(self, path: str) -> Tuple[str, int]:
        """목록 한 줄 재료: (제목, 그림 수). 제목은 울타리 밖 첫 `# ` 줄, 없으면 설계서 폴더 이름. glow는 부르지 않는다."""
        folder = os.path.basename(os.path.dirname(path))
        raw = self.doc_lines(path)
        if raw is None:
            return folder, 0
        cached = self._summaries.get(path)
        if cached and cached[0] is raw:
            return cached[1]
        title, fence = "", None
        for line in raw:
            m = _FENCE_RE.match(line)
            if fence is None and m:
                fence = m.group(1)[0] * 3
            elif fence is not None:
                if m and m.group(1).startswith(fence):
                    fence = None
            elif line.startswith("# ") and line[2:].strip():
                title = line[2:].strip()
                break
        figs = sum(1 for kind, _ in split_doc("\n".join(raw)) if kind in ("image", "mermaid"))
        out = (title or folder, figs)
        self._summaries[path] = (raw, out)
        return out

    def _list_lines(self, width: int) -> List[str]:
        lines = [self._head(" Finn 차례  [설계서]", "↑↓ 고르기 · Enter 열기", width)]
        docs = self.track_docs()
        if not docs:
            lines.append("열린 트랙 설계서 없음")
            return lines
        self.doc_index = max(0, min(len(docs) - 1, self.doc_index))
        for i, (track, path) in enumerate(docs):
            title, figs = self._summary(path)
            mark = "●" if i == self.doc_index else " "
            lines.append(f"{mark} {track}  {title}" + (f"  그림 {figs}" if figs else ""))
        return lines

    def _doc_lines(self, width: int, rows: int) -> List[str]:
        cur = self.current_doc()
        left = " Finn 차례  [설계서]" + (f"  {cur[0]} {os.path.basename(cur[1])}" if cur else "")
        if cur is None:
            return [left, "열린 트랙 설계서 없음"]
        raw = self.doc_lines(cur[1])
        if raw is None:
            return [left, "근거 설계서 없음"]
        body = self.render_doc(raw, width)
        figs = f"그림 {len(self._image_rows)}개 · n/p로 이동" if self._image_rows else ""
        self.page = max(1, rows - 2)
        self.scroll = max(0, min(self.scroll, max(0, len(body) - (rows - 1))))
        return [self._head(left, figs, width)] + body[self.scroll:self.scroll + rows - 1]

    def frame(self, width: int, rows: int, now: float) -> List[str]:
        if self.tab == "finn":
            lines = self._finn_lines(width, now)
        elif self.doc_open:
            lines = self._doc_lines(width, rows)
        else:
            lines = self._list_lines(width)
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


def _cell_px(fd: int) -> Tuple[int, int]:
    """글자 칸 하나의 픽셀 (가로, 세로). 터미널이 0을 주면 1 : 2로 본다."""
    import fcntl
    import termios
    try:
        rows, cols, xpx, ypx = struct.unpack("HHHH", fcntl.ioctl(fd, termios.TIOCGWINSZ, b"\0" * 8))
    except OSError:
        return 10, 20
    if rows and cols and xpx and ypx:
        return max(1, xpx // cols), max(1, ypx // rows)
    return 10, 20


def _view_image(fd: int, viewer: "Viewer", width: int, rows: int, redraw: bool) -> None:
    """그림을 화면을 지우고 그린다. 크기가 바뀌어 다시 그리면 앞 그림을 먼저 지운다."""
    w, h = png_size(viewer.showing or b"") or (1, 1)
    cw, ch = _cell_px(fd)
    c, r = fit_cells(w, h, width, max(1, rows - 1), cw, ch)  # 맨 아래 한 줄은 남겨 화면이 밀리지 않게
    out = (KITTY_DELETE if redraw else b"") + b"\x1b[2J\x1b[H" + b"".join(kitty_chunks(viewer.showing or b"", c, r))
    _write_all(fd, out)
    viewer.drawn_at = (width, rows)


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
            was_resized = resized[0]
            if resized[0]:
                resized[0] = False
                last = None
                if viewer.showing is None:
                    _write_all(fout, b"\x1b[2J")
            if viewer.dismissed:
                viewer.dismissed = False
                last = None
                _write_all(fout, KITTY_DELETE + b"\x1b[2J")
            if viewer.showing is not None:
                if viewer.drawn_at != (width, rows) or was_resized:
                    _view_image(fout, viewer, width, rows, redraw=viewer.drawn_at is not None)
            else:
                frame = viewer.frame(width, rows, time.time())
                if changed or frame != last:
                    _view_draw(fout, frame)
                    last = frame
            if viewer.pending_mmd is not None:  # 안내 줄을 그린 뒤 변환(몇 초 걸릴 수 있다)
                viewer.run_pending()
                continue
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
            _write_all(fout, (KITTY_DELETE if viewer.showing is not None else b"") + b"\x1b[0m\x1b[?25h\x1b[?1049l")
        except OSError:
            pass
        if old is not None:
            termios.tcsetattr(fin, termios.TCSANOW, old)  # 출력이 막혀도 기다리지 않는다
        signal.signal(signal.SIGTERM, prev_term)
        signal.signal(signal.SIGWINCH, prev_winch)


LOCAL_CMDS = {"ask": cmd_ask, "answer": cmd_answer, "withdraw": cmd_withdraw, "label": cmd_label,
                 "bar": cmd_bar, "view": cmd_view}


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="seat.py", description="herdr 지휘 자리")
    sub = p.add_subparsers(dest="cmd", required=True)
    up = sub.add_parser("up", help="seat 워크스페이스와 지휘 · 상태판 칸을 만든다")
    tr = sub.add_parser("track", help="트랙 칸을 띄운다")
    bd = sub.add_parser("board", help="상태판")
    ask = sub.add_parser("ask", help="질문 파일에 질문을 쓰고 이름표를 낸다")
    for k in ("track", "repo", "title", "question", "recommend"):
        ask.add_argument(f"--{k}", required=True)
    ask.add_argument("--option", action="append", nargs="+", metavar="KEY TEXT [EFFECT]")
    ask.add_argument("--reason", default="")
    ask.add_argument("--doc")
    ask.add_argument("--blocks", action="store_true")
    ans = sub.add_parser("answer", help="질문에 답을 적는다")
    ans.add_argument("label")
    ans.add_argument("key")
    ans.add_argument("--reason", default="")
    ans.add_argument("--by", default="사용자", choices=("사용자", "AI 추천 수용"))
    wd = sub.add_parser("withdraw", help="질문을 물린다")
    wd.add_argument("label")
    wd.add_argument("--reason", default="")
    lb = sub.add_parser("label", help="이름표의 질문을 JSON으로 낸다")
    lb.add_argument("label")
    sub.add_parser("bar", help="탭 줄 오른쪽 한 줄(board.json만 읽는다)")
    sub.add_parser("view", help="보는 칸: Finn 차례 · 설계서(읽기 전용)")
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
        if not NAME_RE.fullmatch(f"{a.track}-{a.role}"):
            _warn(f"이름 {a.track}-{a.role}이 [a-z][a-z0-9_-]{{0,31}}에 맞지 않는다")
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
