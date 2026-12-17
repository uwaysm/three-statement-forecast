"""Interactive offline scenario modelling for the fictional sample case."""

from dataclasses import asdict, replace
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from three_statement.excel import workbook
from three_statement.history import load_case
from three_statement.models import RATES, SCENARIOS, Drivers
from three_statement.reports import DRIVER_LABELS, TOTALS, aud, statements
from three_statement.scenarios import compare, comparison_table

SAMPLE = Path(__file__).resolve().parents[1] / "cases/sample_sme_history.yaml"
COLOURS = ["#087863", "#2763A3", "#B76432"]


def edit_drivers(name: str, drivers: Drivers) -> Drivers:
    """Keep each scenario's edits independent across reruns."""
    values = {}
    groups = {
        "Trading": ["revenue_growth", "gross_margin", "opex_ratio"],
        "Working capital": ["dso", "dio", "dpo"],
        "Investment and funding": ["capex_ratio", "depreciation_rate", "interest_rate",
                                   "annual_repayment", "minimum_cash"],
        "Tax and distributions": ["tax_rate", "dividend_payout"],
    }
    for group, keys in groups.items():
        with st.expander(group, expanded=group == "Trading"):
            for key in keys:
                scale = 100 if key in RATES else 1
                unit = " (%)" if key in RATES else " (AUD)" if key in {"annual_repayment", "minimum_cash"} else ""
                bounded = key in {"gross_margin", "tax_rate", "dividend_payout", "depreciation_rate"}
                values[key] = st.number_input(
                    DRIVER_LABELS[key] + unit,
                    min_value=-100.0 if key == "revenue_growth" else 0.0,
                    max_value=100.0 if bounded else None,
                    value=round(float(getattr(drivers, key)) * scale, 5),
                    step=0.5 if key in RATES else 1000.0 if unit else 1.0,
                    key=f"{name}_{key}",
                ) / scale
    return Drivers(**values)


def chart(frame: pd.DataFrame, last_actual: int | None = None) -> None:
    """Show annual AUD balances, shading the historical observations."""
    figure = go.Figure()
    for label, colour in zip(frame.columns, COLOURS):
        figure.add_scatter(
            x=frame.index, y=frame[label], name=label, mode="lines+markers",
            line=dict(color=colour, width=3), marker=dict(size=7),
            hovertemplate="A$%{y:,.0f}<extra>%{fullData.name}</extra>",
        )
    if last_actual:
        figure.add_vrect(x0=frame.index[0] - 0.3, x1=last_actual + 0.5,
                         fillcolor="#EFF5F4", line_width=0, layer="below")
    figure.update_layout(
        height=260, margin=dict(l=70, r=22, t=32, b=32),
        legend=dict(orientation="h", y=1.02, yanchor="bottom"),
        xaxis=dict(tickformat="d", dtick=1 if len(frame) <= 10 else 2, showgrid=False),
        yaxis=dict(tickprefix="A$", tickformat=".3~s", rangemode="tozero", gridcolor="#E6ECEF"),
        hovermode="x unified",
    )
    st.plotly_chart(figure, theme=None, config={"displayModeBar": False})


def show_statement(table: pd.DataFrame) -> None:
    styled = table.style.format(aud, na_rep="—").set_properties(
        subset=pd.IndexSlice[table.index.isin(TOTALS), :],
        **{"background-color": "#E3EFF3", "font-weight": "bold"},
    )
    st.dataframe(styled, height="content", width="stretch")


def main() -> None:
    st.set_page_config(page_title="Three-statement forecast", layout="wide")
    case = load_case(SAMPLE)
    with st.sidebar:
        st.header("Forecast settings")
        name = st.selectbox("Scenario", SCENARIOS, index=1, format_func=str.title)
        years = st.number_input("Forecast years", min_value=1, value=5)
        if "drivers" not in st.session_state:
            st.session_state.drivers = case.scenarios.copy()
        settings = st.session_state.drivers
        if st.button("Reset selected scenario", width="stretch"):
            settings[name] = case.scenarios[name]
            for key in asdict(settings[name]):
                st.session_state.pop(f"{name}_{key}", None)
        settings[name] = edit_drivers(name, settings[name])
        st.caption("Interest uses opening term debt and revolver balances. Surplus cash repays the revolver.")
    case = replace(case, scenarios=settings)
    results = compare(case, years)
    forecast = results[name]
    tables = statements(case.history, forecast)
    latest = forecast[-1]
    actual = case.history[-1]
    header, action = st.columns([4, 1], vertical_alignment="center")
    header.caption(f"{case.company}  ·  {case.description}")
    header.title("Three-statement forecast")
    action.download_button(
        "Download Excel", workbook(case, results, name), f"{name}_forecast.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary", width="stretch",
    )
    st.subheader(f"{name.title()} case · FY{latest.year}")
    st.caption(f"Change from FY{actual.year} actuals · All figures in AUD")
    metrics = {
        "Revenue": (latest.income.revenue, actual.income.revenue),
        "EBITDA": (latest.income.ebitda, actual.income.ebitda),
        "Cash": (latest.balance.cash, actual.balance.cash),
        "Total debt": (latest.balance.total_debt, actual.balance.total_debt),
    }
    for col, (label, (end, start)) in zip(st.columns(4), metrics.items()):
        col.metric(label, aud(end), aud(end - start), border=True,
                   delta_color="inverse" if label == "Total debt" else "normal")
    overview, income, balance, flow, comparison = st.tabs(
        ["Overview", "Income statement", "Balance sheet", "Cash flow", "Scenarios"]
    )
    with overview:
        data = comparison_table({name: case.history + forecast}).set_index("Year")
        left, right = st.columns(2)
        with left:
            st.markdown("**Trading performance**")
            chart(data[["Revenue", "EBITDA"]], actual.year)
        with right:
            st.markdown("**Liquidity and borrowing**")
            chart(data[["Cash", "Total debt"]], actual.year)
        st.caption("Shading marks historical years.")
        st.subheader("Integrity checks")
        checks = tables["Checks"]
        st.dataframe(checks.style.map(lambda value: "background-color: #D0F1E4"
                                     if value == "Pass" else "background-color: #FFD8D2"),
                     width="stretch", height="content")
    with income:
        show_statement(tables["Income statement"])
    with balance:
        show_statement(tables["Balance sheet"])
        st.markdown("**Debt and revolver schedule**")
        show_statement(tables["Debt and revolver schedule"])
    with flow:
        show_statement(tables["Cash flow"])
    with comparison:
        frame = comparison_table(results)
        columns = ["Revenue", "EBITDA", "Cash", "Total debt"]
        metric = st.radio("Compare scenarios", columns, horizontal=True)
        chart(frame.pivot(index="Year", columns="Scenario", values=metric))
        st.dataframe(frame.style.format({key: aud for key in columns}),
                     hide_index=True, width="stretch", height="content")


if __name__ == "__main__":
    main()
