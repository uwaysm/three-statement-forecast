from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_dashboard() -> None:
    app = AppTest.from_file(Path("app/streamlit_app.py").resolve(), default_timeout=15).run()
    assert not app.exception
    assert app.metric[0].value == "A$2,805,103"
    assert len(app.get("plotly_chart")) == 3
    assert len(app.get("download_button")) == 1
    app.number_input[0].set_value(1).run()
    app.number_input(key="base_revenue_growth").set_value(10.0).run()
    assert app.metric[0].value == "A$2,200,000"
    app.selectbox[0].select("downside").run()
    assert app.metric[0].value == "A$1,940,000"
    app.selectbox[0].select("base").run()
    assert app.metric[0].value == "A$2,200,000"
    app.button[0].click().run()
    assert app.metric[0].value == "A$2,140,000"
    assert not app.exception
