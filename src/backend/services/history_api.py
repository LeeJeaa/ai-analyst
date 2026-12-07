"""History management service."""
import json
import sqlite3
import threading
import uuid
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.backend.core.config import settings


class UserType(Enum):
    INVESTOR = "investor"
    MANAGER = "manager"
    REGULATOR = "regulator"


class HistorySortField(Enum):
    CREATED_AT = "created_at"
    UPDATED_AT = "updated_at"
    CONFIDENCE_SCORE = "confidence_score"


class SortOrder(Enum):
    ASC = "asc"
    DESC = "desc"


@dataclass
class AnalysisResult:
    final_conclusion: str
    confidence_score: float
    key_factors: List[str] = field(default_factory=list)
    risk_level: Optional[str] = None
    recommendation: Optional[str] = None
    data_lineage: Dict[str, Any] = field(default_factory=dict)
    data_quality: Dict[str, Any] = field(default_factory=dict)
    financial_analysis: Optional[Dict[str, Any]] = None
    research_analysis: Optional[Dict[str, Any]] = None
    macro_analysis: Optional[Dict[str, Any]] = None
    judge_decision: Optional[Dict[str, Any]] = None
    simulation_results: Optional[Dict[str, Any]] = None
    simulation_summary: Optional[Dict[str, Any]] = None
    critique_report: Optional[Dict[str, Any]] = None
    quality_report: Optional[Dict[str, Any]] = None
    evidence_chain: List[Dict[str, Any]] = field(default_factory=list)
    execution_trace: List[Dict[str, Any]] = field(default_factory=list)
    agent_trace: List[Dict[str, Any]] = field(default_factory=list)
    answer: Optional[str] = None


@dataclass
class HistoryRecord:
    id: str
    query: str
    company_codes: List[str]
    user_type: str
    result: AnalysisResult
    created_at: str
    updated_at: str
    is_favorite: bool = False
    user_id: Optional[int] = None
    tags: List[str] = field(default_factory=list)
    notes: Optional[str] = None
    idempotency_key: Optional[str] = None


@dataclass
class HistoryFilter:
    user_id: Optional[int] = None
    company_code: Optional[str] = None
    user_type: Optional[str] = None
    is_favorite: Optional[bool] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    search_query: Optional[str] = None
    tags: Optional[List[str]] = None


@dataclass
class PaginationParams:
    page: int = 1
    size: int = 20
    sort_field: HistorySortField = HistorySortField.CREATED_AT
    sort_order: SortOrder = SortOrder.DESC


@dataclass
class PaginatedHistoryResult:
    total: int
    page: int
    size: int
    total_pages: int
    items: List[HistoryRecord]


