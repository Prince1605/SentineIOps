"""Central configuration. Every execution limit lives here, outside the LLM's reach."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent


def _load_dotenv() -> None:
    env = BACKEND_DIR / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes")


@dataclass
class Settings:
    llm_mode: str = "mock"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    data_root: Path = PROJECT_DIR / "sample_data"
    db_path: Path = BACKEND_DIR / "sentinelops.db"
    demo_base_url: str = "http://127.0.0.1:8000"
    allowed_api_prefixes: tuple[str, ...] = ()
    max_iterations: int = 12
    max_tool_calls: int = 24
    max_retries: int = 2
    max_tasks: int = 16
    max_duration_s: float = 120.0
    tool_timeout_s: float = 15.0
    backoff_base_s: float = 0.3
    allow_failure_injection: bool = True
    cors_origins: tuple[str, ...] = ("http://localhost:5173",)
    frontend_dist: Path = PROJECT_DIR / "frontend" / "dist"

    def api_prefixes(self) -> tuple[str, ...]:
        return self.allowed_api_prefixes or (self.demo_base_url.rstrip("/") + "/demo/",)

    @classmethod
    def from_env(cls) -> "Settings":
        _load_dotenv()
        g = os.getenv
        return cls(
            llm_mode=g("LLM_MODE", "mock").lower(),
            openai_api_key=g("OPENAI_API_KEY") or None,
            openai_model=g("OPENAI_MODEL", "gpt-4o-mini"),
            db_path=Path(g("DB_PATH", str(BACKEND_DIR / "sentinelops.db"))),
            demo_base_url=g("DEMO_BASE_URL", "http://127.0.0.1:8000"),
            max_iterations=int(g("MAX_ITERATIONS", 12)),
            max_tool_calls=int(g("MAX_TOOL_CALLS", 24)),
            max_retries=int(g("MAX_RETRIES", 2)),
            max_duration_s=float(g("MAX_DURATION_S", 120)),
            allow_failure_injection=_bool("ALLOW_FAILURE_INJECTION", True),
            cors_origins=tuple(x.strip() for x in g("CORS_ORIGINS", "http://localhost:5173").split(",") if x.strip()),
        )
