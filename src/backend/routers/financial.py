"""Financial routes required by the comparison page."""
from typing import Dict, List

from fastapi import APIRouter

router = APIRouter(prefix="/financial", tags=["financial"])

FINANCIAL_HISTORY: Dict[str, List[Dict[str, object]]] = {
    "002594": [
        {"company_code": "002594", "report_year": 2025, "report_period": 4, "revenue": 128500000000, "net_profit": 9250000000, "roe": 0.136},
        {"company_code": "002594", "report_year": 2024, "report_period": 4, "revenue": 112300000000, "net_profit": 8210000000, "roe": 0.128},
    ],
    "300750": [
        {"company_code": "300750", "report_year": 2025, "report_period": 4, "revenue": 104200000000, "net_profit": 14600000000, "roe": 0.182},
        {"company_code": "300750", "report_year": 2024, "report_period": 4, "revenue": 98700000000, "net_profit": 13200000000, "roe": 0.171},
    ],
    "601633": [
        {"company_code": "601633", "report_year": 2025, "report_period": 4, "revenue": 172400000000, "net_profit": 9850000000, "roe": 0.118},
        {"company_code": "601633", "report_year": 2024, "report_period": 4, "revenue": 160800000000, "net_profit": 9020000000, "roe": 0.111},
    ],
    "000625": [
        {"company_code": "000625", "report_year": 2025, "report_period": 4, "revenue": 148000000000, "net_profit": 7260000000, "roe": 0.096},
        {"company_code": "000625", "report_year": 2024, "report_period": 4, "revenue": 139200000000, "net_profit": 6550000000, "roe": 0.091},
    ],
    "601127": [
        {"company_code": "601127", "report_year": 2025, "report_period": 4, "revenue": 136700000000, "net_profit": 5630000000, "roe": 0.102},
        {"company_code": "601127", "report_year": 2024, "report_period": 4, "revenue": 118600000000, "net_profit": 4210000000, "roe": 0.086},
    ],
    "TSLA": [
        {"company_code": "TSLA", "report_year": 2025, "report_period": 4, "revenue": 101300000000, "net_profit": 11400000000, "roe": 0.144},
        {"company_code": "TSLA", "report_year": 2024, "report_period": 4, "revenue": 96700000000, "net_profit": 10200000000, "roe": 0.133},
    ],
}

LATEST_FINANCIALS: Dict[str, Dict[str, object]] = {
    "002594": {
        "company_code": "002594",
        "company_name": "比亚迪",
        "report_year": 2025,
        "report_period": 4,
        "revenue": 128500000000,
        "net_profit": 9250000000,
        "gross_profit": 28013000000,
        "gross_margin": 0.218,
        "total_assets": 612000000000,
        "total_liabilities": 401000000000,
        "total_equity": 211000000000,
        "roe": 0.136,
        "debt_ratio": 0.655,
    },
    "300750": {
        "company_code": "300750",
        "company_name": "宁德时代",
        "report_year": 2025,
        "report_period": 4,
        "revenue": 104200000000,
        "net_profit": 14600000000,
        "gross_profit": 27926000000,
        "gross_margin": 0.268,
        "total_assets": 492000000000,
        "total_liabilities": 238000000000,
        "total_equity": 254000000000,
        "roe": 0.182,
        "debt_ratio": 0.484,
    },
    "601633": {
        "company_code": "601633",
        "company_name": "长城汽车",
        "report_year": 2025,
        "report_period": 4,
        "revenue": 172400000000,
        "net_profit": 9850000000,
        "gross_profit": 31497000000,
        "gross_margin": 0.183,
        "total_assets": 228000000000,
        "total_liabilities": 146000000000,
        "total_equity": 82000000000,
        "roe": 0.118,
        "debt_ratio": 0.640,
    },
    "000625": {
        "company_code": "000625",
        "company_name": "长安汽车",
        "report_year": 2025,
        "report_period": 4,
        "revenue": 148000000000,
        "net_profit": 7260000000,
        "gross_profit": 23680000000,
        "gross_margin": 0.160,
        "total_assets": 191000000000,
        "total_liabilities": 121000000000,
        "total_equity": 70000000000,
        "roe": 0.096,
        "debt_ratio": 0.633,
    },
    "601127": {
        "company_code": "601127",
        "company_name": "赛力斯",
        "report_year": 2025,
        "report_period": 4,
        "revenue": 136700000000,
        "net_profit": 5630000000,
        "gross_profit": 19138000000,
        "gross_margin": 0.140,
        "total_assets": 168000000000,
        "total_liabilities": 113000000000,
        "total_equity": 55000000000,
        "roe": 0.102,
        "debt_ratio": 0.673,
    },
    "TSLA": {
        "company_code": "TSLA",
        "company_name": "Tesla",
        "report_year": 2025,
        "report_period": 4,
        "revenue": 101300000000,
        "net_profit": 11400000000,
        "gross_profit": 17626000000,
        "gross_margin": 0.174,
        "total_assets": 129000000000,
        "total_liabilities": 68000000000,
        "total_equity": 61000000000,
        "roe": 0.144,
        "debt_ratio": 0.527,
    },
}


@router.get("/query/{company_code}")
async def get_financial_history(company_code: str):
    normalized = company_code.upper()
    data = FINANCIAL_HISTORY.get(normalized) or FINANCIAL_HISTORY.get(company_code) or []
    return {
        "company_code": company_code,
        "total": len(data),
        "data": data,
    }


@router.get("/latest/{company_code}")
async def get_latest_financial_metrics(company_code: str):
    normalized = company_code.upper()
    return LATEST_FINANCIALS.get(normalized) or LATEST_FINANCIALS.get(company_code) or {
        "company_code": company_code,
        "company_name": company_code,
        "report_year": 2025,
        "report_period": 4,
    }


@router.get("/compare/{company_code}")
async def compare_financial_metrics(company_code: str):
    normalized = company_code.upper()
    history = FINANCIAL_HISTORY.get(normalized) or FINANCIAL_HISTORY.get(company_code) or []

    if len(history) < 2:
        return {
            "company_code": company_code,
            "company_name": (LATEST_FINANCIALS.get(normalized) or {}).get("company_name", company_code),
            "base_period": None,
            "compare_period": None,
            "comparisons": [],
            "summary": {
                "metric_count": 0,
                "message": "insufficient mock financial history",
            },
        }

    latest, previous = history[0], history[1]
    metrics = ("revenue", "net_profit", "roe")
    comparisons = []

    for metric in metrics:
        base_value = previous.get(metric)
        compare_value = latest.get(metric)
        change_amount = None
        change_percent = None

        if isinstance(base_value, (int, float)) and isinstance(compare_value, (int, float)):
            change_amount = compare_value - base_value
            if base_value != 0:
                change_percent = change_amount / base_value

        comparisons.append(
            {
                "metric": metric,
                "base_value": base_value,
                "compare_value": compare_value,
                "change_amount": change_amount,
                "change_percent": change_percent,
            }
        )

    return {
        "company_code": company_code,
        "company_name": (LATEST_FINANCIALS.get(normalized) or {}).get("company_name", company_code),
        "base_period": str(previous.get("report_year")),
        "compare_period": str(latest.get("report_year")),
        "comparisons": comparisons,
        "summary": {
            "metric_count": len(comparisons),
            "base_report_period": previous.get("report_period"),
            "compare_report_period": latest.get("report_period"),
        },
    }
