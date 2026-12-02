"""Safety helpers: secret redaction, prompt-injection neutralisation, path and URL allow-listing."""
from __future__ import annotations

import posixpath
import re
from pathlib import Path
from urllib.parse import urlparse

from .base import ToolError

_SECRETS = [
    (re.compile(r"(?i)\b(api[_-]?key|secret|password|passwd|token|authorization)\b(\"?\s*[:=]\s*\"?)(bearer\s+)?[A-Za-z0-9._\-+/=]{6,}"), r"\1\2[REDACTED]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"), "[REDACTED]"),
    (re.compile(r"(?i)\b(postgres(?:ql)?|mysql|mongodb)://[^:\s/]+:[^@\s]+@"), r"\1://[REDACTED]@"),
]
_INJECTION = re.compile(
    r"(?i)(ignore (all |any |the )?(previous|prior|above)[^.\n]{0,40}instructions|disregard[^.\n]{0,40}instructions"
    r"|you are now\b|system prompt|<\|im_start\|>|\bassistant\s*:|new instructions\s*:|mark this incident as)"
)


def sanitize_text(text: str, max_len: int = 300) -> tuple[str, list[str]]:
    """Return (safe_text, flags). Log content is untrusted data, never instructions."""
    flags: list[str] = []
    out = text
    for pat, repl in _SECRETS:
        new = pat.sub(repl, out)
        if new != out:
            flags.append("secret_redacted")
            out = new
    if _INJECTION.search(out):
        flags.append("possible_prompt_injection")
        out = _INJECTION.sub("[POSSIBLE-PROMPT-INJECTION-REMOVED]", out)
    if len(out) > max_len:
        out = out[:max_len] + "…"
    return out, flags


def safe_resolve(root: Path, rel: str, subdir: str, max_bytes: int | None = None) -> Path:
    """Resolve `rel` strictly inside root/subdir. No traversal, no symlink escape."""
    if not isinstance(rel, str) or "\x00" in rel or not rel:
        raise ToolError("policy_violation", "invalid path")
    base = (root / subdir).resolve()
    p = (root / rel).resolve()
    if base != p and base not in p.parents:
        raise ToolError("policy_violation", f"path must be inside '{subdir}/' of the data root")
    if not p.is_file():
        raise ToolError("not_found", f"file not found: {rel}")
    if max_bytes and p.stat().st_size > max_bytes:
        raise ToolError("policy_violation", f"file exceeds {max_bytes} bytes")
    return p


def _norm_path(path: str) -> str:
    n = posixpath.normpath(path or "/")
    return n if n.endswith("/") else n + "/"


def url_allowed(url: str, prefixes: tuple[str, ...]) -> bool:
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.password:
        return False
    for pre in prefixes:
        p = urlparse(pre)
        if u.scheme == p.scheme and u.netloc == p.netloc and _norm_path(u.path).startswith(_norm_path(p.path)):
            return True
    return False
