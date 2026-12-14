"""v0.67.14: "Fehler oder Idee?" in Settings → About opens a prefilled GitHub issue."""

from urllib.parse import parse_qs, urlparse

import pytest

from compago import __version__
from compago.core import feedback


def _query(url):
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


def test_bug_link_carries_version_system_and_language():
    url = feedback.issue_url("bug", "fr")
    assert url.startswith(feedback.ISSUES)
    q = _query(url)
    assert q == {"template": "bug.yml", "version": __version__, "language": "fr", "system": feedback.system_name()}


def test_idea_link_has_no_system():
    q = _query(feedback.issue_url("idea"))
    assert q["template"] == "idea.yml" and "system" not in q


def test_system_name_is_not_personal():
    import getpass
    import platform
    name = feedback.system_name()
    assert getpass.getuser() not in name and platform.node() not in name


def test_unknown_kind():
    with pytest.raises(ValueError):
        feedback.issue_url("spam")


def test_templates_exist_with_the_prefilled_fields():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent / ".github" / "ISSUE_TEMPLATE"
    for kind, name in feedback.TEMPLATES.items():
        text = (root / name).read_text(encoding="utf-8")
        for field in ("version", "language") + (("system",) if kind == "bug" else ()):
            assert f"id: {field}" in text


def test_about_has_both_buttons(tmp_path):
    from compago.ui.qt import application
    application()
    from compago.features.settings.view import SettingsView
    page = SettingsView(db_path=str(tmp_path / "t.db"))
    assert page.bug_button.text().startswith("Fehler melden")
    assert page.idea_button.text().startswith("Idee vorschlagen")
