from __future__ import annotations

from collections import Counter, OrderedDict
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from ..schemas import StrictOut
from .base import Tool, ToolError
from .logparse import exception_type, in_range, iso, parse_log_text, signature
from .security import safe_resolve, sanitize_text
from .signals import classify

MAX_BYTES = 5_000_000


class LogAnalyzerInput(BaseModel):
    path: str = Field(description="Log file path relative to the data root, e.g. logs/app.log")
    parser: Literal["auto", "json", "text", "generic"] = Field("auto", description="'generic' is a tolerant fallback for unfamiliar formats")
    start: datetime | None = None
    end: datetime | None = None
    levels: list[str] = ["ERROR", "FATAL"]
    max_excerpts: int = Field(8, ge=1, le=25)


class ExceptionGroup(StrictOut):
    signature: str
    exception_type: str | None = None
    count: int
    first_seen: str | None = None
    last_seen: str | None = None
    first_line: int
    sample: str
    category: str


class Excerpt(StrictOut):
    line_no: int
    ts: str | None
    level: str
    message: str
    stack_head: list[str] = []


class LogAnalyzerOutput(StrictOut):
    path: str = ""
    parser_used: str = ""
    total_lines: int = 0
    parsed_lines: int = 0
    parse_success_ratio: float = 0.0
    first_timestamp: str | None = None
    last_timestamp: str | None = None
    level_counts: dict[str, int] = {}
    error_count: int = 0
    stack_trace_count: int = 0
    top_exceptions: list[ExceptionGroup] = []
    excerpts: list[Excerpt] = []
    first_error_ts: str | None = None
    last_error_ts: str | None = None
    security_flags: list[str] = []
    warnings: list[str] = []


class LogAnalyzer(Tool):
    name = "log_analyzer"
    description = ("Parse an application log file (JSON lines or text) deterministically; count ERROR/FATAL entries, "
                   "group repeated exceptions, detect stack traces and return sanitized evidence excerpts. "
                   "Use parser='generic' if the format is unfamiliar.")
    input_model, output_model = LogAnalyzerInput, LogAnalyzerOutput

    def run(self, a: LogAnalyzerInput, ctx):
        p = safe_resolve(ctx.settings.data_root, a.path, "logs", MAX_BYTES)
        pr = parse_log_text(p.read_text(errors="replace"), a.parser)
        if pr.total == 0:
            return LogAnalyzerOutput(path=a.path, warnings=["log file is empty"])
        if pr.ratio < 0.5:
            hint = "generic" if a.parser != "generic" else None
            raise ToolError("parse_error", f"parser '{pr.parser}' parsed only {pr.parsed}/{pr.total} lines", False, hint)
        entries = [e for e in pr.entries if in_range(e, a.start, a.end)]
        lv = Counter(e.level for e in entries)
        wanted = {x.upper() for x in a.levels}
        errs = [e for e in entries if e.level in wanted]
        groups: OrderedDict[str, list] = OrderedDict()
        for e in errs:
            groups.setdefault(signature(e.message), []).append(e)
        flags: set[str] = set()
        top = []
        for sig, es in sorted(groups.items(), key=lambda kv: -len(kv[1]))[:5]:
            sample, f = sanitize_text(es[0].message, 200)
            flags.update(f)
            top.append(ExceptionGroup(signature=sig, exception_type=exception_type(es[0]), count=len(es),
                                      first_seen=iso(es[0].ts), last_seen=iso(es[-1].ts), first_line=es[0].line_no,
                                      sample=sample, category=classify(es[0].message + " " + " ".join(es[0].stack[:3]))))
        excerpts = []
        for sig, es in list(groups.items())[:a.max_excerpts]:
            e = es[0]
            msg, f1 = sanitize_text(e.message)
            head, f2 = [], set()
            for s in e.stack[:2]:
                t, f = sanitize_text(s, 160)
                head.append(t)
                f2.update(f)
            flags.update(f1, f2)
            excerpts.append(Excerpt(line_no=e.line_no, ts=iso(e.ts), level=e.level, message=msg, stack_head=head))
        warns = []
        if pr.parser == "generic":
            warns.append("generic fallback parser used: levels/messages are heuristic")
        if pr.ratio < 0.9:
            warns.append(f"{pr.total - pr.parsed} lines could not be parsed")
        return LogAnalyzerOutput(
            path=a.path, parser_used=pr.parser, total_lines=pr.total, parsed_lines=pr.parsed,
            parse_success_ratio=round(pr.ratio, 3), first_timestamp=iso(entries[0].ts) if entries else None,
            last_timestamp=iso(entries[-1].ts) if entries else None, level_counts=dict(lv), error_count=len(errs),
            stack_trace_count=sum(1 for e in errs if e.stack), top_exceptions=top, excerpts=excerpts,
            first_error_ts=iso(errs[0].ts) if errs else None, last_error_ts=iso(errs[-1].ts) if errs else None,
            security_flags=sorted(flags), warnings=warns)
