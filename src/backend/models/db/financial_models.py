"""
财务数据 ORM 模型
对应 PostgreSQL 数据库表结构
"""

from sqlalchemy import Boolean, Column, Integer, String, Numeric, DateTime, Date, Text, UniqueConstraint, Index, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()


class Company(Base):
    """
    企业基本信息表
    """
    __tablename__ = 'companies'

    id = Column(Integer, primary_key=True, autoincrement=True)
    stock_code = Column(String(20), unique=True, nullable=False, index=True, comment="股票代码，如 002594")
    stock_name = Column(String(100), nullable=False, comment="股票简称，如 比亚迪")
    company_name = Column(String(200), comment="公司全称")
    industry = Column(String(100), default='新能源汽车', comment="所属行业")
    sub_industry = Column(String(100), comment="细分行业")
    listing_date = Column(Date, comment="上市日期")
    headquarters = Column(String(200), comment="总部所在地")
    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")
    
    # 关系
    financial_reports = relationship("FinancialReport", back_populates="company")
    
    __table_args__ = (
        Index('idx_company_code', 'stock_code'),
        Index('idx_company_name', 'company_name'),
    )

    def __repr__(self):
        return f"<Company(code={self.stock_code}, name={self.company_name})>"

class FinancialReport(Base):
    """
    财务报表数据表（核心表）
    存储所有解析后的标准化财务数据
    """
    __tablename__ = 'financial_reports'

    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # 关联公司信息
    company_code = Column(String(20), ForeignKey('companies.stock_code'), nullable=False, index=True, comment="股票代码")
    
    # 报告维度信息
    report_year = Column(Integer, nullable=False, comment="报告年份，如 2023")
    report_period = Column(Integer, comment="报告期：1=Q1, 2=H1, 3=Q3, 4=Annual")
    report_type = Column(String(20), nullable=False, comment="报告类型：annual/quarterly/half_year")
    report_date = Column(Date, nullable=False, comment="报告发布日期")
    
    # === 利润表 (Income Statement) ===
    revenue = Column(Numeric(60, 4), comment="营业收入（元）")
    operating_cost = Column(Numeric(60, 4), comment="营业成本（元）")
    gross_profit = Column(Numeric(60, 4), comment="毛利润（元）")
    operating_profit = Column(Numeric(60, 4), comment="营业利润（元）")
    net_profit = Column(Numeric(60, 4), comment="净利润（元）")
    
    # === 资产负债表 (Balance Sheet) ===
    total_assets = Column(Numeric(60, 4), comment="总资产（元）")
    current_assets = Column(Numeric(60, 4), comment="流动资产（元）")
    total_liabilities = Column(Numeric(60, 4), comment="总负债（元）")
    current_liabilities = Column(Numeric(60, 4), comment="流动负债（元）")
    total_equity = Column(Numeric(60, 4), comment="所有者权益（元）")
    
    # === 现金流量表 (Cash Flow) ===
    operating_cash_flow = Column(Numeric(60, 4), comment="经营活动现金流（元）")
    investing_cash_flow = Column(Numeric(60, 4), comment="投资活动现金流（元）")
    financing_cash_flow = Column(Numeric(60, 4), comment="筹资活动现金流（元）")
    
    # === 计算指标 (Calculated Metrics) ===
    gross_margin = Column(Numeric(5, 4), comment="毛利率（小数，如0.2196表示21.96%）")
    net_margin = Column(Numeric(5, 4), comment="净利率")
    roe = Column(Numeric(5, 4), comment="净资产收益率 ROE")
    roa = Column(Numeric(5, 4), comment="总资产收益率 ROA")
    debt_ratio = Column(Numeric(5, 4), comment="资产负债率")
    current_ratio = Column(Numeric(8, 4), comment="流动比率")
    
    # === 元数据 ===
    source_file = Column(String(500), comment="原始文件名")
    parser_version = Column(String(20), default='1.0', comment="解析器版本")
    created_at = Column(DateTime, default=datetime.utcnow, comment="入库时间")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="更新时间")
    
    # 关系
    company = relationship("Company", back_populates="financial_reports")
    
    # 表参数与约束
    __table_args__ = (
        UniqueConstraint('company_code', 'report_year', 'report_period', name='unique_company_report'),
        Index('idx_financial_company', 'company_code'),
        Index('idx_financial_year', 'report_year'),
        Index('idx_financial_date', 'report_date'),
        Index('idx_financial_company_year', 'company_code', 'report_year'),
    )

    def __repr__(self):
        return f"<FinancialReport(company={self.company_code}, year={self.report_year}, period={self.report_period})>"


