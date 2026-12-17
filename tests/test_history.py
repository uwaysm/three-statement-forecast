from pathlib import Path

import pandas as pd
import pytest
import yaml

from three_statement.checks import checks
from three_statement.history import load_case, load_history
from three_statement.models import Case

SAMPLE = Path("cases/sample_sme_history.yaml")


def test_history(case: Case) -> None:
    assert load_history(SAMPLE) == case.history
    assert [p.year for p in case.history] == [2023, 2024, 2025]
    for period in case.history:
        assert all(checks(period).values())
    flow = case.history[0].flow
    assert flow.capex == 70000
    assert flow.dividends == 32400
    assert flow.working_capital_change == 7000
    assert flow.operating == 92400 + 50000 - 7000
    assert flow.financing == -62400
    assert flow.ending_cash == 103000
    assert case.scenarios["base"].tax_rate == case.scenarios["upside"].tax_rate == 0.3
    assert case.scenarios["downside"].dso == 65


@pytest.mark.parametrize("suffix", ["csv", "xlsx"])
def test_external_history(case: Case, tmp_path: Path, suffix: str) -> None:
    data = yaml.safe_load(SAMPLE.read_text())
    table = pd.DataFrame(data["history"])
    file = tmp_path / f"sample.{suffix}"
    if suffix == "csv":
        table.to_csv(file, index=False)
    else:
        file.write_bytes(Path("data/sample/historical_financials.xlsx").read_bytes())
    assert load_history(file)[0].flow is None
    data["history"] = file.name
    path = tmp_path / "case.yml"
    path.write_text(yaml.safe_dump(data))
    assert load_case(path) == case


@pytest.mark.parametrize(("field", "value", "message"), [
    ("cash", 0, "does not balance"), ("year", 2023, "consecutive"),
    ("year", 2024.5, "consecutive"), ("ppe", float("nan"), "invalid number"),
    ("debt", -1, "negative"), ("interest", None, "invalid number"),
    *[(line, 1, line) for line in ("gross_profit", "ebitda", "ebit", "net_profit")],
])
def test_bad_history(tmp_path: Path, field: str, value: float, message: str) -> None:
    data = yaml.safe_load(SAMPLE.read_text())
    data["history"][1][field] = value
    file = tmp_path / "case.yaml"
    file.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match=message):
        load_case(file)


@pytest.mark.parametrize("text", ["[]", "history: []", "history: [5]", "history: a.yaml"])
def test_bad_sources(tmp_path: Path, text: str) -> None:
    path = tmp_path / "sample.yaml"
    path.write_text(text)
    with pytest.raises(ValueError):
        load_history(path)
    with pytest.raises(ValueError):
        load_history("unsupported.pdf")


@pytest.mark.parametrize("key,value", [("opening", 1), ("scenarios", {}), ("drivers", None)])
def test_malformed_settings(tmp_path: Path, key: str, value: object) -> None:
    data = yaml.safe_load(SAMPLE.read_text())
    data[key] = value
    path = tmp_path / "case.yaml"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError):
        load_case(path)
