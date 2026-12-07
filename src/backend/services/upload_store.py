"""SQLite-backed upload parsing state store."""
import json
import sqlite3
import threading
from contextlib import closing
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from src.backend.core.config import settings


class UploadStore:
    def __init__(self, storage_path: Optional[str] = None):
        base_path = storage_path or str(Path(settings.DATA_DIR) / "uploads")
        self.storage_path = Path(base_path)
        self.db_path = self.storage_path / "upload_tasks.sqlite3"
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        self.storage_path.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        return connection

    def _init_db(self) -> None:
        with self._lock, closing(self._connect()) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS upload_tasks (
                    file_id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL,
                    parsed_data_json TEXT,
                    error_message TEXT,
                    parsing_log_json TEXT NOT NULL,
                    uploaded_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_upload_tasks_owner ON upload_tasks(owner_id, uploaded_at DESC)"
            )
            connection.commit()

    def _row_to_task(self, row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "file_id": row["file_id"],
            "owner_id": row["owner_id"],
            "filename": row["filename"],
            "file_path": row["file_path"],
            "status": row["status"],
            "progress": int(row["progress"]),
            "parsed_data": json.loads(row["parsed_data_json"]) if row["parsed_data_json"] else None,
            "error_message": row["error_message"],
            "parsing_log": json.loads(row["parsing_log_json"] or "[]"),
            "uploaded_at": row["uploaded_at"],
            "updated_at": row["updated_at"],
        }

    def create_upload(
        self,
        file_id: str,
        owner_id: str,
        filename: str,
        file_path: str,
    ) -> Dict[str, Any]:
        now = datetime.now().isoformat()
        with self._lock, closing(self._connect()) as connection:
            connection.execute(
                """
                INSERT INTO upload_tasks (
                    file_id, owner_id, filename, file_path, status, progress,
                    parsed_data_json, error_message, parsing_log_json, uploaded_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (file_id, owner_id, filename, file_path, "uploaded", 10, None, None, "[]", now, now),
            )
            connection.commit()
        return self.get_upload(file_id, owner_id=owner_id) or {}

    def get_upload(self, file_id: str, owner_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with self._lock, closing(self._connect()) as connection:
            if owner_id is None:
                row = connection.execute("SELECT * FROM upload_tasks WHERE file_id = ?", (file_id,)).fetchone()
            else:
                row = connection.execute(
                    "SELECT * FROM upload_tasks WHERE file_id = ? AND owner_id = ?",
                    (file_id, owner_id),
                ).fetchone()
            return deepcopy(self._row_to_task(row)) if row else None

    def list_uploads_by_status(self, statuses: Iterable[str], limit: Optional[int] = None) -> List[Dict[str, Any]]:
        normalized_statuses = [str(status).strip() for status in statuses if str(status).strip()]
        if not normalized_statuses:
            return []

        placeholders = ", ".join("?" for _ in normalized_statuses)
        query = f"""
            SELECT *
            FROM upload_tasks
            WHERE status IN ({placeholders})
            ORDER BY uploaded_at ASC
        """
        values: List[Any] = list(normalized_statuses)
        if limit is not None:
            query += " LIMIT ?"
            values.append(max(1, int(limit)))

        with self._lock, closing(self._connect()) as connection:
            rows = connection.execute(query, tuple(values)).fetchall()
            return [deepcopy(self._row_to_task(row)) for row in rows]

    def update_upload(self, file_id: str, owner_id: Optional[str] = None, **fields: Any) -> Optional[Dict[str, Any]]:
        allowed = {"status", "progress", "parsed_data", "error_message", "parsing_log"}
        updates = {key: deepcopy(value) for key, value in fields.items() if key in allowed}
        if not updates:
            return self.get_upload(file_id, owner_id=owner_id)

        column_map = {
            "parsed_data": "parsed_data_json",
            "parsing_log": "parsing_log_json",
        }
        assignments = []
        values = []
        for key, value in updates.items():
            column = column_map.get(key, key)
            assignments.append(f"{column} = ?")
            values.append(json.dumps(value, ensure_ascii=False) if key in column_map else value)
        assignments.append("updated_at = ?")
        values.append(datetime.now().isoformat())
        values.append(file_id)
        if owner_id is not None:
            values.append(owner_id)

        where = "file_id = ?" if owner_id is None else "file_id = ? AND owner_id = ?"
        with self._lock, closing(self._connect()) as connection:
            connection.execute(f"UPDATE upload_tasks SET {', '.join(assignments)} WHERE {where}", tuple(values))
            connection.commit()
        return self.get_upload(file_id, owner_id=owner_id)

    def append_log(self, file_id: str, entry: str, owner_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        task = self.get_upload(file_id, owner_id=owner_id)
        if not task:
            return None
        log = task.get("parsing_log", [])
        log.append(entry)
        return self.update_upload(file_id, owner_id=owner_id, parsing_log=log)


_STORE_CACHE: Dict[str, UploadStore] = {}


def get_default_upload_storage_path() -> str:
    return str(Path(settings.DATA_DIR) / "uploads")


def get_shared_upload_store(storage_path: Optional[str] = None) -> UploadStore:
    resolved = storage_path or get_default_upload_storage_path()
    if resolved not in _STORE_CACHE:
        _STORE_CACHE[resolved] = UploadStore(storage_path=resolved)
    return _STORE_CACHE[resolved]
