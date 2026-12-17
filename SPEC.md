# SPEC.md: Three-Statement Forecast Model

## Purpose
Builds an integrated three-statement forecast (income statement, balance sheet and cash flow statement) from historical SME accounts. Assumptions are driver-based, the model checks that the balance sheet balances and cash ties out, and scenarios (downside, base, upside) can be compared. It demonstrates three-statement modelling and model integrity.

Portfolio project by Uways Minty, aimed at search fund (ETA), private equity and boutique M&A analyst and intern roles.

## Stack
- Python 3.11+
- pandas
- PyYAML for case files; CSV/Excel import for historical statements
- openpyxl for formatted Excel export
- Streamlit with Plotly
- pytest

## Repository layout
```
Pyproject.toml
.gitignore
README.md
LICENSE
AGENTS.md
SPEC.md
.github/workflows/tests.yml
Cases/sample_sme_history.yaml
Data/sample/historical_financials.xlsx
Src/three_statement/
  __init__.py
  models.py
  history.py       # import and validate historical statements
  forecast.py      # integrated forecast engine
  scenarios.py
  checks.py        # balance sheet balance, cash tie-out
  excel.py
  cli.py
App/streamlit_app.py
Tests/
```

## Common engineering requirements
- `pyproject.toml`: package `three_statement`, Python >= 3.11, dependencies, `dev` extra with pytest, console script `three-statement`.
- `src/three_statement/`: package modules with type hints.
- `app/streamlit_app.py`: Streamlit UI.
- `.github/workflows/tests.yml`: on push and pull_request, Python 3.11 and 3.12 matrix, `pip install -e ".[dev]"`, `pytest`.
- `tests/`: pytest, fast, offline.
- `.gitignore` already ignores `.venv/`, caches, `exports/`.
- Minimal `README.md` already exists; keep it minimal.

## Sample data (fictional, AUD)
A fictional Perth commercial cleaning business, e.g. "Harbourline Commercial Cleaning Pty Ltd", with 3 years of historical financials: income statement (revenue, COGS, gross profit, operating expenses, EBITDA, D&A, EBIT, interest, tax, net profit) and balance sheet (cash, receivables, inventory, other current assets, PP&E, payables, other current liabilities, debt, equity, retained earnings). The historical balance sheet must balance. Driver assumptions: revenue growth, gross margin, opex growth or % of revenue, DSO, DIO, DPO, capex % of revenue, depreciation rate, interest rate, tax rate 30%, dividend payout, minimum cash, revolver for funding shortfalls. Three scenarios: downside, base, upside.

All sample data must be clearly fictional and labelled as sample data.

## Functional requirements
1. **Import.** Load historical statements from YAML/CSV/Excel and validate that historical balance sheets balance.
2. **Income statement forecast.** Revenue from growth, COGS from gross margin, opex from drivers, EBITDA, D&A, EBIT, interest on debt (and on revolver), tax, net profit.
3. **Balance sheet forecast.** Working capital from DSO/DIO/DPO, PP&E roll-forward (opening + capex − depreciation), debt schedule, retained earnings roll-forward, cash.
4. **Cash flow statement.** Operating, investing and financing cash flows; ending cash links to the balance sheet.
5. **Cash plug / revolver.** If cash would fall below minimum cash, draw a revolver; repay when surplus. Circularity from interest on the revolver should be handled (iterate to convergence or use beginning balances) and documented.
6. **Checks.** Balance sheet balances each year (assets = liabilities + equity) within a small tolerance; cash flow ending cash equals balance sheet cash; retained earnings roll-forward ties. Report checks clearly.
7. **Scenarios.** Downside, base, upside assumption sets; compare revenue, EBITDA, cash and debt across scenarios.
8. Forecast horizon configurable (default 5 years).

## Interfaces

### CLI (`three-statement`)
```bash
Three-statement forecast --case cases/sample_sme_history.yaml --scenario base --out exports/forecast.xlsx
Three-statement forecast --case cases/sample_sme_history.yaml --scenario downside --years 5
Three-statement compare --case cases/sample_sme_history.yaml --out exports/scenarios.xlsx
```
Print the forecast statements summary and the integrity checks (balanced / not balanced per year).

### Streamlit UI (`app/streamlit_app.py`)
- Sidebar: scenario selector and driver inputs (growth, margins, working capital days, capex, payout).
- Tabs for income statement, balance sheet and cash flow, historical plus forecast years.
- Integrity check indicators per year.
- Charts: revenue and EBITDA, cash and debt balances.
- Scenario comparison table and chart.
- Excel download.
- Works offline.

### Excel export
Sheets: Assumptions, Income statement, Balance sheet, Cash flow, Debt and revolver schedule, Checks, Scenario comparison. Historical and forecast columns clearly distinguished, formatted headers, AUD formats, percentages, checks highlighted.

## Tests (pytest)
- Historical import and balance validation.
- Forecast income statement lines.
- Working capital from days.
- PP&E roll-forward.
- Balance sheet balances every forecast year for each scenario.
- Cash tie-out between cash flow and balance sheet.
- Revolver draw and repayment logic, including circularity convergence.
- Retained earnings roll-forward.
- Scenario ordering (downside EBITDA < base < upside).
- Excel export sheets.
- CLI smoke test.

Tests must be fast and need no network.

## Acceptance criteria
- `pip install -e ".[dev]"` works and `pytest -q` passes.
- The CLI and Streamlit UI run offline on the sample data.
- - The balance sheet balances and cash ties out for every forecast year in all scenarios.
- Excel export contains the three statements, checks and scenario comparison.
- CI workflow passes on GitHub Actions.
- No secrets, emails, phone numbers or 0X Technologies figures anywhere.
