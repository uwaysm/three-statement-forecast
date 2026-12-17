"""Scenario projections and annual comparison metrics."""

import pandas as pd

from .forecast import forecast
from .models import Case, Year

Projections = dict[str, list[Year]]


def compare(case: Case, years: int = 5) -> Projections:
    return {name: forecast(case.history[-1], drivers, years)
            for name, drivers in case.scenarios.items()}


def comparison_table(results: Projections) -> pd.DataFrame:
    return pd.DataFrame([
        {"Scenario": name.title(), "Year": period.year, "Revenue": period.income.revenue,
         "EBITDA": period.income.ebitda, "Cash": period.balance.cash,
         "Total debt": period.balance.total_debt}
        for name, periods in results.items() for period in periods
    ])
