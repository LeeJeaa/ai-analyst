"""
Mock 数据服务
提供模拟数据供 Agent A 测试使用
"""

from typing import List, Dict, Any
from datetime import date


class MockDataService:
    """Mock 数据服务 - 用于开发和测试"""
    
    @staticmethod
    def get_mock_companies() -> List[Dict[str, Any]]:
        """获取Mock公司列表"""
        return [
            {
                'stock_code': '002594',
                'stock_name': '比亚迪',
                'company_name': '比亚迪股份有限公司',
                'industry': '新能源汽车',
                'sub_industry': '整车制造',
                'listing_date': '2011-06-30',
                'headquarters': '深圳',
            },
            {
                'stock_code': '300750',
                'stock_name': '宁德时代',
                'company_name': '宁德时代新能源科技股份有限公司',
                'industry': '新能源汽车',
                'sub_industry': '动力电池',
                'listing_date': '2018-06-11',
                'headquarters': '宁德',
            },
            {
                'stock_code': '000625',
                'stock_name': '长安汽车',
                'company_name': '重庆长安汽车股份有限公司',
                'industry': '新能源汽车',
                'sub_industry': '整车制造',
                'listing_date': '1997-06-10',
                'headquarters': '重庆',
            },
        ]
    
    @staticmethod
    def get_mock_financial_report(stock_code: str = '002594', year: int = 2023) -> Dict[str, Any]:
        """获取Mock财务报告"""
        mock_data = {
            '002594': {
                2023: {
                    'company_code': '002594',
                    'report_year': 2023,
                    'report_period': 4,
                    'report_type': 'annual',
                    'report_date': '2024-03-29',
                    
                    # 利润表
                    'revenue': 602315000000.0,
                    'operating_cost': 479500000000.0,
                    'gross_profit': 122815000000.0,
                    'operating_profit': 35800000000.0,
                    'net_profit': 30041000000.0,
                    
                    # 资产负债表
                    'total_assets': 4585000000000.0,
                    'current_assets': 2890000000000.0,
                    'total_liabilities': 3532000000000.0,
                    'current_liabilities': 2150000000000.0,
                    'total_equity': 1053000000000.0,
                    
                    # 现金流量表
                    'operating_cash_flow': 105800000000.0,
                    'investing_cash_flow': -45600000000.0,
                    'financing_cash_flow': -12300000000.0,
                    
                    # 计算指标
                    'gross_margin': 0.2039,
                    'net_margin': 0.0499,
                    'roe': 0.0285,
                    'roa': 0.0066,
                    'debt_ratio': 0.7704,
                    'current_ratio': 1.3442,
                    
                    'source_file': '年报/比亚迪-2023.md',
                    'parser_version': '1.0',
                }
            },
            '300750': {
                2023: {
                    'company_code': '300750',
                    'report_year': 2023,
                    'report_period': 4,
                    'report_type': 'annual',
                    'report_date': '2024-04-25',
                    
                    'revenue': 400917000000.0,
                    'operating_cost': 315200000000.0,
                    'net_profit': 44121000000.0,
                    'total_assets': 582000000000.0,
                    'total_liabilities': 328000000000.0,
                    'total_equity': 254000000000.0,
                    
                    'gross_margin': 0.2138,
                    'net_margin': 0.1100,
                    'roe': 0.1737,
                    'debt_ratio': 0.5636,
                    
                    'source_file': '年报/宁德时代-2023.md',
                    'parser_version': '1.0',
                }
            }
        }
        
        return mock_data.get(stock_code, {}).get(year, {})
    
    @staticmethod
    def get_mock_financial_history(stock_code: str = '002594', years: int = 3) -> List[Dict[str, Any]]:
        """获取Mock历史财务数据"""
        history = []
        for year in range(2023, 2023 - years, -1):
            report = MockDataService.get_mock_financial_report(stock_code, year)
            if report:
                history.append(report)
            else:
                # 生成模拟数据
                base_report = MockDataService.get_mock_financial_report(stock_code, 2023)
                if base_report:
                    mock_report = base_report.copy()
                    mock_report['report_year'] = year
                    mock_report['report_date'] = f'{year + 1}-03-29'
                    # 简单模拟逐年增长
                    growth_factor = 1 - (2023 - year) * 0.15
                    for key in ['revenue', 'net_profit', 'total_assets']:
                        if key in mock_report and mock_report[key]:
                            mock_report[key] = mock_report[key] * growth_factor
                    history.append(mock_report)
        
        return history
    
    @staticmethod
    def get_mock_research_reports(stock_code: str = '002594', limit: int = 5) -> List[Dict[str, Any]]:
        """获取Mock研报列表"""
        return [
            {
                'id': 1,
                'company_code': stock_code,
                'title': '比亚迪深度报告：新能源汽车龙头，技术领先优势明显',
                'author': '中信证券',
                'publish_date': '2024-03-15',
                'report_type': '深度报告',
                'summary': '比亚迪作为新能源汽车行业龙头，在电池技术、整车制造等领域具有显著优势...',
                'file_path': '/data/reports/byd_deep_20240315.pdf',
            },
            {
                'id': 2,
                'company_code': stock_code,
                'title': '比亚迪2023年财报点评：业绩超预期，盈利能力持续提升',
                'author': '华泰证券',
                'publish_date': '2024-03-30',
                'report_type': '点评',
                'summary': '比亚迪2023年实现营收6023亿元，同比增长42%，净利润300亿元...',
                'file_path': '/data/reports/byd_comment_20240330.pdf',
            },
            {
                'id': 3,
                'company_code': stock_code,
                'title': '新能源汽车行业策略报告：比亚迪引领行业发展',
                'author': '中金公司',
                'publish_date': '2024-02-20',
                'report_type': '策略报告',
                'summary': '2024年新能源汽车行业将继续保持高速增长，比亚迪作为龙头企业...',
                'file_path': '/data/reports/ev_strategy_20240220.pdf',
            },
        ][:limit]
    
    @staticmethod
    def get_mock_knowledge_graph(stock_code: str = '002594') -> Dict[str, Any]:
        """获取Mock知识图谱数据"""
        return {
            'nodes': [
                {'id': 'n1', 'name': '比亚迪', 'type': 'Company', 'stock_code': stock_code},
                {'id': 'n2', 'name': '宁德时代', 'type': 'Company', 'stock_code': '300750'},
                {'id': 'n3', 'name': '磷酸铁锂电池', 'type': 'Technology'},
                {'id': 'n4', 'name': '王传福', 'type': 'Person', 'role': '董事长'},
                {'id': 'n5', 'name': '新能源汽车', 'type': 'Industry'},
            ],
            'edges': [
                {'source': 'n1', 'target': 'n2', 'type': 'SUPPLIER', 'label': '供应商'},
                {'source': 'n1', 'target': 'n3', 'type': 'USES_TECHNOLOGY', 'label': '使用技术'},
                {'source': 'n4', 'target': 'n1', 'type': 'MANAGES', 'label': '管理'},
                {'source': 'n1', 'target': 'n5', 'type': 'BELONGS_TO', 'label': '所属行业'},
            ],
        }
    
    @staticmethod
    def get_mock_competitors(stock_code: str = '002594') -> List[Dict[str, Any]]:
        """获取Mock竞争对手列表"""
        return [
            {
                'stock_code': '300750',
                'company_name': '宁德时代',
                'relationship': 'COMPETITOR',
                'description': '动力电池领域主要竞争对手',
            },
            {
                'stock_code': '000625',
                'company_name': '长安汽车',
                'relationship': 'COMPETITOR',
                'description': '整车制造领域竞争对手',
            },
            {
                'stock_code': '600104',
                'company_name': '上汽集团',
                'relationship': 'COMPETITOR',
                'description': '传统车企转型新能源的竞争对手',
            },
        ]
    
    @staticmethod
    def get_mock_supply_chain(stock_code: str = '002594') -> Dict[str, Any]:
        """获取Mock供应链数据"""
        return {
            'suppliers': [
                {
                    'company_name': '宁德时代',
                    'stock_code': '300750',
                    'supply_product': '动力电池',
                    'relationship_strength': 'strong',
                },
                {
                    'company_name': '赣锋锂业',
                    'stock_code': '002460',
                    'supply_product': '锂原材料',
                    'relationship_strength': 'medium',
                },
            ],
            'customers': [
                {
                    'company_name': '滴滴出行',
                    'purchase_product': '新能源出租车',
                    'relationship_strength': 'strong',
                },
                {
                    'company_name': '各地公交公司',
                    'purchase_product': '电动公交车',
                    'relationship_strength': 'medium',
                },
            ],
        }
