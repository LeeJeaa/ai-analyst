"""History service helpers."""

import json
from typing import Dict, Optional

from .infrastructure.db import get_db_session
from ..models.db.financial_models import QueryHistory


class QueryHistoryService:
    def save_query_history(
        self,
        query_type: str,
        query_params: Dict,
        result_summary: Optional[Dict] = None,
        result_count: Optional[int] = None,
        user_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        duration_ms: Optional[float] = None,
        company_code: Optional[str] = None,
    ) -> int:
        with get_db_session() as session:
            history = QueryHistory(
                query_type=query_type,
                query_params=json.dumps(query_params, ensure_ascii=False),
                result_summary=json.dumps(result_summary, ensure_ascii=False) if result_summary else None,
                result_count=result_count,
                user_id=user_id,
                company_code=company_code,
                ip_address=ip_address,
                duration_ms=duration_ms,
            )
            session.add(history)
            session.flush()
            return history.id

    def get_query_history(self, query_type: Optional[str] = None, user_id: Optional[str] = None, limit: int = 20, offset: int = 0):
        from ..models.api_models import QueryHistoryItem, QueryHistoryResponse

        with get_db_session() as session:
            query = session.query(QueryHistory)
            if query_type:
                query = query.filter(QueryHistory.query_type == query_type)
            if user_id:
                query = query.filter(QueryHistory.user_id == user_id)
            total = query.count()
            histories = query.order_by(QueryHistory.query_time.desc()).limit(limit).offset(offset).all()
            items = [
                QueryHistoryItem(
                    id=history.id,
                    query_type=history.query_type,
                    query_params=json.loads(history.query_params) if history.query_params else {},
                    result_summary=json.loads(history.result_summary) if history.result_summary else None,
                    result_count=history.result_count,
                    user_id=history.user_id,
                    query_time=str(history.query_time),
                    duration_ms=float(history.duration_ms) if history.duration_ms else None,
                    company_code=history.company_code,
                    is_favorite=bool(history.is_favorite),
                )
                for history in histories
            ]
            return QueryHistoryResponse(total=total, histories=items)

    def get_query_history_detail(self, history_id: int):
        from ..models.api_models import QueryHistoryItem

        with get_db_session() as session:
            history = session.query(QueryHistory).filter(QueryHistory.id == history_id).first()
            if not history:
                return None
            return QueryHistoryItem(
                id=history.id,
                query_type=history.query_type,
                query_params=json.loads(history.query_params) if history.query_params else {},
                result_summary=json.loads(history.result_summary) if history.result_summary else None,
                result_count=history.result_count,
                user_id=history.user_id,
                query_time=str(history.query_time),
                duration_ms=float(history.duration_ms) if history.duration_ms else None,
                company_code=history.company_code,
                is_favorite=bool(history.is_favorite),
            )

    def toggle_query_history_favorite(self, history_id: int) -> Optional[bool]:
        with get_db_session() as session:
            history = session.query(QueryHistory).filter(QueryHistory.id == history_id).first()
            if not history:
                return None
            history.is_favorite = not history.is_favorite
            session.commit()
            return history.is_favorite

    def delete_query_history(self, history_id: int) -> bool:
        with get_db_session() as session:
            history = session.query(QueryHistory).filter(QueryHistory.id == history_id).first()
            if not history:
                return False
            session.delete(history)
            session.commit()
            return True


query_history_service = QueryHistoryService()
