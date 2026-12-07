"""
研报数据接口定义
用于与成员B（数据/后端）对接
定义研报数据的输入格式和API接口
"""
from typing import List, Optional, Dict, Any
from pydantic import BaseModel


# ==========================================
# 研报数据结构定义（与B对接）
# ==========================================

class ResearchReportMetadata(BaseModel):
    """
    研报元数据
    这是成员B需要提供的数据格式
    """
    report_id: str                          # 研报唯一ID
    title: str                              # 研报标题
    author: Optional[str] = None            # 分析师
    institution: Optional[str] = None       # 研究机构
    publish_date: Optional[str] = None      # 发布日期 (YYYY-MM)
    report_type: Optional[str] = None       # 研报类型
    
    # 关联信息
    company_code: Optional[str] = None      # 关联企业代码
    company_name: Optional[str] = None      # 关联企业名称
    industry: Optional[str] = None          # 行业分类
    
    # 内容信息
    page_count: Optional[int] = None        # 页数
    summary: Optional[str] = None           # 摘要
    
    # 文件信息
    file_path: Optional[str] = None         # PDF文件路径
    file_size: Optional[int] = None         # 文件大小(字节)
    
    # 分析结果（由Agent生成后回填）
    sentiment: Optional[str] = None         # 情感倾向
    key_points: Optional[List[str]] = None  # 关键要点
    
    class Config:
        json_schema_extra = {
            "example": {
                "report_id": "RPT2024001",
                "title": "比亚迪深度报告：新能源龙头，未来可期",
                "author": "张三",
                "institution": "中信证券",
                "publish_date": "2024-03",
                "report_type": "公司研究",
                "company_code": "002594",
                "company_name": "比亚迪",
                "industry": "新能源汽车",
                "page_count": 45,
                "summary": "比亚迪作为新能源汽车龙头企业..."
            }
        }


class ResearchReportContent(BaseModel):
    """
    研报内容结构
    由PDF解析后的文本内容
    """
    report_id: str                          # 研报ID
    
    # 文本内容（分块存储）
    chunks: List[Dict[str, Any]]            # 文本分块列表
    
    # 结构化内容
    abstract: Optional[str] = None          # 摘要
    investment_highlights: Optional[List[str]] = None  # 投资要点
    risk_warnings: Optional[List[str]] = None          # 风险提示
    
    # 表格数据（提取的关键表格）
    tables: Optional[List[Dict]] = None     # 表格数据
    
    # 全文（可选，如果不大）
    full_text: Optional[str] = None         # 完整文本
    
    class Config:
        json_schema_extra = {
            "example": {
                "report_id": "RPT2024001",
                "chunks": [
                    {
                        "chunk_id": "RPT001_P1",
                        "page": 1,
                        "content": "投资要点：1. 新能源汽车销量持续增长...",
                        "type": "text"
                    }
                ],
                "abstract": "比亚迪2024年销量目标...",
                "investment_highlights": [
                    "销量增长强劲",
                    "成本控制能力提升"
                ]
            }
        }


class ResearchSearchQuery(BaseModel):
    """
    研报搜索查询
    成员A向成员B发起检索请求
    """
    query: str                              # 查询文本
    company_code: Optional[str] = None      # 限定企业
    top_k: int = 5                          # 返回数量
    
    # 过滤条件
    date_after: Optional[str] = None        # 日期之后 (YYYY-MM)
    date_before: Optional[str] = None       # 日期之前 (YYYY-MM)
    institutions: Optional[List[str]] = None  # 机构筛选
    report_types: Optional[List[str]] = None  # 类型筛选
    
    class Config:
        json_schema_extra = {
            "example": {
                "query": "比亚迪 竞争优势 刀片电池",
                "company_code": "002594",
                "top_k": 5,
                "date_after": "2024-01"
            }
        }


class ResearchSearchResult(BaseModel):
    """
    研报搜索结果
    成员B返回给成员A的结果
    """
    results: List[Dict[str, Any]]           # 搜索结果列表
    total_found: int                        # 总匹配数
    query_time_ms: int                      # 查询耗时
    
    class Config:
        json_schema_extra = {
            "example": {
                "results": [
                    {
                        "report_id": "RPT2024001",
                        "title": "比亚迪深度报告",
                        "content": "相关文本片段...",
                        "page": 12,
                        "score": 0.85
                    }
                ],
                "total_found": 15,
                "query_time_ms": 120
            }
        }


# ==========================================
# Mock实现（开发阶段使用）
# ==========================================

