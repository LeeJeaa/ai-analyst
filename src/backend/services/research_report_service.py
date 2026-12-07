"""
研报检索服务
提供研报的向量检索和元数据查询接口
"""

from typing import List, Dict, Any, Optional
from datetime import date
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, desc

from ..models.db.financial_models import Company, ResearchReport


class ResearchReportService:
    """研报检索服务"""
    
    def __init__(self, db_session: Session, chroma_collection=None):
        self.db = db_session
        self.chroma_collection = chroma_collection
    
    def get_report_by_id(self, report_id: int) -> Optional[Dict[str, Any]]:
        """
        根据ID查询研报
        
        Args:
            report_id: 研报ID
            
        Returns:
            研报信息字典，或 None
        """
        report = self.db.query(ResearchReport).filter(ResearchReport.id == report_id).first()
        if not report:
            return None
        
        return self._report_to_dict(report)
    
    def search_reports_by_company(
        self, 
        stock_code: str,
        limit: int = 20,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        查询指定公司的研报列表
        
        Args:
            stock_code: 股票代码
            limit: 返回数量限制
            offset: 偏移量
            
        Returns:
            研报列表
        """
        reports = self.db.query(ResearchReport).filter(
            ResearchReport.company_code == stock_code
        ).order_by(desc(ResearchReport.created_at)).offset(offset).limit(limit).all()
        
        return [self._report_to_dict(r) for r in reports]
    
    def search_reports_by_keyword(
        self,
        keyword: str,
        stock_code: Optional[str] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        关键词搜索研报
        
        Args:
            keyword: 搜索关键词（标题或摘要）
            stock_code: 限定公司代码（可选）
            start_date: 起始日期（可选）
            end_date: 结束日期（可选）
            limit: 返回数量限制
            
        Returns:
            匹配的研报列表
        """
        query = self.db.query(ResearchReport).filter(
            or_(
                ResearchReport.title.ilike(f'%{keyword}%'),
                ResearchReport.summary.ilike(f'%{keyword}%'),
            )
        )
        
        if stock_code:
            query = query.filter(ResearchReport.company_code == stock_code)
        
        reports = query.order_by(desc(ResearchReport.created_at)).limit(limit).all()
        
        return [self._report_to_dict(r) for r in reports]
    
    def get_recent_reports(
        self,
        days: int = 30,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        获取最近发布的研报
        
        Args:
            days: 最近天数
            limit: 返回数量限制
            
        Returns:
            研报列表
        """
        from datetime import datetime, timedelta
        cutoff_date = datetime.now().date() - timedelta(days=days)
        
        reports = self.db.query(ResearchReport).filter(
            ResearchReport.created_at >= cutoff_date
        ).order_by(desc(ResearchReport.created_at)).limit(limit).all()
        
        return [self._report_to_dict(r) for r in reports]
    
    def vector_search(
        self,
        query_text: str,
        stock_code: Optional[str] = None,
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """
        向量相似度搜索研报
        
        Args:
            query_text: 查询文本
            stock_code: 限定公司代码（可选）
            top_k: 返回最相似的K个结果
            
        Returns:
            相似的研报列表（按相似度排序）
        """
        if not self.chroma_collection:
            print(f"⚠️  ChromaDB 未连接，无法执行向量检索: query='{query_text}'")
            return []
        
        try:
            # 构建 ChromaDB 查询参数
            where_filter = None
            if stock_code:
                where_filter = {"company_code": stock_code}
            
            results = self.chroma_collection.query(
                query_texts=[query_text],
                n_results=top_k,
                where=where_filter,
            )
            
            search_results = []
            if results and results['documents']:
                for i, doc in enumerate(results['documents'][0]):
                    metadata = results['metadatas'][0][i] if results['metadatas'] else {}
                    distance = results['distances'][0][i] if results['distances'] else None
                    chroma_id = results['ids'][0][i] if results['ids'] else None
                    
                    # 尝试从数据库获取完整元数据
                    db_report = None
                    if chroma_id:
                        db_report = self.db.query(ResearchReport).filter(
                            ResearchReport.chroma_id == chroma_id
                        ).first()
                    
                    result_item = {
                        'chroma_id': chroma_id,
                        'content_snippet': doc[:200] + '...' if len(doc) > 200 else doc,
                        'similarity_score': 1 - distance if distance else None,
                        'metadata': metadata,
                    }
                    
                    if db_report:
                        result_item.update(self._report_to_dict(db_report))
                    
                    search_results.append(result_item)
            
            return search_results
        except Exception as e:
            print(f"⚠️  ChromaDB 查询失败: {e}")
            return []
    
    def get_report_statistics(
        self,
        stock_code: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        获取研报统计信息
        
        Args:
            stock_code: 限定公司代码（可选），None表示全部
            
        Returns:
            统计信息字典
        """
        query = self.db.query(ResearchReport)
        if stock_code:
            query = query.filter(ResearchReport.company_code == stock_code)
        
        total_count = query.count()
        
        # 按类型统计
        type_stats = {}
        types = query.with_entities(ResearchReport.report_type).distinct().all()
        for (rtype,) in types:
            if rtype:
                count = query.filter(ResearchReport.report_type == rtype).count()
                type_stats[rtype] = count
        
        return {
            'total_count': total_count,
            'by_type': type_stats,
        }
    
    # ==================== 辅助方法 ====================
    
    def _report_to_dict(self, report: ResearchReport) -> Dict[str, Any]:
        """将 ORM 对象转换为字典"""
        return {
            'id': report.id,
            'company_code': report.company_code,
            'title': report.title,
            'report_type': report.report_type,
            'author': report.author,
            'institution': report.institution,
            'publish_date': report.publish_date,
            'page_count': report.page_count,
            'summary': report.summary,
            'file_path': report.file_path,
            'source_file': report.source_file,
            'parser': report.parser,
            'chroma_id': report.chroma_id,
            'embedding_model': report.embedding_model,
            'created_at': str(report.created_at) if report.created_at else None,
        }     
