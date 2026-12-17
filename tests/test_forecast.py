from dataclasses import astuple, replace

import pytest

from three_statement.checks import checks
from three_statement.forecast import forecast, project_year
from three_statement.models import Case
from three_statement.scenarios import compare, comparison_table


def test_base_year(case: Case) -> None:
    period = project_year(case.history[-1], case.scenarios["base"])
    assert astuple(period.income) == pytest.approx((
        2140000, 1348200, 791800, 502900, 288900, 59400,
        229500, 8800, 66210, 154490,
    ))
    b, f = period.balance, period.flow
    assert b.receivables == pytest.approx(2140000 * 40 / 365)
    assert b.inventory == pytest.approx(1348200 * 5 / 365)
    assert b.payables == pytest.approx(1348200 * 32 / 365)
    assert b.ppe == 330000 + 96300 - 59400
    assert b.retained_earnings == 320000 + 154490 * 0.65
    assert b.debt == 80000
    assert f.operating == pytest.approx(154490 + 59400 - (b.working_capital - 56000))
    assert f.investing == -96300
    assert f.financing == -30000 - 154490 * 0.35
    assert f.ending_cash == pytest.approx(168727.815068, abs=0.001)


def test_scenarios(case: Case) -> None:
    results = compare(case)
    assert len(comparison_table(results)) == 15
    for name, periods in results.items():
        assert [p.year for p in periods] == list(range(2026, 2031))
        previous = case.history[-1]
        for p in periods:
            assert p.opening == previous.balance
            assert p.balance.cash >= case.scenarios[name].minimum_cash - 0.01
            assert checks(p) == {"Balance sheet": True, "Cash tie-out": True,
                                 "Retained earnings": True}
            assert p.balance.debt >= 0
            previous = p
        assert periods[-1].balance.debt == 0
    for down, base, up in zip(results["downside"], results["base"], results["upside"]):
        assert down.income.ebitda < base.income.ebitda < up.income.ebitda


def test_revolver_and_opening_interest(case: Case) -> None:
    down = project_year(case.history[-1], case.scenarios["downside"])
    assert down.balance.cash == pytest.approx(100000)
    assert down.flow.revolver_change == pytest.approx(130336.520548)
    assert down.balance.revolver == down.flow.revolver_change
    recovery = project_year(down, case.scenarios["upside"])
    assert recovery.income.interest == pytest.approx(down.balance.total_debt * 0.08)
    assert recovery.flow.revolver_change == -down.balance.revolver
    assert recovery.balance.revolver == 0
    assert recovery.balance.cash > 100000
    assert all(checks(recovery).values())
    partial = project_year(down, replace(case.scenarios["base"], minimum_cash=260000))
    assert 0 < partial.balance.revolver < down.balance.revolver
    assert partial.balance.cash == pytest.approx(260000)


def test_loss_and_horizon(case: Case) -> None:
    drivers = replace(case.scenarios["base"], gross_margin=0)
    periods = forecast(case.history[-1], drivers, 2)
    assert len(periods) == 2
    assert periods[0].income.net_profit < 0
    assert periods[0].income.tax == periods[0].flow.dividends == 0
    with pytest.raises(ValueError):
        forecast(case.history[-1], drivers, 0)


def test_checks_detect_errors(case: Case) -> None:
    p = case.history[-1]
    assert not checks(replace(p, flow=replace(p.flow, dividends=1)))["Retained earnings"]
    broken = replace(p, balance=replace(p.balance, cash=p.balance.cash + 1))
    assert not checks(broken)["Balance sheet"]
    assert not checks(broken)["Cash tie-out"]


@pytest.mark.parametrize(("field", "value"), [
    ("dso", -1), ("gross_margin", 1.1), ("revenue_growth", -1.1),
    ("interest_rate", float("inf")), ("minimum_cash", True),
])
def test_invalid_drivers(case: Case, field: str, value: float) -> None:
    with pytest.raises(ValueError, match=field):
        replace(case.scenarios["base"], **{field: value})