class ResearchReport(Base):
    """
    研报向量检索表
    用于 ChromaDB 向量检索的元数据存储
    """
    __tablename__ = 'research_reports'

    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # 关联公司信息
    company_code = Column(String(20), ForeignKey('companies.stock_code'), index=True, comment="股票代码")
    
    # 研报基本信息
    title = Column(String(500), nullable=False, comment="研报标题")
    report_type = Column(String(50), comment="研报类型：深度报告/点评/策略等")
    author = Column(String(120), comment="分析师/作者")
    institution = Column(String(200), comment="研究机构")
    publish_date = Column(String(20), comment="发布日期，支持 YYYY-MM / YYYY-MM-DD")
    page_count = Column(Integer, comment="页数")
    source_file = Column(String(500), comment="原始 PDF 文件名")
    parser = Column(String(50), comment="解析器")
    
    # 向量检索相关
    chroma_id = Column(String(100), unique=True, comment="ChromaDB中的文档ID")
    embedding_model = Column(String(50), default='moka-ai/m3e-base', comment="嵌入模型")
    
    # 内容摘要
    summary = Column(Text, comment="研报摘要")
    file_path = Column(String(500), comment="原始文件路径")
    
    # 元数据
    created_at = Column(DateTime, default=datetime.utcnow, comment="入库时间")
    
    # 关系
    company = relationship("Company")
    
    __table_args__ = (
        Index('idx_research_company', 'company_code'),
        Index('idx_chroma_id', 'chroma_id'),
    )

    def __repr__(self):
        return f"<ResearchReport(title={self.title[:50]}...)>"


class KnowledgeGraphEntity(Base):
    """
    知识图谱实体表
    用于 Neo4j 图数据库的元数据存储
    """
    __tablename__ = 'knowledge_graph_entities'

    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # 实体信息
    entity_name = Column(String(200), nullable=False, comment="实体名称")
    entity_type = Column(String(50), nullable=False, comment="实体类型：Company/Product/Technology/Person等")
    
    # Neo4j 相关
    neo4j_node_id = Column(String(100), unique=True, comment="Neo4j节点ID")
    
    # 属性（JSON格式存储）
    properties = Column(Text, comment="实体属性（JSON格式）")
    
    # 元数据
    created_at = Column(DateTime, default=datetime.utcnow, comment="创建时间")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, comment="更新时间")
    
    __table_args__ = (
        Index('idx_entity_name', 'entity_name'),
        Index('idx_entity_type', 'entity_type'),
        Index('idx_neo4j_id', 'neo4j_node_id'),
    )

    def __repr__(self):
        return f"<KnowledgeGraphEntity(name={self.entity_name}, type={self.entity_type})>"


class QueryHistory(Base):
    """
    查询历史记录表
    用于记录用户的查询行为，支持历史记录查询和推荐
    """
    __tablename__ = 'query_history'

    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # 查询信息
    query_type = Column(String(50), nullable=False, comment="查询类型：financial/research/macro/price/news")
    query_params = Column(Text, nullable=False, comment="查询参数（JSON格式）")
    
    # 结果摘要
    result_summary = Column(Text, comment="结果摘要（JSON格式）")
    result_count = Column(Integer, comment="返回结果数量")
    
    # 用户信息（可选，支持多用户）
    user_id = Column(String(100), comment="用户ID")
    company_code = Column(
        String(20),
        ForeignKey('companies.stock_code', ondelete='SET NULL'),
        comment="关联公司代码（可选）"
    )
    
    # 元数据
    ip_address = Column(String(50), comment="IP地址")
    query_time = Column(DateTime, default=datetime.utcnow, comment="查询时间")
    duration_ms = Column(Numeric(10, 2), comment="查询耗时（毫秒）")
    is_favorite = Column(Boolean, default=False, nullable=False, comment="是否收藏")
    
    __table_args__ = (
        Index('idx_query_type', 'query_type'),
        Index('idx_query_time', 'query_time'),
        Index('idx_user_id', 'user_id'),
        Index('idx_query_company_code', 'company_code'),
        Index('idx_query_is_favorite', 'is_favorite'),
    )

    def __repr__(self):
        return f"<QueryHistory(type={self.query_type}, time={self.query_time})>"
