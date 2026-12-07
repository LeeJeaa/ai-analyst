"""SQLite-backed task status store for analysis workflows."""
import json
import sqlite3
import threading
from contextlib import closing
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from src.backend.core.config import settings


class TaskStore:
    def __init__(self, storage_path: Optional[str] = None):
        base_path = storage_path or str(Path(settings.DATA_DIR) / "tasks")
        self.storage_path = Path(base_path)
        self.db_path = self.storage_path / "analysis_tasks.sqlite3"
        self.legacy_file_path = self.storage_path / "analysis_tasks.json"
        self._lock = threading.RLock()
        self._init_db()
        self._migrate_legacy_json()

    def _connect(self) -> sqlite3.Connection:
        self.storage_path.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _init_db(self) -> None:
        with self._lock, closing(self._connect()) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS analysis_tasks (
                    task_id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    result_json TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS analysis_task_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    event TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(task_id) REFERENCES analysis_tasks(task_id) ON DELETE CASCADE
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_analysis_tasks_owner ON analysis_tasks(owner_id, created_at DESC)"
            )
            connection.commit()

    def _migrate_legacy_json(self) -> None:
        if not self.legacy_file_path.exists():
            return
        with self._lock, closing(self._connect()) as connection:
            existing_count = connection.execute("SELECT COUNT(*) FROM analysis_tasks").fetchone()[0]
            if existing_count:
                return
            try:
                legacy_tasks = json.loads(self.legacy_file_path.read_text(encoding="utf-8")).get("tasks", {})
            except Exception:
                return
            for task_id, task in legacy_tasks.items():
                connection.execute(
                    """
                    INSERT OR IGNORE INTO analysis_tasks (
                        task_id, owner_id, status, request_json, result_json, error, created_at, completed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        task_id,
                        str(task.get("owner_id") or "legacy"),
                        task.get("status", "pending"),
                        json.dumps(task.get("request", {}), ensure_ascii=False),
                        json.dumps(task.get("result"), ensure_ascii=False) if task.get("result") is not None else None,
                        task.get("error"),
                        task.get("created_at") or datetime.now().isoformat(),
                        task.get("completed_at"),
                    ),
                )
                for event_item in task.get("events", []) or []:
                    connection.execute(
                        """
                        INSERT INTO analysis_task_events (task_id, event, data_json, created_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            task_id,
                            event_item.get("event", "status"),
                            json.dumps(event_item.get("data", {}), ensure_ascii=False),
                            event_item.get("data", {}).get("timestamp", datetime.now().isoformat()),
                        ),
                    )
            connection.commit()

    def _row_to_task(self, connection: sqlite3.Connection, row: sqlite3.Row) -> Dict[str, Any]:
        events = [
            {
                "event": event_row["event"],
                "data": json.loads(event_row["data_json"]),
            }
            for event_row in connection.execute(
                """
                SELECT event, data_json
                FROM analysis_task_events
                WHERE task_id = ?
                ORDER BY id ASC
                """,
                (row["task_id"],),
            ).fetchall()
        ]
        return {
            "task_id": row["task_id"],
            "owner_id": row["owner_id"],
            "status": row["status"],
            "request": json.loads(row["request_json"]),
            "result": json.loads(row["result_json"]) if row["result_json"] else None,
            "error": row["error"],
            "created_at": row["created_at"],
            "completed_at": row["completed_at"],
            "events": events,
        }

    def create_task(self, task_id: str, request: Dict[str, Any], owner_id: str = "anonymous") -> Dict[str, Any]:
        now = datetime.now().isoformat()
        with self._lock, closing(self._connect()) as connection:
            connection.execute(
                """
                INSERT INTO analysis_tasks (
                    task_id, owner_id, status, request_json, result_json, error, created_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    owner_id,
                    "pending",
                    json.dumps(deepcopy(request), ensure_ascii=False),
                    None,
                    None,
                    now,
                    None,
                ),
            )
            connection.commit()
            return self.get_task(task_id, owner_id=owner_id) or {}

    def get_task(self, task_id: str, owner_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with self._lock, closing(self._connect()) as connection:
            if owner_id is None:
                row = connection.execute("SELECT * FROM analysis_tasks WHERE task_id = ?", (task_id,)).fetchone()
            else:
                row = connection.execute(
                    "SELECT * FROM analysis_tasks WHERE task_id = ? AND owner_id = ?",
                    (task_id, owner_id),
                ).fetchone()
            return deepcopy(self._row_to_task(connection, row)) if row else None

    def task_exists(self, task_id: str, owner_id: Optional[str] = None) -> bool:
        return self.get_task(task_id, owner_id=owner_id) is not None

    def list_tasks_by_status(self, statuses: Iterable[str], limit: Optional[int] = None) -> List[Dict[str, Any]]:
        normalized_statuses = [str(status).strip() for status in statuses if str(status).strip()]
        if not normalized_statuses:
            return []

        placeholders = ", ".join("?" for _ in normalized_statuses)
        query = f"""
            SELECT *
            FROM analysis_tasks
            WHERE status IN ({placeholders})
            ORDER BY created_at ASC
        """
        values: List[Any] = list(normalized_statuses)
        if limit is not None:
            query += " LIMIT ?"
            values.append(max(1, int(limit)))

        with self._lock, closing(self._connect()) as connection:
            rows = connection.execute(query, tuple(values)).fetchall()
            return [deepcopy(self._row_to_task(connection, row)) for row in rows]

    def update_task(self, task_id: str, owner_id: Optional[str] = None, **fields: Any) -> Optional[Dict[str, Any]]:
        allowed = {"status", "result", "error", "completed_at"}
        updates = {key: deepcopy(value) for key, value in fields.items() if key in allowed}
        if not updates:
            return self.get_task(task_id, owner_id=owner_id)

        column_map = {"result": "result_json"}
        assignments = []
        values = []
        for key, value in updates.items():
            column = column_map.get(key, key)
            assignments.append(f"{column} = ?")
            values.append(json.dumps(value, ensure_ascii=False) if key == "result" else value)
        values.append(task_id)
        if owner_id is not None:
            values.append(owner_id)

        where = "task_id = ?" if owner_id is None else "task_id = ? AND owner_id = ?"
        with self._lock, closing(self._connect()) as connection:
            connection.execute(
                f"UPDATE analysis_tasks SET {', '.join(assignments)} WHERE {where}",
                tuple(values),
            )
            connection.commit()
        return self.get_task(task_id, owner_id=owner_id)

    def append_event(
        self,
        task_id: str,
        event: str,
        data: Dict[str, Any],
        owner_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        event_data = {
            **deepcopy(data),
            "timestamp": data.get("timestamp", datetime.now().isoformat()),
        }
        with self._lock, closing(self._connect()) as connection:
            task = self.get_task(task_id, owner_id=owner_id)
            if not task:
                return None
            connection.execute(
                """
                INSERT INTO analysis_task_events (task_id, event, data_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    task_id,
                    event,
                    json.dumps(event_data, ensure_ascii=False),
                    event_data["timestamp"],
                ),
            )
            connection.commit()
        return self.get_task(task_id, owner_id=owner_id)


_STORE_CACHE: Dict[str, TaskStore] = {}


def get_default_task_storage_path() -> str:
    return str(Path(settings.DATA_DIR) / "tasks")


def get_shared_task_store(storage_path: Optional[str] = None) -> TaskStore:
    resolved = storage_path or get_default_task_storage_path()
    if resolved not in _STORE_CACHE:
        _STORE_CACHE[resolved] = TaskStore(storage_path=resolved)
    return _STORE_CACHE[resolved]
