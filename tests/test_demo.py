"""Check demo figures, timing and export against the offline fictional case."""

import json
from pathlib import Path
from types import ModuleType

import pytest
from streamlit.testing.v1 import AppTest

from three_statement.excel import workbook
from three_statement.models import Case
from three_statement.reports import aud
from three_statement.scenarios import compare


@pytest.fixture
def demo(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Load the recorder without depending on the optional browser or audio tools."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from scripts import record_demo

    return record_demo


def test_narrated_walkthrough(demo: ModuleType) -> None:
    scenes = json.loads((demo.ROOT / "scripts/demo_narration.json").read_text())
    captions = {scene["id"]: scene["caption"] for scene in scenes}
    assert 7 <= len(scenes) == len(captions) <= 10
    assert scenes[0]["action"] == "title" and scenes[-1]["action"] == "credits"
    for scene in scenes:
        assert callable(getattr(demo.Walkthrough, scene["action"]))
        assert 0 < len(scene["caption"]) <= 65
        assert scene["narration"].strip() and "\n" not in scene["narration"]

    app = AppTest.from_file(demo.ROOT / "app/streamlit_app.py", default_timeout=15).run()
    assert app.metric[2].value == "A$374,367" and app.metric[2].value in captions["base"]
    assert app.metric[3].value == "A$0"
    days = app.number_input(key="base_dso")
    assert days.value == 40
    days.set_value(60.0).run()
    assert app.metric[2].value == "A$217,905" and app.metric[2].value in captions["collections"]
    checks, income, balance, _, cash, _ = (grid.value for grid in app.dataframe)
    assert checks.iloc[:, -5:].eq("Pass").all().all()
    year = "FY2026 Forecast"
    assert aud(income.loc["Net profit", year]) in captions["income"]
    borrowed = cash.loc["Revolver movement", year]
    assert borrowed == balance.loc["Revolver", year]
    assert aud(borrowed) in captions["cash"]

    app.button[0].click().run()
    assert app.metric[2].value == "A$374,367"
    app.selectbox[0].select("downside").run()
    assert app.metric[2].value == "A$100,000"
    assert app.metric[3].value in captions["downside"]
    app.selectbox[0].select("upside").run()
    assert app.metric[2].value == "A$635,483"
    app.radio[0].set_value("Cash").run()
    app.selectbox[0].select("base").run()
    assert app.metric[2].value == "A$374,367"
    assert not app.exception


def test_workbook_preview(demo: ModuleType, case: Case, tmp_path: Path) -> None:
    path = tmp_path / "base_forecast.xlsx"
    results = compare(case, 5)
    path.write_bytes(workbook(case, results))
    card = demo.workbook_card(path)
    assert "FY2030" in card and card.count("<tr>") == 4
    for name, forecast in results.items():
        assert name.title() in card
        assert aud(forecast[-1].balance.cash) in card
        assert aud(forecast[-2].balance.cash) not in card or name == "downside"
    assert "Checks" in card and "Scenario comparison" in card


def test_scene_timing(demo: ModuleType) -> None:
    assert demo.ass_time(59.999) == "0:01:00.00"
    assert demo.ass_time(72.3456) == "0:01:12.35"
    assert demo.speech_tempo(75, 10) == 1
    for length in (51, 92):
        assert length / demo.speech_tempo(length, 10) + 8 == pytest.approx(76)
    assert demo.scene_frames(48_000) == 54
    assert demo.scene_frames(48_000 + 900) == 55


def test_first_frame(demo: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    def levels(*args: object) -> bytes:
        return bytes([255, 80, 255, 79, 80, 81, 235])

    monkeypatch.setattr(demo.subprocess, "check_output", levels)
    assert demo.first_title_frame(Path("capture.webm")) == 6
