"""The screens run from start to finish without errors."""
import pytest
from streamlit.testing.v1 import AppTest

from ips.pipeline import ROOT


def open_screen(path, **state):
    screen = AppTest.from_file(str(ROOT / "app" / path), default_timeout=60)
    for key, value in state.items():
        screen.session_state[key] = value
    screen.run()
    assert not screen.exception, screen.exception
    return screen


@pytest.fixture(autouse=True)
def screen_imports(monkeypatch):
    """The screens import their helper module from the app folder, as Streamlit does."""
    import streamlit as st

    monkeypatch.syspath_prepend(str(ROOT / "app"))
    st.cache_resource.clear()


def test_executive_view_lists_every_insight():
    screen = open_screen("Home.py", dataset="telecom")
    text = " ".join(m.value for m in screen.markdown)
    assert "eSIM activation is failing" in text and "Routers are overheating" in text
    assert any("estimated from star ratings" in c.value for c in screen.caption)


def test_drill_down_shows_query_and_records():
    screen = open_screen("pages/1_Why_this_score.py", dataset="telecom", insight="TEL-02")
    assert "SELECT" in screen.code[0].value
    assert len(screen.dataframe[0].value) == 25
    next(b for b in screen.button if b.label.startswith("Read all")).click().run()
    assert not screen.exception
    assert len(screen.dataframe[0].value) > 25


def test_live_lab_adds_complaints_and_shows_the_change(tmp_path, monkeypatch):
    import shutil

    from ips import pipeline

    if not pipeline.db_file("telecom").exists():
        pipeline.build_database("telecom")
    copy = tmp_path / "telecom.db"
    shutil.copy(pipeline.db_file("telecom"), copy)
    monkeypatch.setattr(pipeline, "db_file", lambda name: copy)
    screen = open_screen("pages/2_Live_lab.py", dataset="telecom")
    next(b for b in screen.button if b.label == "Add complaints").click().run()
    assert not screen.exception, screen.exception
    assert any("Added 60" in s.value for s in screen.success)
    assert len(screen.dataframe) >= 1


def test_time_machine_and_run_records_open():
    open_screen("pages/3_Time_machine.py", dataset="telecom")
    open_screen("pages/4_Run_records.py", dataset="telecom")
