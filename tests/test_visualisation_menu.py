"""The visualisation in the menu of the playing screen."""
import xml.etree.ElementTree as ET

import pytest

from lexmedia import music
from test_kodi_skin_queue_edits import music_area  # noqa: F401

SAY = music.texts("en")
SPECTRUM, WAVEFORM = "visualization.spectrum", "visualization.waveform"
HELD = [(SPECTRUM, "Spectrum"), (WAVEFORM, "Waveform")]


def visuals(current="", held=HELD, settings=True):
    return {"title": "Visualisation", "configure": "Configure" if current and settings else "", "current": current, "held": held}


@pytest.mark.parametrize("station", ["", "X"])
@pytest.mark.parametrize("current, detail", [("", SAY["off"]), (WAVEFORM, "Waveform")])
def test_the_menu_tells_which_visualisation_runs(station, current, detail):
    rows = music.sheet("now", SAY, station=station, visuals=visuals(current))[1]
    (row,) = [row for row in rows if row["choice"] == "open:visual"]
    assert (row["label"], row["detail"]) == ("Visualisation", detail) and rows[-1]["choice"] == "open:sleep"


def test_without_an_installed_visualisation_there_is_no_row():
    assert "open:visual" not in [row["choice"] for row in music.sheet("now", SAY, visuals=visuals(held=[]))[1]]


@pytest.mark.parametrize("current, settings, chosen, last", [
    ("", True, "visual:", f"visual:{WAVEFORM}"), (SPECTRUM, True, f"visual:{SPECTRUM}", "visual_settings"), (SPECTRUM, False, f"visual:{SPECTRUM}", f"visual:{WAVEFORM}")])
def test_its_page_has_off_what_is_installed_and_the_settings_of_the_one_that_runs(current, settings, chosen, last):
    title, rows = music.sheet("visual", SAY, visuals=visuals(current, settings=settings))
    assert title == "Visualisation" and [row["choice"] for row in rows][:3] == ["visual:", f"visual:{SPECTRUM}", f"visual:{WAVEFORM}"]
    assert [row["choice"] for row in rows if row["chosen"]] == [chosen] and rows[-1]["choice"] == last


@pytest.fixture
def screen(music_area, monkeypatch):
    area, _ = music_area
    kodi = {"value": SPECTRUM, "done": []}

    def call(method, params):
        if method == "Settings.SetSettingValue":
            kodi["done"].append((params["setting"], params["value"]))
        return {"Settings.GetSettingValue": {"value": kodi["value"]},
                "Addons.GetAddons": {"addons": [{"addonid": one, "name": name, "path": f"/addons/{one}"} for one, name in reversed(HELD)]}}.get(method, True)

    monkeypatch.setattr(area.kodi, "call", call)
    for name in ("sheet_gone", "save_kodi"):
        monkeypatch.setattr(area.kodi, name, lambda name=name: kodi["done"].append(name), raising=False)
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, wait=False: kodi["done"].append(command))
    monkeypatch.setattr(area.xbmcvfs, "exists", lambda path: path == f"/addons/{SPECTRUM}/resources/settings.xml")
    monkeypatch.setattr(area.xbmc, "getLocalizedString", lambda number: {250: "Visualisation", 24020: "Configure"}[number], raising=False)
    return area, kodi


def picked(area, monkeypatch, choice):
    monkeypatch.setattr(area, "label", lambda name: choice if name.endswith("Property(choice)") else "")
    area.pick()


@pytest.mark.parametrize("wanted", [WAVEFORM, ""])
def test_the_page_takes_the_chosen_one_once_the_sheet_has_gone(screen, monkeypatch, wanted):
    """The builtins go to the topmost dialog, so not while the sheet fades out."""
    area, kodi = screen
    picked(area, monkeypatch, f"visual:{wanted}")
    assert kodi["done"] == ["Dialog.Close(1152)", "sheet_gone", ("musicplayer.visualisation", wanted), "save_kodi", "Control.SetHidden(7000)", "Control.SetVisible(7000)"]


def test_the_settings_of_the_one_that_runs_open(screen, monkeypatch):
    area, kodi = screen
    monkeypatch.setattr(area.kodi, "sheet_gone", lambda: True)
    picked(area, monkeypatch, "visual_settings")
    assert kodi["done"][-1] == "Addon.Default.OpenSettings(xbmc.player.musicviz)"


def test_the_page_has_the_control_that_is_drawn_anew(skin_built, screen):
    page = ET.parse(skin_built / "xml/MyPlaylist.xml").getroot()
    assert [node.get("id") for node in page.iter("control") if node.get("type") == "visualisation"] == [str(screen[0].VISUAL_CONTROL)]


def test_what_is_installed_stands_by_name_and_one_that_is_gone_counts_as_off(screen):
    area, kodi = screen
    assert area.visualisations() == visuals(SPECTRUM)
    kodi["value"] = WAVEFORM
    assert area.visualisations() == visuals(WAVEFORM, settings=False)
    kodi["value"] = "visualization.gone"
    assert area.visualisations()["current"] == ""


def test_the_sheet_draws_the_detail_of_a_row(skin_built):
    sheet = ET.parse(skin_built / "xml/Custom_1152_LexMediaMusicSheet.xml").getroot()
    for look in ("itemlayout", "focusedlayout"):
        assert [node for node in sheet.iter(look) for one in node.iter("label") if one.text == "$INFO[ListItem.Label2]"], look
