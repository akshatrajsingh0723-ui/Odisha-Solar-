from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")
# Device B's farm tab appears only when app/tab_farms.py exists (see docs/TEAM_PLAN.md), so the tab count follows it.
HAS_FARMS = (Path(APP).parent / "tab_farms.py").exists()


# Widgets are looked up by key, never by position, so new widgets from other devices cannot shift them.
def test_app_renders_without_errors():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    assert len(at.tabs) == 6 + HAS_FARMS
    assert at.title[0].value.startswith("Odisha Rooftop Solar")


def test_app_official_basis_and_map_metric():
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.radio(key="basis").set_value("official").run()
    assert not at.exception, at.exception
    at.selectbox(key="map_metric").set_value("adoption_gap_pct").run()
    assert not at.exception, at.exception
    at.selectbox(key="profile_district").set_value("Koraput").run()
    assert not at.exception, at.exception


def test_rooftop_tab_district_and_controls():
    at = AppTest.from_file(APP, default_timeout=90).run()
    at.selectbox(key="roof_district").set_value("Khordha").run()
    assert not at.exception, at.exception
    at.selectbox(key="roof_metric").set_value("home_roofs").run()
    assert not at.exception, at.exception
    at.select_slider(key="home_max").set_value(100).run()
    at.select_slider(key="big_min").set_value(2000).run()
    assert not at.exception, at.exception
