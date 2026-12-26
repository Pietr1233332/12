from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


class TokenUsageStore:
    """Persistent Ollama token counters: application-wide and per-project."""

    def __init__(self, app_db: str | Path) -> None:
        self.app_db = Path(app_db)
        self.app_db.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_db(self.app_db)

    @staticmethod
    def _ensure_db(path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(path, timeout=10)
        try:
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("""
                CREATE TABLE IF NOT EXISTS totals (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    requests INTEGER NOT NULL DEFAULT 0
                )
            """)
            con.execute("INSERT OR IGNORE INTO totals(id) VALUES (1)")
            con.execute("""
                CREATE TABLE IF NOT EXISTS models (
                    model TEXT PRIMARY KEY,
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
                    requests INTEGER NOT NULL DEFAULT 0
                )
            """)
            con.commit()
        finally:
            con.close()

    @staticmethod
    def _update(path: Path, model: str, prompt: int, completion: int) -> None:
        TokenUsageStore._ensure_db(path)
        con = sqlite3.connect(path, timeout=10)
        try:
            con.execute(
                "UPDATE totals SET prompt_tokens=prompt_tokens+?, completion_tokens=completion_tokens+?, requests=requests+1 WHERE id=1",
                (prompt, completion),
            )
            con.execute("""
                INSERT INTO models(model, prompt_tokens, completion_tokens, requests)
                VALUES (?, ?, ?, 1)
                ON CONFLICT(model) DO UPDATE SET
                    prompt_tokens=prompt_tokens+excluded.prompt_tokens,
                    completion_tokens=completion_tokens+excluded.completion_tokens,
                    requests=requests+1
            """, (model or "unknown", prompt, completion))
            con.commit()
        finally:
            con.close()

    def record(self, project_root: str | Path | None, model: str, prompt: int, completion: int) -> None:
        prompt = max(0, int(prompt))
        completion = max(0, int(completion))
        if prompt == 0 and completion == 0:
            return
        self._update(self.app_db, model, prompt, completion)
        if project_root is not None:
            project_db = Path(project_root) / ".agent" / "usage.sqlite"
            self._update(project_db, model, prompt, completion)

    @staticmethod
    def _read(path: Path) -> dict[str, Any]:
        if not path.exists():
            return {"prompt": 0, "completion": 0, "total": 0, "requests": 0, "models": []}
        TokenUsageStore._ensure_db(path)
        con = sqlite3.connect(path, timeout=10)
        try:
            row = con.execute(
                "SELECT prompt_tokens, completion_tokens, requests FROM totals WHERE id=1"
            ).fetchone() or (0, 0, 0)
            models = con.execute(
                "SELECT model, prompt_tokens, completion_tokens, requests FROM models ORDER BY prompt_tokens+completion_tokens DESC"
            ).fetchall()
        finally:
            con.close()
        prompt, completion, requests = (int(value or 0) for value in row)
        return {
            "prompt": prompt,
            "completion": completion,
            "total": prompt + completion,
            "requests": requests,
            "models": [
                {"model": item[0], "prompt": int(item[1]), "completion": int(item[2]), "requests": int(item[3])}
                for item in models
            ],
        }

    def global_totals(self) -> dict[str, Any]:
        return self._read(self.app_db)

    def project_totals(self, project_root: str | Path | None) -> dict[str, Any]:
        if project_root is None:
            return {"prompt": 0, "completion": 0, "total": 0, "requests": 0, "models": []}
        return self._read(Path(project_root) / ".agent" / "usage.sqlite")