class MockResearchDataService:
    """
    Mock研报数据服务
    用于开发阶段测试，不依赖真实数据
    """
    
    MOCK_REPORTS = [
        {
            "report_id": "RPT2024001",
            "title": "比亚迪深度报告：新能源龙头，未来可期",
            "author": "张三",
            "institution": "中信证券",
            "publish_date": "2024-03",
            "report_type": "公司研究",
            "company_code": "002594",
            "company_name": "比亚迪",
            "industry": "新能源汽车",
            "page_count": 45,
            "summary": "比亚迪作为新能源汽车龙头企业，凭借垂直整合优势和强大产品力，持续领跑行业。预计2024年销量将达到350万辆，同比增长25%。"
        },
        {
            "report_id": "RPT2024002",
            "title": "新能源汽车行业2024年度策略",
            "author": "李四",
            "institution": "国泰君安",
            "publish_date": "2024-02",
            "report_type": "行业研究",
            "company_code": None,
            "company_name": None,
            "industry": "新能源汽车",
            "page_count": 60,
            "summary": "新能源汽车渗透率持续提升，预计2024年将达到40%。头部企业优势明显，建议关注比亚迪、宁德时代等龙头企业。"
        }
    ]
    
    MOCK_CONTENTS = {
        "RPT2024001": {
            "report_id": "RPT2024001",
            "chunks": [
                {
                    "chunk_id": "RPT001_P1",
                    "page": 1,
                    "content": "投资评级：买入。目标价：300元。比亚迪是全球领先的新能源汽车制造商，拥有完整的产业链布局。",
                    "type": "text"
                },
                {
                    "chunk_id": "RPT001_P5",
                    "page": 5,
                    "content": "核心竞争优势：1. 刀片电池技术领先，安全性高；2. 垂直整合降低成本；3. 品牌力持续提升。",
                    "type": "text"
                },
                {
                    "chunk_id": "RPT001_P10",
                    "page": 10,
                    "content": "风险提示：1. 行业竞争加剧；2. 原材料价格波动；3. 海外拓展不及预期。",
                    "type": "text"
                }
            ],
            "abstract": "比亚迪2024年销量目标350万辆，同比增长25%。刀片电池技术优势明显，海外市场加速拓展。",
            "investment_highlights": [
                "销量增长强劲，市场份额提升",
                "成本控制能力增强",
                "海外市场拓展顺利"
            ],
            "risk_warnings": [
                "行业竞争加剧",
                "原材料价格波动",
                "海外政策风险"
            ]
        }
    }
    
    @classmethod
    async def search_research_reports(cls, query: ResearchSearchQuery) -> ResearchSearchResult:
        """Mock搜索"""
        # 简单的关键词匹配
        results = []
        for report in cls.MOCK_REPORTS:
            score = 0.5  # 基础分
            
            # 企业代码匹配
            if query.company_code and report.get("company_code") == query.company_code:
                score += 0.3
            
            # 关键词匹配（简单实现）
            query_words = query.query.lower().split()
            content = f"{report.get('title', '')} {report.get('summary', '')}".lower()
            for word in query_words:
                if word in content:
                    score += 0.1
            
            if score > 0.5:
                results.append({
                    "report_id": report["report_id"],
                    "title": report["title"],
                    "content": report.get("summary", "")[:200],
                    "page": 1,
                    "score": min(score, 1.0)
                })
        
        # 按分数排序
        results.sort(key=lambda x: x["score"], reverse=True)
        
        return ResearchSearchResult(
            results=results[:query.top_k],
            total_found=len(results),
            query_time_ms=50
        )
    
    @classmethod
    async def get_report_metadata(cls, report_id: str) -> Optional[ResearchReportMetadata]:
        """Mock获取元数据"""
        for report in cls.MOCK_REPORTS:
            if report["report_id"] == report_id:
                return ResearchReportMetadata(**report)
        return None
    
    @classmethod
    async def get_report_content(cls, report_id: str) -> Optional[ResearchReportContent]:
        """Mock获取内容"""
        content = cls.MOCK_CONTENTS.get(report_id)
        if content:
            return ResearchReportContent(**content)
        return None
    
    @classmethod
    async def list_reports_by_company(cls, company_code: str, limit: int = 10) -> List[ResearchReportMetadata]:
        """Mock获取列表"""
        reports = [
            ResearchReportMetadata(**report)
            for report in cls.MOCK_REPORTS
            if report.get("company_code") == company_code
        ]
        return reports[:limit]


# 导出
__all__ = [
    "ResearchReportMetadata",
    "ResearchReportContent",
    "ResearchSearchQuery",
    "ResearchSearchResult",
    "MockResearchDataService"
]
