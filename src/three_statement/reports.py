"""Shared presentation of actuals, projections and financing in AUD."""

from dataclasses import asdict

import pandas as pd

from .checks import checks
from .models import Case, Year

DRIVER_LABELS = {
    "revenue_growth": "Revenue growth",
    "gross_margin": "Gross margin",
    "opex_ratio": "Operating expenses / revenue",
    "dso": "Receivables days (DSO)",
    "dio": "Inventory days (DIO)",
    "dpo": "Payables days (DPO)",
    "capex_ratio": "Capex / revenue",
    "depreciation_rate": "Depreciation / opening PP&E",
    "interest_rate": "Interest rate",
    "tax_rate": "Tax rate",
    "dividend_payout": "Dividend payout",
    "minimum_cash": "Minimum cash",
    "annual_repayment": "Annual term repayment",
}

TOTALS = {"Gross profit", "EBITDA", "EBIT", "Net profit", "Total assets",
          "Total liabilities and equity", "Operating cash flow", "Investing cash flow",
          "Financing cash flow", "Closing cash", "Total debt"}


def assumptions(case: Case) -> pd.DataFrame:
    return pd.DataFrame({name.title(): asdict(d) for name, d in case.scenarios.items()})


def _statements(p: Year) -> dict[str, dict]:
    i, b, f, opening = p.income, p.balance, p.flow, p.opening
    return {
        "Income statement": {
            "Revenue": i.revenue, "Cost of goods sold": i.cogs,
            "Gross profit": i.gross_profit, "Operating expenses": i.operating_expenses,
            "EBITDA": i.ebitda, "D&A": i.depreciation, "EBIT": i.ebit,
            "Interest": i.interest, "Tax": i.tax, "Net profit": i.net_profit,
        },
        "Balance sheet": {
            "Cash": b.cash, "Receivables": b.receivables, "Inventory": b.inventory,
            "Other current assets": b.other_current_assets, "PP&E": b.ppe,
            "Total assets": b.assets, "Payables": b.payables,
            "Other current liabilities": b.other_current_liabilities,
            "Term debt": b.debt, "Revolver": b.revolver,
            "Contributed equity": b.equity, "Retained earnings": b.retained_earnings,
            "Total liabilities and equity": b.liabilities_and_equity,
        },
        "Cash flow": {
            "Opening cash": f.opening_cash, "Net profit": f.net_profit,
            "Add back D&A": f.depreciation, "Working capital impact": -f.working_capital_change,
            "Operating cash flow": f.operating, "Capex": -f.capex,
            "Investing cash flow": f.investing, "Term debt movement": f.debt_change,
            "Revolver movement": f.revolver_change, "Equity movement": f.equity_change,
            "Dividends paid": -f.dividends, "Financing cash flow": f.financing,
            "Closing cash": f.ending_cash,
        } if f else {},
        "Debt and revolver schedule": {
            "Opening term debt": opening.debt if opening else None,
            "Term debt movement": f.debt_change if f else None,
            "Closing term debt": b.debt,
            "Opening revolver": opening.revolver if opening else None,
            "Draws": max(0, f.revolver_change) if f else None,
            "Repayments": min(0, f.revolver_change) if f else None,
            "Closing revolver": b.revolver, "Total debt": b.total_debt,
            "Interest": i.interest,
        },
        "Checks": {name: "Pass" if passed else "Fail" for name, passed in checks(p).items()},
    }


def statements(history: list[Year], forecast: list[Year]) -> dict[str, pd.DataFrame]:
    """Keep chronological columns and line items in accounting order."""
    periods = {f"FY{p.year} Actual": _statements(p) for p in history}
    periods.update({f"FY{p.year} Forecast": _statements(p) for p in forecast})
    return {
        name: pd.DataFrame({label: data[name] for label, data in periods.items()},
                           index=list(items))
        for name, items in next(reversed(periods.values())).items()
    }


def aud(value: float) -> str:
    return f"{'-' if value < 0 else ''}A${abs(value):,.0f}"
