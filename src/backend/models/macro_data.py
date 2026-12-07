"""
宏观经济数据接口定义
用于与成员B（数据/后端）对接
"""
from typing import List, Optional, Dict, Any
from pydantic import BaseModel


# ==========================================
# 宏观指标数据结构定义
# ==========================================

class MacroIndicator(BaseModel):
    """
    宏观经济指标定义
    成员B需要提供的数据格式
    """
    indicator_code: str                     # 指标代码
    indicator_name: str                     # 指标名称
    indicator_name_en: Optional[str] = None # 英文名称
    unit: Optional[str] = None              # 单位
    frequency: str                          # 频率：monthly/quarterly/yearly
    category: Optional[str] = None          # 分类
    description: Optional[str] = None       # 描述
    source: Optional[str] = None            # 数据来源
    
    class Config:
        json_schema_extra = {
            "example": {
                "indicator_code": "CPI",
                "indicator_name": "居民消费价格指数",
                "indicator_name_en": "Consumer Price Index",
                "unit": "%",
                "frequency": "monthly",
                "category": "价格",
                "description": "反映居民家庭购买消费商品及服务的价格水平变动情况",
                "source": "国家统计局"
            }
        }


class MacroDataPoint(BaseModel):
    """
    宏观经济数据点
    """
    data_date: str                          # 数据日期 (YYYY-MM)
    value: float                            # 数据值
    yoy_growth: Optional[float] = None      # 同比增长率
    mom_growth: Optional[float] = None      # 环比增长率
    
    class Config:
        json_schema_extra = {
            "example": {
                "data_date": "2024-09",
                "value": 0.5,
                "yoy_growth": -0.2,
                "mom_growth": 0.1
            }
        }


class MacroDataSeries(BaseModel):
    """
    宏观经济数据序列
    """
    indicator: MacroIndicator               # 指标信息
    data_points: List[MacroDataPoint]       # 数据点列表
    start_date: str                         # 开始日期
    end_date: str                           # 结束日期
    
    class Config:
        json_schema_extra = {
            "example": {
                "indicator": {
                    "indicator_code": "CPI",
                    "indicator_name": "居民消费价格指数",
                    "frequency": "monthly"
                },
                "data_points": [
                    {"data_date": "2024-09", "value": 0.5, "yoy_growth": -0.2},
                    {"data_date": "2024-08", "value": 0.4, "yoy_growth": -0.3}
                ],
                "start_date": "2024-01",
                "end_date": "2024-09"
            }
        }


class MacroCorrelationRequest(BaseModel):
    """
    宏观相关性分析请求
    """
    company_code: str                       # 企业代码
    indicators: List[str]                   # 指标代码列表
    start_date: Optional[str] = None        # 开始日期
    end_date: Optional[str] = None          # 结束日期
    
    class Config:
        json_schema_extra = {
            "example": {
                "company_code": "002594",
                "indicators": ["CPI", "PPI", "M2"],
                "start_date": "2023-01",
                "end_date": "2024-09"
            }
        }


class MacroCorrelationResult(BaseModel):
    """
    宏观相关性分析结果
    """
    company_code: str                       # 企业代码
    correlations: List[Dict[str, Any]]      # 相关性结果列表
    analysis_period: str                    # 分析期间
    
    class Config:
        json_schema_extra = {
            "example": {
                "company_code": "002594",
                "correlations": [
                    {
                        "indicator": "CPI",
                        "correlation": -0.35,
                        "interpretation": "弱负相关"
                    }
                ],
                "analysis_period": "2023-01 至 2024-09"
            }
        }


# ==========================================
# Mock实现（开发阶段使用）
# ==========================================

