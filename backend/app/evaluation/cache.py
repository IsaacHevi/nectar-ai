"""SQLite cache of finished assessments (stdlib sqlite3)."""
import hashlib
import sqlite3
from pathlib import Path

from app.contracts import AiAssessment, AiState, utcnow


def open_db(db_path: str | Path) -> sqlite3.Connection:
    path = str(db_path)
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path, check_same_thread=False, timeout=30)


def make_key(content_hash: str, profile_version: int, prompt_version: str) -> str:
    """sha256(content_hash + profile.version + PROMPT_VERSION), '|'-separated."""
    raw = f"{content_hash}|{profile_version}|{prompt_version}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class EvalCache:
    def __init__(self, db_path: str | Path):
        self._conn = open_db(db_path)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS eval_cache ("
            "key TEXT PRIMARY KEY, assessment_json TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        self._conn.commit()

    def get(self, key: str) -> AiAssessment | None:
        row = self._conn.execute(
            "SELECT assessment_json FROM eval_cache WHERE key = ?", (key,)
        ).fetchone()
        if row is None:
            return None
        try:
            return AiAssessment.model_validate_json(row[0])
        except ValueError:
            return None  # corrupt row: treat as a miss

    def put(self, key: str, assessment: AiAssessment) -> None:
        """Only finished (DONE) assessments are stored."""
        if assessment.state != AiState.DONE:
            return
        self._conn.execute(
            "INSERT OR REPLACE INTO eval_cache (key, assessment_json, created_at) VALUES (?, ?, ?)",
            (key, assessment.model_dump_json(), utcnow().isoformat()),
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()
