import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from test_helper_python_3_8 import Properties


@pytest.fixture
def areas(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs")}):
        from lexmedia import area_edit, area_library, area_music

        yield area_library, area_music, area_edit


def test_tag_editor_uses_the_action_name_only_for_tags(areas, monkeypatch):
    _, _, edit = areas
    monkeypatch.setattr(edit.kodi, "spoken", lambda: "de")
    assert edit.tag_title("label") == edit.menu.texts("de")["quicktag"] == "Tags bearbeiten"
    assert edit.tag_title("genre") == edit.say()["genre"]


def test_last_tag_and_last_suggestion_disappear(areas, monkeypatch):
    _, _, edit = areas
    home = Properties()
    monkeypatch.setattr(edit.kodi, "home", lambda: home)
    monkeypatch.setattr(edit, "TAGS", {"tags": ["Drama"], "suggestions": ["Comedy"]})
    edit.render_tags()
    assert home["lm.tagrow.0.label"] == "Drama"
    assert home["lm.tagchip.0.label"] == "Comedy"
    edit.TAGS.update(tags=[], suggestions=[])
    edit.render_tags()
    assert not home["lm.tagrow.0.label"]
    assert not home["lm.tagchip.0.label"]


def test_switch_releases_focus_after_first_success(areas, monkeypatch):
    library, _, _ = areas
    now = [0]
    sent = []
    monkeypatch.setattr(library, "time", SimpleNamespace(monotonic=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt)))

    def visible(condition):
        if "ModalDialog" in condition:
            return now[0] < 0.35
        if "lm.albums.seen" in condition:
            return now[0] >= 0.4
        if "HasFocus" in condition:
            return bool(sent) and now[0] < 0.6
        return now[0] >= 0.2

    monkeypatch.setattr(library, "xbmc", SimpleNamespace(getCondVisibility=visible, executebuiltin=sent.append))
    library.settle_on("music", 511)
    assert sent == ["SetFocus(511)"]
    assert 0.4 <= now[0] < 0.6


def test_late_radio_cover_cannot_replace_new_station(areas, monkeypatch):
    _, music, _ = areas
    station = ["A"]
    fields = {}
    monkeypatch.setattr(music, "xbmc", SimpleNamespace(getCondVisibility=lambda condition: True))
    monkeypatch.setattr(music, "label", lambda name: station[0])
    monkeypatch.setattr(music, "tell", fields.update)

    def blur(picture):
        if picture == "A":
            station[0] = "B"
            music.radio_preview()
        return picture + ".png"

    monkeypatch.setattr(music, "blur", blur)
    music.radio_preview()
    assert fields == {"radio_station": "B", "radio_blur": "B.png"}
