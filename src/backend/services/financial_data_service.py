"""
财务数据查询服务
提供标准化的财务数据检索接口，供 Agent A 调用
"""

from typing import List, Dict, Any, Optional
from datetime import date
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_, desc

from ..models.db.financial_models import Company, FinancialReport
from .financial_quality import sanitize_financial_record


class FinancialDataService:
    """财务数据查询服务"""
    
    def __init__(self, db_session: Session):
        self.db = db_session
    
    # ==================== 公司查询 ====================
    
    def get_company_by_code(self, stock_code: str) -> Optional[Dict[str, Any]]:
        """
        根据股票代码查询公司信息
        
        Args:
            stock_code: 股票代码，如 "002594"
            
        Returns:
            公司信息字典，或 None
        """
        company = self.db.query(Company).filter(Company.stock_code == stock_code).first()
        if not company:
            return None
        
        return {
            'stock_code': company.stock_code,
            'stock_name': company.stock_name,
            'company_name': company.company_name,
            'industry': company.industry,
            'sub_industry': company.sub_industry,
            'listing_date': str(company.listing_date) if company.listing_date else None,
            'headquarters': company.headquarters,
        }
    
    def search_companies(self, keyword: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        搜索公司（支持模糊匹配）
        
        Args:
            keyword: 搜索关键词（代码或名称）
            limit: 返回数量限制
            
        Returns:
            公司列表
        """
        companies = self.db.query(Company).filter(
            or_(
                Company.stock_code.ilike(f'%{keyword}%'),
                Company.stock_name.ilike(f'%{keyword}%'),
                Company.company_name.ilike(f'%{keyword}%'),
            )
        ).limit(limit).all()
        
        return [
            {
                'stock_code': c.stock_code,
                'stock_name': c.stock_name,
                'company_name': c.company_name,
                'industry': c.industry,
            }
            for c in companies
        ]
    
    # ==================== 财务报告查询 ====================
    
    def get_financial_report(
        self, 
        stock_code: str, 
        year: int, 
        period: Optional[int] = None
    ) -> Optional[Dict[str, Any]]:
        """
        查询指定公司的财务报告
        
        Args:
            stock_code: 股票代码
            year: 报告年份
            period: 报告期（1=Q1, 2=H1, 3=Q3, 4=Annual），None表示年度
            
        Returns:
            财务报告数据字典，或 None
        """
        query = self.db.query(FinancialReport).filter(
            and_(
                FinancialReport.company_code == stock_code,
                FinancialReport.report_year == year,
            )
        )
        
        if period is not None:
            query = query.filter(FinancialReport.report_period == period)
        else:
            query = query.filter(FinancialReport.report_period == 4)  # 默认年度
        
        report = query.first()
        if not report:
            return None
        
        return self._report_to_dict(report)
    
    def get_financial_history(
        self, 
        stock_code: str, 
        years: int = 5,
        report_type: str = 'annual'
    ) -> List[Dict[str, Any]]:
        """
        查询公司历史财务数据（用于趋势分析）
        
        Args:
            stock_code: 股票代码
            years: 查询年数
            report_type: 报告类型（annual/quarterly）
            
        Returns:
            财务报告列表（按年份降序）
        """
        from datetime import datetime
        current_year = datetime.now().year
        start_year = current_year - years + 1
        
        query = self.db.query(FinancialReport).filter(
            and_(
                FinancialReport.company_code == stock_code,
                FinancialReport.report_year >= start_year,
                FinancialReport.report_year <= current_year,
            )
        )
        
        if report_type == 'annual':
            query = query.filter(FinancialReport.report_period == 4)
        
        reports = query.order_by(desc(FinancialReport.report_year)).all()
        
        return [self._report_to_dict(r) for r in reports]
    
    def compare_companies(
        self, 
        stock_codes: List[str], 
        year: int,
        metrics: Optional[List[str]] = None
    ) -> Dict[str, Dict[str, Any]]:
        """
        多公司财务指标对比
        
        Args:
            stock_codes: 股票代码列表
            year: 对比年份
            metrics: 需要对比的指标列表，None表示全部
            
        Returns:
            {股票代码: {指标: 值}}
        """
        if not metrics:
            metrics = [
                'revenue', 'net_profit', 'gross_margin', 'roe', 
                'debt_ratio', 'total_assets', 'current_ratio'
            ]
        
        result = {}
        for code in stock_codes:
            report = self.get_financial_report(code, year, period=4)
            if report:
                result[code] = {
                    metric: report.get(metric) 
                    for metric in metrics 
                    if metric in report
                }
        
        return result
    
    def filter_by_metrics(
        self,
        min_revenue: Optional[float] = None,
        min_net_profit: Optional[float] = None,
        min_roe: Optional[float] = None,
        max_debt_ratio: Optional[float] = None,
        year: int = 2023,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        根据财务指标筛选公司
        
        Args:
            min_revenue: 最低营收（元）
            min_net_profit: 最低净利润（元）
            min_roe: 最低ROE
            max_debt_ratio: 最高资产负债率
            year: 筛选年份
            limit: 返回数量限制
            
        Returns:
            符合条件的公司财务报告列表
        """
        query = self.db.query(FinancialReport).filter(
            and_(
                FinancialReport.report_year == year,
                FinancialReport.report_period == 4,
            )
        )
        
        if min_revenue is not None:
            query = query.filter(FinancialReport.revenue >= min_revenue)
        if min_net_profit is not None:
            query = query.filter(FinancialReport.net_profit >= min_net_profit)
        if min_roe is not None:
            query = query.filter(FinancialReport.roe >= min_roe)
        if max_debt_ratio is not None:
            query = query.filter(FinancialReport.debt_ratio <= max_debt_ratio)
        
        reports = query.order_by(desc(FinancialReport.revenue)).limit(limit).all()
        
        return [self._report_to_dict(r) for r in reports]
    
    # ==================== 辅助方法 ====================
    
    def _report_to_dict(self, report: FinancialReport) -> Dict[str, Any]:
        """将 ORM 对象转换为字典"""
        return sanitize_financial_record({
            'company_code': report.company_code,
            'report_year': report.report_year,
            'report_period': report.report_period,
            'report_type': report.report_type,
            'report_date': str(report.report_date) if report.report_date else None,
            
            # 利润表
            'revenue': float(report.revenue) if report.revenue else None,
            'operating_cost': float(report.operating_cost) if report.operating_cost else None,
            'gross_profit': float(report.gross_profit) if report.gross_profit else None,
            'operating_profit': float(report.operating_profit) if report.operating_profit else None,
            'net_profit': float(report.net_profit) if report.net_profit else None,
            
            # 资产负债表
            'total_assets': float(report.total_assets) if report.total_assets else None,
            'current_assets': float(report.current_assets) if report.current_assets else None,
            'total_liabilities': float(report.total_liabilities) if report.total_liabilities else None,
            'current_liabilities': float(report.current_liabilities) if report.current_liabilities else None,
            'total_equity': float(report.total_equity) if report.total_equity else None,
            
            # 现金流量表
            'operating_cash_flow': float(report.operating_cash_flow) if report.operating_cash_flow else None,
            'investing_cash_flow': float(report.investing_cash_flow) if report.investing_cash_flow else None,
            'financing_cash_flow': float(report.financing_cash_flow) if report.financing_cash_flow else None,
            
            # 计算指标
            'gross_margin': float(report.gross_margin) if report.gross_margin else None,
            'net_margin': float(report.net_margin) if report.net_margin else None,
            'roe': float(report.roe) if report.roe else None,
            'roa': float(report.roa) if report.roa else None,
            'debt_ratio': float(report.debt_ratio) if report.debt_ratio else None,
            'current_ratio': float(report.current_ratio) if report.current_ratio else None,
            
            # 元数据
            'source_file': report.source_file,
            'parser_version': report.parser_version,
        })
