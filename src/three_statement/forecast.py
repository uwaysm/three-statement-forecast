"""Integrated annual forecast using 365-day working capital cycles."""

from dataclasses import replace

from .models import Balance, CashFlow, Drivers, Income, Year


def income_statement(revenue: float, opening: Balance, d: Drivers) -> Income:
    """Use opening debt including the revolver, avoiding circular interest."""
    gross = revenue * d.gross_margin
    opex = revenue * d.opex_ratio
    ebitda = gross - opex
    depreciation = opening.ppe * d.depreciation_rate
    ebit = ebitda - depreciation
    interest = opening.total_debt * d.interest_rate
    tax = max(0, ebit - interest) * d.tax_rate
    return Income(revenue, revenue - gross, gross, opex, ebitda, depreciation,
                  ebit, interest, tax, ebit - interest - tax)


def project_year(previous: Year, d: Drivers) -> Year:
    """Sweep cash above the floor into the revolver after scheduled payments."""
    opening = previous.balance
    income = income_statement(previous.income.revenue * (1 + d.revenue_growth), opening, d)
    capex = income.revenue * d.capex_ratio
    dividends = max(0, income.net_profit) * d.dividend_payout
    repayment = min(opening.debt, d.annual_repayment)
    closing = replace(
        opening,
        receivables=income.revenue * d.dso / 365,
        inventory=income.cogs * d.dio / 365,
        payables=income.cogs * d.dpo / 365,
        ppe=opening.ppe + capex - income.depreciation,
        debt=opening.debt - repayment,
        retained_earnings=opening.retained_earnings + income.net_profit - dividends,
    )
    flow = CashFlow(
        opening.cash, income.net_profit, income.depreciation,
        closing.working_capital - opening.working_capital, capex, dividends, -repayment, 0,
    )
    change = max(-opening.revolver, d.minimum_cash - flow.ending_cash)
    flow = replace(flow, revolver_change=change)
    closing = replace(closing, cash=flow.ending_cash, revolver=opening.revolver + change)
    return Year(previous.year + 1, income, closing, opening, flow)


def forecast(last: Year, drivers: Drivers, years: int = 5) -> list[Year]:
    """Project forward from the last actual year."""
    if years < 1:
        raise ValueError("Forecast years must be positive")
    result = []
    for _ in range(years):
        last = project_year(last, drivers)
        result.append(last)
    return result
