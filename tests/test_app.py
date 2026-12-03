from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")
# Device B's farm tab appears only when app/tab_farms.py exists (see docs/TEAM_PLAN.md), so the tab count follows it.
HAS_FARMS = (Path(APP).parent / "tab_farms.py").exists()


# Widgets are looked up by key, never by position, so new widgets from other devices cannot shift them.
def test_app_renders_without_errors():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    assert len(at.tabs) == 7 + HAS_FARMS
    assert at.tabs[1].label == "Site analysis"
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


def test_site_analysis_fallback_form_runs_analysis():
    """The map picker is a custom component (AppTest cannot click it); the coordinate form drives the same analysis."""
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception, at.exception
    at.number_input(key="site_lat").set_value(20.95)
    at.number_input(key="site_lon").set_value(85.23)
    at.slider(key="site_radius").set_value(10.0)
    at.button(key="site_go").click().run()
    assert not at.exception, at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "Where solar could go" in text and "Rooftops:" in text
    assert any(m.label == "Rooftop potential" for m in at.metric)


def test_site_analysis_refuses_points_outside_odisha():
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.number_input(key="site_lat").set_value(22.9)
    at.number_input(key="site_lon").set_value(87.9)
    at.button(key="site_go").click().run()
    assert not at.exception, at.exception
    assert any("outside Odisha" in w.value for w in at.warning)
