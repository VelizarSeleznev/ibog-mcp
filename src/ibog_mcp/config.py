from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    cache_db: Path
    session_file: Path | None
    pinchtab_url: str | None
    user_agent: str

    @classmethod
    def from_env(cls) -> "Settings":
        cache_db = Path(
            os.environ.get(
                "IBOG_CACHE_DB",
                str(Path.home() / ".cache" / "ibog-mcp" / "ibog-cache.sqlite3"),
            )
        ).expanduser()
        session_file_env = os.environ.get("IBOG_SESSION_FILE")
        session_file = Path(session_file_env).expanduser() if session_file_env else None
        pinchtab_url = os.environ.get("PINCHTAB_URL")
        user_agent = os.environ.get(
            "IBOG_USER_AGENT",
            "ibog-mcp/0.1 (+https://ibog.dk)",
        )
        return cls(
            cache_db=cache_db,
            session_file=session_file,
            pinchtab_url=pinchtab_url,
            user_agent=user_agent,
        )
