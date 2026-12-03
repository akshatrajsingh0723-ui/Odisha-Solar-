from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def test_app_renders_without_errors():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    assert len(at.tabs) == 5
    assert at.title[0].value.startswith("Odisha Rooftop Solar")


def test_app_official_basis_and_map_metric():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value("official").run()
    assert not at.exception, at.exception
    at.selectbox[0].set_value("adoption_gap_pct").run()
    assert not at.exception, at.exception
    at.selectbox[1].set_value("Koraput").run()
    assert not at.exception, at.exception
