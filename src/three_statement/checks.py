"""Statement reconciliation within one Australian cent."""

from .models import Balance, Year

TOLERANCE = 0.01


def balanced(balance: Balance) -> bool:
    return abs(balance.assets - balance.liabilities_and_equity) <= TOLERANCE


def checks(period: Year) -> dict[str, bool]:
    results = {"Balance sheet": balanced(period.balance)}
    if period.flow and period.opening:
        expected = (period.opening.retained_earnings + period.income.net_profit
                    - period.flow.dividends)
        results["Cash tie-out"] = abs(period.flow.ending_cash - period.balance.cash) <= TOLERANCE
        results["Retained earnings"] = abs(expected - period.balance.retained_earnings) <= TOLERANCE
    return results
