#!/usr/bin/env python3
"""herdr seat board — 지휘 자리 상태판.

이 파일의 코어(Board · wake_line)는 시계 · 파일 · 프로세스를 부르지 않는다.
시각과 herdr `agent list` 결과는 인자로만 받는다. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

STATES = ("idle", "working", "blocked", "done", "unknown")
TIMEOUT_STATES = ("idle", "done", "blocked", "unknown")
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

    def tick(self, agents: list, now: float) -> Tick:
        t = Tick()
        self._prompt_entries = []
        conductor_status = None
        seen = set()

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
                if status == "blocked":
                    t.notifications.append(("승인 대기", f"{key} 승인 창에서 기다림"))
            if not seg.timed_out and now - seg.start >= self.timeout_s:
                seg.timed_out = True
                if status in TIMEOUT_STATES:
                    minutes = int((now - seg.start) // 60)
                    t.notifications.append(("시간 초과", f"{key} {status} {minutes}분째"))
                    self._pending[key] = seg.start
                else:
                    t.records.append(_record(now, "logged", self._entries([key], now), "working"))
            t.rows.append({
                "name": agent.get("name"),
                "pane_id": agent.get("pane_id"),
                "status": status,
                "minutes": int((now - seg.start) // 60),
                "timed_out": seg.timed_out,
            })

        for key in list(self._segments):
            if key not in seen:
                del self._segments[key]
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
_BACKUP_RE = re.compile(r"^claude\.json\.(\d{8}-\d{6})$")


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


def output_tokens(lines, day_start=None) -> tuple:
    """대화 기록 줄에서 응답 출력 토큰 합계와 마지막 응답 시각(epoch 초)."""
    by_id: Dict[str, int] = {}
    total_no_id = 0
    last_ts: Optional[float] = None
    for line in lines:
        try:
            obj = json.loads(line)
        except (ValueError, TypeError):
            continue
        if not isinstance(obj, dict) or obj.get("type") != "assistant":
            continue
        msg = obj.get("message")
        if not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
            continue
        out = msg["usage"].get("output_tokens")
        if not isinstance(out, int) or isinstance(out, bool):
            continue
        ts = _utc_epoch(obj.get("timestamp"))
        if day_start is not None and (ts is None or ts < day_start):
            continue
        mid = msg.get("id")
        if mid is None:
            total_no_id += out
        else:
            by_id[mid] = max(by_id.get(mid, 0), out)
        if ts is not None and (last_ts is None or ts > last_ts):
            last_ts = ts
    return total_no_id + sum(by_id.values()), last_ts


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
    stamped = sorted((m.group(1), n) for n in names for m in [_BACKUP_RE.match(n)] if m)
    return [n for _, n in stamped[:max(len(stamped) - keep, 0)]]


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
_COLS = (4, 8, 9, 11, 6)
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


if __name__ == "__main__":
    pass
