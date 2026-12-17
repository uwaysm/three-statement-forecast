# Three-Statement Forecast Model

Forecast a fictional SME’s income statement, balance sheet and cash flow in AUD, compare scenarios and export to Excel.

## Run with Python 3.11+

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest -q
three-statement forecast --case cases/sample_sme_history.yaml --scenario base --out exports/forecast.xlsx
three-statement compare --case cases/sample_sme_history.yaml --years 5 --out exports/scenarios.xlsx
streamlit run app/streamlit_app.py
```

To import a table, replace the case’s `history` list with a relative path such as `../data/sample/historical_financials.xlsx` or a CSV with the same headings. Keep the preceding year’s `opening` balances for first-year cash flow.

MIT licence.
