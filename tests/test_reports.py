from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pytest
from openpyxl import load_workbook

from three_statement.cli import main
from three_statement.excel import workbook
from three_statement.models import Case
from three_statement.reports import aud
from three_statement.scenarios import compare


def test_workbook(case: Case) -> None:
    results = compare(case)
    book = load_workbook(BytesIO(workbook(case, results, "downside")))
    assert book.sheetnames == [
        "Assumptions", "Income statement", "Balance sheet", "Cash flow",
        "Debt and revolver schedule", "Checks", "Scenario comparison",
    ]
    assumptions = book["Assumptions"]
    assert assumptions["B5"].value == -0.03
    assert "%" in assumptions["B5"].number_format
    income = book["Income statement"]
    assert income["D4"].value == "FY2025 Actual"
    assert income["E4"].value == "FY2026 Forecast"
    assert income["D4"].fill != income["E4"].fill
    assert income["E5"].value == 1940000
    assert "A$" in income["E5"].number_format
    assert book["Cash flow"]["E17"].value == book["Balance sheet"]["E5"].value == 100000
    assert book["Debt and revolver schedule"]["E9"].value == pytest.approx(130336.520548)
    assert book["Checks"]["E6"].value == "Pass"
    assert book["Checks"]["E6"].fill.patternType == "solid"
    table = book["Scenario comparison"]
    assert table.max_row == 19
    assert table["F5"].value == pytest.approx(results["downside"][0].balance.total_debt)
    assert table["A19"].value == "Upside"


def test_failed_checks_visible(case: Case) -> None:
    results = compare(case, 1)
    p = results["base"][0]
    results["base"][0] = replace(p, balance=replace(p.balance, cash=1))
    sheet = load_workbook(BytesIO(workbook(case, results)))["Checks"]
    assert sheet["E6"].value == "Fail"
    assert sheet["E6"].fill.fgColor != sheet["D6"].fill.fgColor
    assert aud(-1000) == "-A$1,000"


@pytest.mark.parametrize("command", ["forecast", "compare"])
def test_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
             capsys: pytest.CaptureFixture, command: str) -> None:
    target = tmp_path / "exports" / "model.xlsx"
    args = ["three-statement", command, "--case", "cases/sample_sme_history.yaml",
            "--years", "2", "--out", str(target)]
    if command == "forecast":
        args.extend(["--scenario", "downside"])
    monkeypatch.setattr("sys.argv", args)
    assert main() == 0
    output = capsys.readouterr().out
    assert "FY2027" in output and "FY2028" not in output
    assert "Revenue A$1,940,000" in output
    assert output.count("Balance sheet balanced") == (6 if command == "compare" else 2)
    assert "Cash tie-out pass" in output and "Retained earnings pass" in output
    assert load_workbook(target)["Scenario comparison"].max_row == 10


@pytest.mark.parametrize("args", [["--scenario", "unknown"], ["--years", "0"], ["--out", "case.yaml"]])
def test_cli_invalid(monkeypatch: pytest.MonkeyPatch, args: list[str]) -> None:
    monkeypatch.setattr("sys.argv", ["three-statement", "forecast",
                                    "--case", "cases/sample_sme_history.yaml", *args])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2


def test_company_is_literal_and_missing_opening_is_blank(case: Case) -> None:
    first = replace(case.history[0], opening=None, flow=None)
    case = replace(case, company="=1+1", history=[first, *case.history[1:]])
    book = load_workbook(BytesIO(workbook(case, compare(case))))
    assert book["Cash flow"]["A2"].data_type == "s"
    assert book["Cash flow"]["B5"].value is None
    assert book["Checks"]["B6"].value is None
