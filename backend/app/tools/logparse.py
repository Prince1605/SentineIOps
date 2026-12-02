"""Shared deterministic log parsing: json / text / generic (fallback) parsers."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

TS = r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d{1,6})?(?:Z|[+-]\d{2}:?\d{2})?"
TS_RE = re.compile(TS)
TEXT_RE = re.compile(rf"^(?P<ts>{TS})\s+\[?(?P<lvl>[A-Za-z]+)\]?:?\s+(?P<msg>.*)$")
LEVEL_RE = re.compile(r"(?<![A-Za-z])(FATAL|CRITICAL|ERROR|ERR|WARNING|WARN|INFO|DEBUG)(?![A-Za-z])", re.I)
PIPE_LEVEL_RE = re.compile(r"\|\s*([EWIDF])\s*\|")
STACK_START = re.compile(r"^(\s+|at\s|Traceback|Caused by|\.\.\.\s|File\s)")
LEVEL_MAP = {"FATAL": "FATAL", "CRITICAL": "FATAL", "F": "FATAL", "ERROR": "ERROR", "ERR": "ERROR", "E": "ERROR",
             "WARN": "WARN", "WARNING": "WARN", "W": "WARN", "INFO": "INFO", "I": "INFO", "DEBUG": "DEBUG", "D": "DEBUG"}
NUM_LEVELS = {60: "FATAL", 50: "ERROR", 40: "WARN", 30: "INFO", 20: "DEBUG", 10: "DEBUG"}


@dataclass
class LogEntry:
    line_no: int
    ts: datetime | None
    level: str
    message: str
    stack: list[str] = field(default_factory=list)


@dataclass
class ParseResult:
    entries: list[LogEntry]
    parser: str
    total: int
    parsed: int

    @property
    def ratio(self) -> float:
        return self.parsed / self.total if self.total else 0.0


def parse_ts(v) -> datetime | None:
    if v is None:
        return None
    try:
        if isinstance(v, (int, float)):
            s = float(v)
            return datetime.fromtimestamp(s / 1000 if s > 1e11 else s, tz=timezone.utc)
        d = datetime.fromisoformat(str(v).strip().replace(",", "."))
        return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None


def iso(d: datetime | None) -> str | None:
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if d else None


def _level(v) -> str:
    if isinstance(v, (int, float)):
        return NUM_LEVELS.get(int(v), "INFO")
    s = str(v).strip().upper()
    return LEVEL_MAP.get(s, s or "UNKNOWN")


def parse_json_line(line: str, no: int) -> LogEntry | None:
    line = line.strip()
    if not line.startswith("{"):
        return None
    try:
        o = json.loads(line)
    except ValueError:
        return None
    if not isinstance(o, dict):
        return None
    ts = next((parse_ts(o[k]) for k in ("timestamp", "time", "ts", "@timestamp", "t") if k in o), None)
    if ts is None:
        return None
    lvl = next((o[k] for k in ("level", "severity", "lvl") if k in o), "INFO")
    msg = next((str(o[k]) for k in ("message", "msg", "error") if k in o), "")
    st = next((o[k] for k in ("stack", "stack_trace", "stacktrace") if k in o), None)
    stack = [s.strip() for s in str(st).splitlines() if s.strip()] if st else []
    return LogEntry(no, ts, _level(lvl), msg, stack)


def parse_text_line(line: str, no: int) -> LogEntry | None:
    m = TEXT_RE.match(line.strip())
    if not m or m["lvl"].upper() not in LEVEL_MAP:
        return None
    ts = parse_ts(m["ts"])
    return LogEntry(no, ts, _level(m["lvl"]), m["msg"]) if ts else None


def parse_generic_line(line: str, no: int) -> LogEntry | None:
    """Fallback: find any ISO timestamp and any level token anywhere in the line."""
    m = TS_RE.search(line)
    ts = parse_ts(m.group(0)) if m else None
    if not ts:
        return None
    lm = LEVEL_RE.search(line)
    pm = PIPE_LEVEL_RE.search(line)
    lvl = _level(lm.group(1)) if lm else (_level(pm.group(1)) if pm else "UNKNOWN")
    msg = line.split("|", 3)[3].strip() if line.count("|") >= 3 else re.sub(r"^[\s|\-:\[\]]+", "", line[m.end():])
    return LogEntry(no, ts, lvl, msg.strip())


_PARSERS = {"json": parse_json_line, "text": parse_text_line, "generic": parse_generic_line}


def _detect(sample: list[tuple[int, str]]) -> str:
    if not sample:
        return "text"
    j = sum(1 for n, l in sample if parse_json_line(l, n)) / len(sample)
    t = sum(1 for n, l in sample if parse_text_line(l, n)) / len(sample)
    return "json" if j >= t and j >= 0.5 else "text"


def parse_log_text(text: str, parser: str = "auto") -> ParseResult:
    nonempty = [(i + 1, l) for i, l in enumerate(text.splitlines()) if l.strip()]
    if parser == "auto":
        parser = _detect(nonempty[:30])
    fn = _PARSERS[parser]
    entries: list[LogEntry] = []
    parsed = 0
    for no, line in nonempty:
        e = fn(line, no)
        if e:
            entries.append(e)
            parsed += 1
        elif entries and STACK_START.match(line):
            entries[-1].stack.append(line.strip())
            parsed += 1
    return ParseResult(entries, parser, len(nonempty), parsed)


_EXC = re.compile(r"\b([A-Za-z_][\w.]*(?:Error|Exception))\b")
_NORMS = [(re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I), "<id>"),
          (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "<ip>"), (re.compile(r"0x[0-9a-f]+", re.I), "<hex>"),
          (re.compile(r"\d+"), "<n>")]


def exception_type(e: LogEntry) -> str | None:
    m = _EXC.search(e.message) or (_EXC.search(e.stack[0]) if e.stack else None)
    return m.group(1) if m else None


def signature(message: str) -> str:
    s = message
    for pat, repl in _NORMS:
        s = pat.sub(repl, s)
    return s.lower().strip()[:110]


def in_range(e: LogEntry, start: datetime | None, end: datetime | None) -> bool:
    if start is None and end is None:
        return True
    if e.ts is None:
        return False
    return (start is None or e.ts >= start) and (end is None or e.ts <= end)
