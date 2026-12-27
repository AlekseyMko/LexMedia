"""The visualisation in the menu of the playing screen."""
import xml.etree.ElementTree as ET

import pytest

from lexmedia import music
from test_kodi_skin_queue_edits import music_area  # noqa: F401

SAY = music.texts("en")
SPECTRUM, WAVEFORM = "visualization.spectrum", "visualization.waveform"
HELD = [(SPECTRUM, "Spectrum"), (WAVEFORM, "Waveform")]


def visuals(current="", held=HELD):
    return {"title": "Visualisation", "configure": "Configure", "current": current, "held": held}


@pytest.mark.parametrize("station", ["", "X"])
@pytest.mark.parametrize("current, detail", [("", SAY["off"]), (WAVEFORM, "Waveform")])
def test_the_menu_tells_which_visualisation_runs(station, current, detail):
    rows = music.sheet("now", SAY, station=station, visuals=visuals(current))[1]
    (row,) = [row for row in rows if row["choice"] == "open:visual"]
    assert (row["label"], row["detail"]) == ("Visualisation", detail) and rows[-1]["choice"] == "open:sleep"


def test_without_an_installed_visualisation_there_is_no_row():
    assert "open:visual" not in [row["choice"] for row in music.sheet("now", SAY, visuals=visuals(held=[]))[1]]


@pytest.mark.parametrize("current, chosen, last", [("", "visual:", f"visual:{WAVEFORM}"), (SPECTRUM, f"visual:{SPECTRUM}", "visual_settings")])
def test_its_page_has_off_what_is_installed_and_the_settings_of_the_one_that_runs(current, chosen, last):
    title, rows = music.sheet("visual", SAY, visuals=visuals(current))
    assert title == "Visualisation" and [row["choice"] for row in rows][:3] == ["visual:", f"visual:{SPECTRUM}", f"visual:{WAVEFORM}"]
    assert [row["choice"] for row in rows if row["chosen"]] == [chosen] and rows[-1]["choice"] == last


@pytest.fixture
def screen(music_area, monkeypatch):
    area, _ = music_area
    kodi = {"value": SPECTRUM, "set": [], "waits": 0}

    def call(method, params):
        if method == "Settings.SetSettingValue":
            assert params["setting"] == "musicplayer.visualisation"
            kodi["set"].append(params["value"])
            kodi["value"], kodi["waits"] = params["value"], 0
            return True
        return {"Settings.GetSettingValue": {"value": kodi["value"]},
                "Addons.GetAddons": {"addons": [{"addonid": one, "name": name} for one, name in reversed(HELD)]}}[method]

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area.xbmc, "sleep", lambda ms: kodi.update(waits=kodi["waits"] + ms), raising=False)
    monkeypatch.setattr(area.xbmc, "getLocalizedString", lambda number: {250: "Visualisation", 24020: "Configure"}[number], raising=False)
    return area, kodi


@pytest.mark.parametrize("current, wanted, sent", [
    (SPECTRUM, WAVEFORM, ["", WAVEFORM]), ("", WAVEFORM, [WAVEFORM]), (SPECTRUM, "", [""]), (SPECTRUM, SPECTRUM, []), ("", "", [])])
def test_the_old_one_is_let_go_before_another_comes(screen, current, wanted, sent):
    area, kodi = screen
    kodi["value"] = current
    area.show_visual(wanted)
    assert kodi["set"] == sent and kodi["value"] == wanted


def test_what_is_installed_stands_by_name_and_one_that_is_gone_counts_as_off(screen):
    area, kodi = screen
    assert area.visualisations() == visuals(SPECTRUM)
    kodi["value"] = "visualization.gone"
    assert area.visualisations()["current"] == ""


def test_the_sheet_draws_the_detail_of_a_row(skin_built):
    sheet = ET.parse(skin_built / "xml/Custom_1152_LexMediaMusicSheet.xml").getroot()
    for look in ("itemlayout", "focusedlayout"):
        assert [node for node in sheet.iter(look) for one in node.iter("label") if one.text == "$INFO[ListItem.Label2]"], look
