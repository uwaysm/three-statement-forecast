"""Load annual accounts from a case or a table with one row per year."""

from dataclasses import fields
from math import isfinite
from pathlib import Path

import pandas as pd
import yaml

from .checks import TOLERANCE, balanced
from .models import SCENARIOS, Balance, Case, CashFlow, Drivers, Income, Year


def _number(row: dict, key: str) -> float:
    value = row.get(key)
    if type(value) not in (float, int) or not isfinite(value):
        raise ValueError(f"Missing or invalid number for {key}")
    return float(value)


def _balance(row: dict, label: str) -> Balance:
    if not isinstance(row, dict):
        raise ValueError(f"{label} must be a balance sheet mapping")
    amounts = {f.name: _number(row, f.name) for f in fields(Balance)
               if f.name != "revolver" or f.name in row}
    balance = Balance(**amounts)
    if min(balance.debt, balance.revolver, balance.ppe) < 0:
        raise ValueError(f"{label} has negative borrowing or PP&E")
    if not balanced(balance):
        raise ValueError(f"{label} balance sheet does not balance")
    return balance


def _income(row: dict, year: int) -> Income:
    inc = Income(**{f.name: _number(row, f.name) for f in fields(Income)})
    expected = {
        "gross_profit": inc.revenue - inc.cogs,
        "ebitda": inc.gross_profit - inc.operating_expenses,
        "ebit": inc.ebitda - inc.depreciation,
        "net_profit": inc.ebit - inc.interest - inc.tax,
    }
    for name, amount in expected.items():
        if abs(getattr(inc, name) - amount) > TOLERANCE:
            raise ValueError(f"FY{year} inconsistent {name}")
    return inc


def _historical_flow(opening: Balance, closing: Balance, income: Income) -> CashFlow:
    """Infer capex and distributions assuming no disposals or reserve transfers."""
    return CashFlow(
        opening.cash, income.net_profit, income.depreciation,
        closing.working_capital - opening.working_capital,
        closing.ppe - opening.ppe + income.depreciation,
        opening.retained_earnings + income.net_profit - closing.retained_earnings,
        closing.debt - opening.debt, closing.revolver - opening.revolver,
        closing.equity - opening.equity,
    )


def _parse(rows: list[dict], opening: Balance | None) -> list[Year]:
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected at least one year of history")
    periods: list[Year] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Expected one record per year")
        year = _number(row, "year")
        if not year.is_integer() or (periods and year != periods[-1].year + 1):
            raise ValueError("Years must be consecutive integers in ascending order")
        year = int(year)
        balance = _balance(row, f"FY{year}")
        income = _income(row, year)
        flow = _historical_flow(opening, balance, income) if opening else None
        periods.append(Year(year, income, balance, opening, flow))
        opening = balance
    return periods


def _yaml(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Expected a YAML case mapping")
    return data


def load_history(path: Path | str, opening: Balance | None = None) -> list[Year]:
    """Read a local file. CSV and Excel use the same columns as YAML history."""
    path = Path(path)
    match path.suffix.lower():
        case ".yaml" | ".yml":
            data = _yaml(path)
            return _case_history(data, path)
        case ".csv":
            table = pd.read_csv(path)
        case ".xlsx":
            table = pd.read_excel(path, engine="openpyxl")
        case _:
            raise ValueError("Expected YAML, CSV or XLSX history")
    return _parse(table.to_dict("records"), opening)


def _case_history(data: dict, path: Path) -> list[Year]:
    opening = _balance(data["opening"], "Opening") if "opening" in data else None
    source = data.get("history")
    if isinstance(source, str):
        if Path(source).suffix.lower() not in {".csv", ".xlsx"}:
            raise ValueError("External history must be CSV or XLSX")
        return load_history(path.parent / source, opening)
    return _parse(source, opening)


def load_case(path: Path | str) -> Case:
    """Merge scenario overrides with common drivers."""
    path = Path(path)
    data = _yaml(path)
    history = _case_history(data, path)
    try:
        scenarios = {name: Drivers(**{**data["drivers"], **data["scenarios"][name]})
                     for name in SCENARIOS}
        return Case(data["company"], data["description"], history, scenarios)
    except (KeyError, TypeError) as error:
        raise ValueError(f"Invalid case settings ({error})") from error