class MockMacroDataService:
    """
    Mock宏观经济数据服务
    """
    
    # 预定义的宏观指标
    MOCK_INDICATORS = [
        MacroIndicator(
            indicator_code="CPI",
            indicator_name="居民消费价格指数",
            indicator_name_en="Consumer Price Index",
            unit="%",
            frequency="monthly",
            category="价格",
            description="反映居民家庭购买消费商品及服务的价格水平变动情况",
            source="国家统计局"
        ),
        MacroIndicator(
            indicator_code="PPI",
            indicator_name="工业生产者出厂价格指数",
            indicator_name_en="Producer Price Index",
            unit="%",
            frequency="monthly",
            category="价格",
            description="反映工业企业产品第一次出售时的出厂价格变动趋势",
            source="国家统计局"
        ),
        MacroIndicator(
            indicator_code="PMI",
            indicator_name="制造业采购经理指数",
            indicator_name_en="Purchasing Managers Index",
            unit="指数",
            frequency="monthly",
            category="产业",
            description="反映制造业经济活动的综合指标",
            source="国家统计局"
        ),
        MacroIndicator(
            indicator_code="M2",
            indicator_name="广义货币供应量",
            indicator_name_en="Broad Money Supply",
            unit="万亿元",
            frequency="monthly",
            category="货币",
            description="流通中现金+活期存款+定期存款+储蓄存款",
            source="中国人民银行"
        ),
        MacroIndicator(
            indicator_code="NEV_SALES",
            indicator_name="新能源汽车销量",
            indicator_name_en="New Energy Vehicle Sales",
            unit="万辆",
            frequency="monthly",
            category="产业",
            description="新能源汽车月度销量",
            source="中国汽车工业协会"
        ),
        MacroIndicator(
            indicator_code="LITHIUM_PRICE",
            indicator_name="碳酸锂价格",
            indicator_name_en="Lithium Carbonate Price",
            unit="元/吨",
            frequency="daily",
            category="原材料",
            description="电池级碳酸锂市场价格",
            source="上海有色网"
        )
    ]
    
    # Mock数据点
    MOCK_DATA = {
        "CPI": [
            MacroDataPoint(data_date="2024-09", value=0.5, yoy_growth=-0.2, mom_growth=0.1),
            MacroDataPoint(data_date="2024-08", value=0.4, yoy_growth=-0.3, mom_growth=0.0),
            MacroDataPoint(data_date="2024-07", value=0.4, yoy_growth=-0.4, mom_growth=-0.1),
            MacroDataPoint(data_date="2024-06", value=0.5, yoy_growth=-0.3, mom_growth=0.1),
            MacroDataPoint(data_date="2024-05", value=0.4, yoy_growth=-0.5, mom_growth=-0.1),
        ],
        "PPI": [
            MacroDataPoint(data_date="2024-09", value=-2.5, yoy_growth=-1.0, mom_growth=-0.3),
            MacroDataPoint(data_date="2024-08", value=-2.2, yoy_growth=-0.8, mom_growth=-0.2),
            MacroDataPoint(data_date="2024-07", value=-2.0, yoy_growth=-0.5, mom_growth=0.0),
            MacroDataPoint(data_date="2024-06", value=-2.0, yoy_growth=-0.3, mom_growth=0.1),
            MacroDataPoint(data_date="2024-05", value=-2.1, yoy_growth=-0.2, mom_growth=0.0),
        ],
        "PMI": [
            MacroDataPoint(data_date="2024-09", value=49.8, yoy_growth=0.5, mom_growth=0.3),
            MacroDataPoint(data_date="2024-08", value=49.5, yoy_growth=0.3, mom_growth=-0.2),
            MacroDataPoint(data_date="2024-07", value=49.7, yoy_growth=0.8, mom_growth=0.1),
            MacroDataPoint(data_date="2024-06", value=49.6, yoy_growth=0.5, mom_growth=-0.1),
            MacroDataPoint(data_date="2024-05", value=49.7, yoy_growth=0.6, mom_growth=0.0),
        ],
        "M2": [
            MacroDataPoint(data_date="2024-09", value=309.5, yoy_growth=0.06, mom_growth=0.005),
            MacroDataPoint(data_date="2024-08", value=308.0, yoy_growth=0.063, mom_growth=0.004),
            MacroDataPoint(data_date="2024-07", value=306.8, yoy_growth=0.065, mom_growth=0.003),
            MacroDataPoint(data_date="2024-06", value=305.0, yoy_growth=0.068, mom_growth=0.005),
            MacroDataPoint(data_date="2024-05", value=303.5, yoy_growth=0.07, mom_growth=0.004),
        ],
        "NEV_SALES": [
            MacroDataPoint(data_date="2024-09", value=128.7, yoy_growth=0.42, mom_growth=0.17),
            MacroDataPoint(data_date="2024-08", value=110.0, yoy_growth=0.30, mom_growth=0.11),
            MacroDataPoint(data_date="2024-07", value=99.1, yoy_growth=0.27, mom_growth=-0.05),
            MacroDataPoint(data_date="2024-06", value=104.9, yoy_growth=0.30, mom_growth=0.10),
            MacroDataPoint(data_date="2024-05", value=95.5, yoy_growth=0.33, mom_growth=0.12),
        ],
        "LITHIUM_PRICE": [
            MacroDataPoint(data_date="2024-09", value=75000, yoy_growth=-0.70, mom_growth=-0.05),
            MacroDataPoint(data_date="2024-08", value=79000, yoy_growth=-0.68, mom_growth=-0.08),
            MacroDataPoint(data_date="2024-07", value=86000, yoy_growth=-0.65, mom_growth=-0.03),
            MacroDataPoint(data_date="2024-06", value=89000, yoy_growth=-0.62, mom_growth=0.02),
            MacroDataPoint(data_date="2024-05", value=87000, yoy_growth=-0.60, mom_growth=-0.01),
        ]
    }
    
    @classmethod
    async def get_indicator_list(cls) -> List[MacroIndicator]:
        """Mock获取指标列表"""
        return cls.MOCK_INDICATORS
    
    @classmethod
    async def get_macro_data(
        cls,
        indicator_code: str,
        start_date: str,
        end_date: str
    ) -> Optional[MacroDataSeries]:
        """Mock获取宏观数据"""
        # 查找指标
        indicator = next(
            (i for i in cls.MOCK_INDICATORS if i.indicator_code == indicator_code),
            None
        )
        
        if not indicator:
            return None
        
        # 获取数据点
        data_points = cls.MOCK_DATA.get(indicator_code, [])
        
        # 过滤日期范围
        filtered_points = [
            p for p in data_points
            if start_date[:7] <= p.data_date[:7] <= end_date[:7]
        ]
        
        if not filtered_points:
            filtered_points = data_points  # 如果没有匹配的，返回全部
        
        return MacroDataSeries(
            indicator=indicator,
            data_points=filtered_points,
            start_date=start_date,
            end_date=end_date
        )
    
    @classmethod
    async def get_multiple_indicators(
        cls,
        indicator_codes: List[str],
        start_date: str,
        end_date: str
    ) -> Dict[str, MacroDataSeries]:
        """Mock获取多个指标"""
        result = {}
        for code in indicator_codes:
            data = await cls.get_macro_data(code, start_date, end_date)
            if data:
                result[code] = data
        return result
    
    @classmethod
    async def calculate_correlation(
        cls,
        request: MacroCorrelationRequest
    ) -> Optional[MacroCorrelationResult]:
        """Mock计算相关性"""
        # 模拟相关性结果
        correlations = []
        for indicator in request.indicators:
            # 模拟不同的相关性
            correlation_values = {
                "CPI": -0.25,
                "PPI": -0.45,
                "PMI": 0.35,
                "M2": 0.15,
                "NEV_SALES": 0.65,
                "LITHIUM_PRICE": -0.55
            }
            
            corr = correlation_values.get(indicator, 0.0)
            
            if abs(corr) < 0.3:
                interpretation = "弱相关"
            elif abs(corr) < 0.7:
                interpretation = "中等相关"
            else:
                interpretation = "强相关"
            
            correlations.append({
                "indicator": indicator,
                "correlation": corr,
                "interpretation": interpretation,
                "impact": "正面" if corr > 0.3 else "负面" if corr < -0.3 else "中性"
            })
        
        return MacroCorrelationResult(
            company_code=request.company_code,
            correlations=correlations,
            analysis_period=f"{request.start_date} 至 {request.end_date}"
        )


# 导出
__all__ = [
    "MacroIndicator",
    "MacroDataPoint",
    "MacroDataSeries",
    "MacroCorrelationRequest",
    "MacroCorrelationResult",
    "MockMacroDataService"
]
