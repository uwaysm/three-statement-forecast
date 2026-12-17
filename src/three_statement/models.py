"""Annual statements in AUD. Expenses and distributions are positive amounts."""

from dataclasses import asdict, dataclass
from math import isfinite

SCENARIOS = ("downside", "base", "upside")
RATES = {
    "revenue_growth", "gross_margin", "opex_ratio", "capex_ratio",
    "depreciation_rate", "interest_rate", "tax_rate", "dividend_payout",
}


@dataclass(frozen=True)
class Drivers:
    revenue_growth: float
    gross_margin: float
    opex_ratio: float
    dso: float
    dio: float
    dpo: float
    capex_ratio: float
    depreciation_rate: float
    interest_rate: float
    tax_rate: float
    dividend_payout: float
    minimum_cash: float
    annual_repayment: float

    def __post_init__(self) -> None:
        for name, value in asdict(self).items():
            if type(value) not in (int, float) or not isfinite(value):
                raise ValueError(f"{name} must be a finite number")
            if value < (-1 if name == "revenue_growth" else 0):
                raise ValueError(f"{name} is below its minimum")
            if name in {"gross_margin", "depreciation_rate", "tax_rate", "dividend_payout"} and value > 1:
                raise ValueError(f"{name} cannot exceed 100%")


@dataclass(frozen=True)
class Income:
    revenue: float
    cogs: float
    gross_profit: float
    operating_expenses: float
    ebitda: float
    depreciation: float
    ebit: float
    interest: float
    tax: float
    net_profit: float


@dataclass(frozen=True)
class Balance:
    cash: float
    receivables: float
    inventory: float
    other_current_assets: float
    ppe: float
    payables: float
    other_current_liabilities: float
    debt: float
    equity: float
    retained_earnings: float
    revolver: float = 0

    @property
    def working_capital(self) -> float:
        return (self.receivables + self.inventory + self.other_current_assets
                - self.payables - self.other_current_liabilities)

    @property
    def total_debt(self) -> float:
        return self.debt + self.revolver

    @property
    def assets(self) -> float:
        return self.cash + self.receivables + self.inventory + self.other_current_assets + self.ppe

    @property
    def liabilities_and_equity(self) -> float:
        return (self.payables + self.other_current_liabilities + self.total_debt
                + self.equity + self.retained_earnings)


@dataclass(frozen=True)
class CashFlow:
    opening_cash: float
    net_profit: float
    depreciation: float
    working_capital_change: float
    capex: float
    dividends: float
    debt_change: float
    revolver_change: float
    equity_change: float = 0

    @property
    def operating(self) -> float:
        return self.net_profit + self.depreciation - self.working_capital_change

    @property
    def investing(self) -> float:
        return -self.capex

    @property
    def financing(self) -> float:
        return self.debt_change + self.revolver_change + self.equity_change - self.dividends

    @property
    def ending_cash(self) -> float:
        return self.opening_cash + self.operating + self.investing + self.financing


@dataclass(frozen=True)
class Year:
    year: int
    income: Income
    balance: Balance
    opening: Balance | None
    flow: CashFlow | None


@dataclass(frozen=True)
class Case:
    company: str
    description: str
    history: list[Year]
    scenarios: dict[str, Drivers]
