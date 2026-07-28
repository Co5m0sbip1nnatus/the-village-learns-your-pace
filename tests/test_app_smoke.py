"""UI smoke tests via streamlit.testing: the demo path renders every screen."""

import pytest
from streamlit.testing.v1 import AppTest

import core.storage as storage_mod


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_mod, "DEFAULT_DATA_DIR", tmp_path / "data")
    return AppTest.from_file("app.py", default_timeout=15)


def _click_button(at: AppTest, label_part: str) -> None:
    button = next(b for b in at.button if label_part in b.label)
    button.click()
    at.run()


def test_welcome_renders_without_exception(app):
    at = app.run()
    assert not at.exception
    labels = [b.label for b in at.button]
    assert any("Maya" in label for label in labels)
    assert any("Daniel" in label for label in labels)


def test_maya_demo_path_reaches_next_day(app):
    at = app.run()
    _click_button(at, "Maya")
    assert not at.exception

    # Prediction screen: defaults are fine, submit the form.
    _click_button(at, "Head to the garden")
    assert not at.exception

    # Quest screen: take the direct correction choice.
    _click_button(at, "quantity is off")
    assert not at.exception

    # Reflection screen: submit with defaults.
    _click_button(at, "Rest for the night")
    assert not at.exception

    # Next-day screen shows the reveal headings.
    headers = [h.value for h in at.subheader]
    assert any("changed" in h for h in headers)
    assert any("remembered" in h for h in headers)

    # Developer view renders with selection scores.
    at.toggle[0].set_value(True)
    at.run()
    assert not at.exception


def test_reset_returns_to_welcome(app):
    at = app.run()
    _click_button(at, "Maya")
    _click_button(at, "Head to the garden")
    _click_button(at, "quantity is off")
    _click_button(at, "Rest for the night")
    _click_button(at, "Start over")
    assert not at.exception
    labels = [b.label for b in at.button]
    assert any("Maya" in label for label in labels)
