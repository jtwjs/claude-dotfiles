#!/usr/bin/env python3
"""herdr seat board — 지휘 자리 상태판.

이 파일의 코어(Board · wake_line)는 시계 · 파일 · 프로세스를 부르지 않는다.
시각과 herdr `agent list` 결과는 인자로만 받는다. 파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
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


if __name__ == "__main__":
    pass