class HistoryManager:
    def __init__(self, storage_path: Optional[str] = None):
        self.storage_path = storage_path
        self._lock = threading.RLock()
        self._records: Dict[str, HistoryRecord] = {}
        self._user_records: Dict[int, List[str]] = {}
        self._company_records: Dict[str, List[str]] = {}
        self._favorite_records: set = set()

        if storage_path:
            self._init_storage()
            self._load_from_storage()

    def _generate_id(self) -> str:
        return f"hist_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"

    def _refresh_from_storage(self) -> None:
        if self.storage_path:
            self._load_from_storage()

    def _storage_file(self) -> Optional[Path]:
        if not self.storage_path:
            return None
        return Path(self.storage_path) / "history.json"

    def _storage_db(self) -> Optional[Path]:
        if not self.storage_path:
            return None
        return Path(self.storage_path) / "history.sqlite3"

    def _connect(self) -> Optional[sqlite3.Connection]:
        db = self._storage_db()
        if not db:
            return None
        db.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(db)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        return connection

    def _init_storage(self):
        connection = self._connect()
        if not connection:
            return
        with closing(connection) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS history_records (
                    id TEXT PRIMARY KEY,
                    user_id TEXT,
                    query TEXT NOT NULL,
                    company_codes_json TEXT NOT NULL,
                    user_type TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    is_favorite INTEGER NOT NULL,
                    tags_json TEXT NOT NULL,
                    notes TEXT,
                    idempotency_key TEXT
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_history_user_created ON history_records(user_id, created_at DESC)"
            )
            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_history_user_idempotency ON history_records(user_id, idempotency_key) WHERE idempotency_key IS NOT NULL"
            )
            connection.commit()

    def _load_from_storage(self):
        self._records.clear()
        self._user_records.clear()
        self._company_records.clear()
        self._favorite_records.clear()

        db = self._storage_db()
        if db and db.exists():
            connection = self._connect()
            if not connection:
                return
            try:
                rows = connection.execute("SELECT * FROM history_records").fetchall()
                connection.close()
                for row in rows:
                    record = self._dict_to_record(
                        {
                            "id": row["id"],
                            "query": row["query"],
                            "company_codes": json.loads(row["company_codes_json"]),
                            "user_type": row["user_type"],
                            "result": json.loads(row["result_json"]),
                            "created_at": row["created_at"],
                            "updated_at": row["updated_at"],
                            "is_favorite": bool(row["is_favorite"]),
                            "user_id": json.loads(row["user_id"]) if row["user_id"] is not None else None,
                            "tags": json.loads(row["tags_json"] or "[]"),
                            "notes": row["notes"],
                            "idempotency_key": row["idempotency_key"],
                        }
                    )
                    self._records[record.id] = record
                    self._index_record(record)
                return
            except Exception as e:
                print(f"failed to load history sqlite: {e}")

        file = self._storage_file()
        if not file or not file.exists():
            return
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            for record_data in data.get("records", []):
                record = self._dict_to_record(record_data)
                self._records[record.id] = record
                self._index_record(record)
            self._save_to_storage()
        except Exception as e:
            print(f"failed to load history: {e}")

    def _save_to_storage(self):
        connection = self._connect()
        if not connection:
            return
        try:
            with closing(connection) as connection:
                connection.execute("BEGIN")
                connection.execute("DELETE FROM history_records")
                for record in self._records.values():
                    payload = self._record_to_dict(record)
                    connection.execute(
                        """
                        INSERT INTO history_records (
                            id, user_id, query, company_codes_json, user_type, result_json,
                            created_at, updated_at, is_favorite, tags_json, notes, idempotency_key
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            payload["id"],
                            json.dumps(payload["user_id"], ensure_ascii=False) if payload["user_id"] is not None else None,
                            payload["query"],
                            json.dumps(payload["company_codes"], ensure_ascii=False),
                            payload["user_type"],
                            json.dumps(payload["result"], ensure_ascii=False),
                            payload["created_at"],
                            payload["updated_at"],
                            1 if payload["is_favorite"] else 0,
                            json.dumps(payload["tags"], ensure_ascii=False),
                            payload["notes"],
                            payload["idempotency_key"],
                        ),
                    )
                connection.commit()
        except Exception as e:
            print(f"failed to save history: {e}")

    def _index_record(self, record: HistoryRecord):
        if record.user_id is not None:
            self._user_records.setdefault(record.user_id, [])
            if record.id not in self._user_records[record.user_id]:
                self._user_records[record.user_id].append(record.id)

        for code in record.company_codes:
            self._company_records.setdefault(code, [])
            if record.id not in self._company_records[code]:
                self._company_records[code].append(record.id)

        if record.is_favorite:
            self._favorite_records.add(record.id)

    def _remove_from_index(self, record: HistoryRecord):
        if record.user_id is not None and record.user_id in self._user_records:
            if record.id in self._user_records[record.user_id]:
                self._user_records[record.user_id].remove(record.id)

        for code in record.company_codes:
            if code in self._company_records and record.id in self._company_records[code]:
                self._company_records[code].remove(record.id)

        self._favorite_records.discard(record.id)

    def _record_to_dict(self, record: HistoryRecord) -> Dict[str, Any]:
        return {
            "id": record.id,
            "query": record.query,
            "company_codes": record.company_codes,
            "user_type": record.user_type,
            "result": {
                "final_conclusion": record.result.final_conclusion,
                "confidence_score": record.result.confidence_score,
                "key_factors": record.result.key_factors,
                "risk_level": record.result.risk_level,
                "recommendation": record.result.recommendation,
                "data_lineage": record.result.data_lineage,
                "data_quality": record.result.data_quality,
                "financial_analysis": record.result.financial_analysis,
                "research_analysis": record.result.research_analysis,
                "macro_analysis": record.result.macro_analysis,
                "judge_decision": record.result.judge_decision,
                "simulation_results": record.result.simulation_results,
                "simulation_summary": record.result.simulation_summary,
                "critique_report": record.result.critique_report,
                "quality_report": record.result.quality_report,
                "evidence_chain": record.result.evidence_chain,
                "execution_trace": record.result.execution_trace,
                "agent_trace": record.result.agent_trace,
                "answer": record.result.answer,
            },
            "created_at": record.created_at,
            "updated_at": record.updated_at,
            "is_favorite": record.is_favorite,
            "user_id": record.user_id,
            "tags": record.tags,
            "notes": record.notes,
            "idempotency_key": record.idempotency_key,
        }

    def _dict_to_record(self, data: Dict[str, Any]) -> HistoryRecord:
        result = data.get("result", {}) or {}
        return HistoryRecord(
            id=data.get("id", ""),
            query=data.get("query", ""),
            company_codes=data.get("company_codes", []) or [],
            user_type=data.get("user_type", ""),
            result=AnalysisResult(
                final_conclusion=result.get("final_conclusion", ""),
                confidence_score=float(result.get("confidence_score", 0.0) or 0.0),
                key_factors=result.get("key_factors", []) or [],
                risk_level=result.get("risk_level"),
                recommendation=result.get("recommendation"),
                data_lineage=result.get("data_lineage", {}) or {},
                data_quality=result.get("data_quality", {}) or {},
                financial_analysis=result.get("financial_analysis"),
                research_analysis=result.get("research_analysis"),
                macro_analysis=result.get("macro_analysis"),
                judge_decision=result.get("judge_decision"),
                simulation_results=result.get("simulation_results"),
                simulation_summary=result.get("simulation_summary"),
                critique_report=result.get("critique_report"),
                quality_report=result.get("quality_report"),
                evidence_chain=result.get("evidence_chain", []) or [],
                execution_trace=result.get("execution_trace", []) or [],
                agent_trace=result.get("agent_trace", []) or [],
                answer=result.get("answer"),
            ),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
            is_favorite=bool(data.get("is_favorite", False)),
            user_id=data.get("user_id"),
            tags=data.get("tags", []) or [],
            notes=data.get("notes"),
            idempotency_key=data.get("idempotency_key"),
        )

    def _find_duplicate_record(
        self,
        query: str,
        company_codes: List[str],
        user_type: str,
        result: Dict[str, Any],
        user_id: Optional[int],
        idempotency_key: Optional[str],
    ) -> Optional[HistoryRecord]:
        if not idempotency_key:
            return None

        for record in self._records.values():
            if record.idempotency_key == idempotency_key and str(record.user_id) == str(user_id):
                return record

        return None

    def save_history(
        self,
        query: str,
        company_codes: List[str],
        user_type: str,
        result: Dict[str, Any],
        user_id: Optional[int] = None,
        tags: Optional[List[str]] = None,
        idempotency_key: Optional[str] = None,
    ) -> HistoryRecord:
        with self._lock:
            return self._save_history_unlocked(
                query=query,
                company_codes=company_codes,
                user_type=user_type,
                result=result,
                user_id=user_id,
                tags=tags,
                idempotency_key=idempotency_key,
            )

    def _save_history_unlocked(
        self,
        query: str,
        company_codes: List[str],
        user_type: str,
        result: Dict[str, Any],
        user_id: Optional[int] = None,
        tags: Optional[List[str]] = None,
        idempotency_key: Optional[str] = None,
    ) -> HistoryRecord:
        existing = self._find_duplicate_record(
            query=query,
            company_codes=company_codes,
            user_type=user_type,
            result=result,
            user_id=user_id,
            idempotency_key=idempotency_key,
        )
        if existing:
            existing.updated_at = datetime.now().isoformat()
            if idempotency_key and not existing.idempotency_key:
                existing.idempotency_key = idempotency_key
            self._save_to_storage()
            return existing

        now = datetime.now().isoformat()
        record = HistoryRecord(
            id=self._generate_id(),
            query=query,
            company_codes=company_codes,
            user_type=user_type,
            result=AnalysisResult(
                final_conclusion=result.get("final_conclusion", ""),
                confidence_score=float(result.get("confidence_score", 0.0) or 0.0),
                key_factors=result.get("key_factors", []) or [],
                risk_level=result.get("risk_level"),
                recommendation=result.get("recommendation"),
                data_lineage=result.get("data_lineage", {}) or {},
                data_quality=result.get("data_quality", {}) or {},
                financial_analysis=result.get("financial_analysis"),
                research_analysis=result.get("research_analysis"),
                macro_analysis=result.get("macro_analysis"),
                judge_decision=result.get("judge_decision"),
                simulation_results=result.get("simulation_results"),
                simulation_summary=result.get("simulation_summary"),
                critique_report=result.get("critique_report"),
                quality_report=result.get("quality_report"),
                evidence_chain=result.get("evidence_chain", []) or [],
                execution_trace=result.get("execution_trace", []) or [],
                agent_trace=result.get("agent_trace", []) or [],
                answer=result.get("answer"),
            ),
            created_at=now,
            updated_at=now,
            user_id=user_id,
            tags=tags or [],
            idempotency_key=idempotency_key,
        )
        self._records[record.id] = record
        self._index_record(record)
        self._save_to_storage()
        return record

    def _apply_filter(self, filter_params: HistoryFilter) -> List[HistoryRecord]:
        records = list(self._records.values())

        if filter_params.user_id is not None:
            records = [r for r in records if str(r.user_id) == str(filter_params.user_id)]

        if filter_params.company_code:
            records = [r for r in records if filter_params.company_code in r.company_codes]

        if filter_params.user_type:
            records = [r for r in records if r.user_type == filter_params.user_type]

        if filter_params.is_favorite is not None:
            records = [r for r in records if r.is_favorite == filter_params.is_favorite]

        if filter_params.start_date:
            records = [r for r in records if r.created_at >= filter_params.start_date]

        if filter_params.end_date:
            records = [r for r in records if r.created_at <= filter_params.end_date]

        if filter_params.search_query:
            q = filter_params.search_query.lower()
            records = [
                r
                for r in records
                if q in r.query.lower()
                or any(q in c.lower() for c in r.company_codes)
                or any(q in f.lower() for f in r.result.key_factors)
            ]

        if filter_params.tags:
            records = [r for r in records if any(t in r.tags for t in filter_params.tags)]

        return records

    def _apply_sort(self, records: List[HistoryRecord], sort_field: HistorySortField, sort_order: SortOrder) -> List[HistoryRecord]:
        reverse = sort_order == SortOrder.DESC
        if sort_field == HistorySortField.CREATED_AT:
            return sorted(records, key=lambda r: r.created_at, reverse=reverse)
        if sort_field == HistorySortField.UPDATED_AT:
            return sorted(records, key=lambda r: r.updated_at, reverse=reverse)
        if sort_field == HistorySortField.CONFIDENCE_SCORE:
            return sorted(records, key=lambda r: r.result.confidence_score, reverse=reverse)
        return records

    def get_history_list(
        self,
        filter_params: Optional[HistoryFilter] = None,
        pagination: Optional[PaginationParams] = None,
    ) -> PaginatedHistoryResult:
        with self._lock:
            return self._get_history_list_unlocked(filter_params, pagination)

    def _get_history_list_unlocked(
        self,
        filter_params: Optional[HistoryFilter] = None,
        pagination: Optional[PaginationParams] = None,
    ) -> PaginatedHistoryResult:
        filter_params = filter_params or HistoryFilter()
        pagination = pagination or PaginationParams()

        records = self._apply_filter(filter_params)
        records = self._apply_sort(records, pagination.sort_field, pagination.sort_order)

        total = len(records)
        total_pages = (total + pagination.size - 1) // pagination.size if pagination.size > 0 else 1
        start_idx = (pagination.page - 1) * pagination.size
        end_idx = start_idx + pagination.size

        return PaginatedHistoryResult(
            total=total,
            page=pagination.page,
            size=pagination.size,
            total_pages=total_pages,
            items=records[start_idx:end_idx],
        )

    def get_history_detail(self, history_id: str, user_id: Optional[Any] = None) -> Optional[HistoryRecord]:
        with self._lock:
            self._refresh_from_storage()
            record = self._records.get(history_id)
            if record and user_id is not None and str(record.user_id) != str(user_id):
                return None
            return record

    def toggle_favorite(self, history_id: str, user_id: Optional[Any] = None) -> Tuple[bool, bool]:
        with self._lock:
            self._refresh_from_storage()
            return self._toggle_favorite_unlocked(history_id, user_id=user_id)

    def _toggle_favorite_unlocked(self, history_id: str, user_id: Optional[Any] = None) -> Tuple[bool, bool]:
        record = self._records.get(history_id)
        if record and user_id is not None and str(record.user_id) != str(user_id):
            return False, False
        if not record:
            return False, False
        record.is_favorite = not record.is_favorite
        record.updated_at = datetime.now().isoformat()
        if record.is_favorite:
            self._favorite_records.add(history_id)
        else:
            self._favorite_records.discard(history_id)
        self._save_to_storage()
        return True, record.is_favorite

    def update_history(
        self,
        history_id: str,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
        user_id: Optional[Any] = None,
    ) -> Tuple[bool, Optional[HistoryRecord]]:
        with self._lock:
            self._refresh_from_storage()
            return self._update_history_unlocked(history_id, notes=notes, tags=tags, user_id=user_id)

    def _update_history_unlocked(
        self,
        history_id: str,
        notes: Optional[str] = None,
        tags: Optional[List[str]] = None,
        user_id: Optional[Any] = None,
    ) -> Tuple[bool, Optional[HistoryRecord]]:
        record = self._records.get(history_id)
        if record and user_id is not None and str(record.user_id) != str(user_id):
            return False, None
        if not record:
            return False, None
        if notes is not None:
            record.notes = notes
        if tags is not None:
            record.tags = tags
        record.updated_at = datetime.now().isoformat()
        self._save_to_storage()
        return True, record

    def delete_history(self, history_id: str, user_id: Optional[Any] = None) -> bool:
        with self._lock:
            self._refresh_from_storage()
            return self._delete_history_unlocked(history_id, user_id=user_id)

    def _delete_history_unlocked(self, history_id: str, user_id: Optional[Any] = None) -> bool:
        record = self._records.get(history_id)
        if record and user_id is not None and str(record.user_id) != str(user_id):
            return False
        if not record:
            return False
        self._remove_from_index(record)
        del self._records[history_id]
        self._save_to_storage()
        return True

    def delete_histories(self, history_ids: List[str]) -> Tuple[int, int]:
        success = 0
        fail = 0
        for hid in history_ids:
            if self.delete_history(hid):
                success += 1
            else:
                fail += 1
        return success, fail

    def search_history(self, keyword: str, user_id: Optional[int] = None) -> List[HistoryRecord]:
        return self._apply_filter(HistoryFilter(user_id=user_id, search_query=keyword))

    def get_favorites(self, user_id: Optional[int] = None, pagination: Optional[PaginationParams] = None) -> PaginatedHistoryResult:
        return self.get_history_list(HistoryFilter(user_id=user_id, is_favorite=True), pagination)

    def get_recent_history(self, days: int = 7, user_id: Optional[int] = None, limit: int = 10) -> List[HistoryRecord]:
        end_date = datetime.now().isoformat()
        start_date = (datetime.now() - timedelta(days=days)).isoformat()
        result = self.get_history_list(
            HistoryFilter(user_id=user_id, start_date=start_date, end_date=end_date),
            PaginationParams(page=1, size=limit),
        )
        return result.items

    def get_statistics(self, user_id: Optional[int] = None) -> Dict[str, Any]:
        records = list(self._records.values())
        if user_id is not None:
            records = [r for r in records if str(r.user_id) == str(user_id)]

        total_count = len(records)
        favorite_count = sum(1 for r in records if r.is_favorite)

        user_type_stats: Dict[str, int] = {}
        for ut in UserType:
            count = sum(1 for r in records if r.user_type == ut.value)
            if count > 0:
                user_type_stats[ut.value] = count

        company_stats: Dict[str, int] = {}
        for record in records:
            for code in record.company_codes:
                company_stats[code] = company_stats.get(code, 0) + 1

        date_stats: Dict[str, int] = {}
        for i in range(30):
            d = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
            date_stats[d] = 0
        for record in records:
            d = record.created_at[:10] if record.created_at else None
            if d in date_stats:
                date_stats[d] += 1

        return {
            "total_count": total_count,
            "favorite_count": favorite_count,
            "user_type_distribution": user_type_stats,
            "company_distribution": company_stats,
            "daily_distribution": date_stats,
        }

    def clear_all_history(self, user_id: Optional[int] = None) -> int:
        if user_id is None:
            count = len(self._records)
            self._records.clear()
            self._user_records.clear()
            self._company_records.clear()
            self._favorite_records.clear()
            self._save_to_storage()
            return count

        user_ids = [
            record.id
            for record in self._records.values()
            if str(record.user_id) == str(user_id)
        ]
        count = 0
        for rid in user_ids:
            if rid in self._records:
                self._remove_from_index(self._records[rid])
                del self._records[rid]
                count += 1
        self._user_records[user_id] = []
        self._save_to_storage()
        return count

    def export_history(self, history_ids: Optional[List[str]] = None) -> Dict[str, Any]:
        if history_ids:
            records = [self._record_to_dict(self._records[rid]) for rid in history_ids if rid in self._records]
        else:
            records = [self._record_to_dict(r) for r in self._records.values()]

        return {
            "export_time": datetime.now().isoformat(),
            "record_count": len(records),
            "records": records,
        }

    def import_history(self, data: Dict[str, Any]) -> Tuple[int, int]:
        success = 0
        fail = 0
        for rd in data.get("records", []):
            try:
                record = self._dict_to_record(rd)
                record.id = self._generate_id()
                record.created_at = datetime.now().isoformat()
                record.updated_at = record.created_at
                self._records[record.id] = record
                self._index_record(record)
                success += 1
            except Exception as e:
                print(f"import failed: {e}")
                fail += 1
        self._save_to_storage()
        return success, fail

    def reanalyze_params(self, history_id: str) -> Optional[Dict[str, Any]]:
        record = self._records.get(history_id)
        if not record:
            return None
        return {
            "query": record.query,
            "company_codes": record.company_codes,
            "user_type": record.user_type,
        }


_MANAGER_CACHE: Dict[str, HistoryManager] = {}


def get_default_history_storage_path() -> str:
    return str(Path(settings.DATA_DIR) / "history")


def get_shared_history_manager(storage_path: Optional[str] = None) -> HistoryManager:
    resolved = storage_path or get_default_history_storage_path()
    if resolved not in _MANAGER_CACHE:
        _MANAGER_CACHE[resolved] = HistoryManager(storage_path=resolved)
    return _MANAGER_CACHE[resolved]


# convenience helpers
def create_history_manager(storage_path: Optional[str] = None) -> HistoryManager:
    if storage_path is None:
        return get_shared_history_manager()
    return HistoryManager(storage_path)


def save_analysis_history(
    query: str,
    company_codes: List[str],
    user_type: str,
    result: Dict[str, Any],
    user_id: Optional[int] = None,
) -> HistoryRecord:
    manager = get_shared_history_manager()
    return manager.save_history(query, company_codes, user_type, result, user_id)


def get_user_history(user_id: int, page: int = 1, size: int = 20) -> PaginatedHistoryResult:
    manager = get_shared_history_manager()
    return manager.get_history_list(
        HistoryFilter(user_id=user_id),
        PaginationParams(page=page, size=size),
    )


def toggle_history_favorite(history_id: str) -> Tuple[bool, bool]:
    manager = get_shared_history_manager()
    return manager.toggle_favorite(history_id)
