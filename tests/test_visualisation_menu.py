"""The visualisation in the menu of the playing screen."""
import xml.etree.ElementTree as ET

import pytest

from lexmedia import music
from test_kodi_skin_queue_edits import music_area  # noqa: F401

SAY = music.texts("en")
SPECTRUM, WAVEFORM = "visualization.spectrum", "visualization.waveform"
HELD = [(SPECTRUM, "Spectrum"), (WAVEFORM, "Waveform")]


MORE = [("visualization.goom", "Goom"), ("visualization.projectm", "projectM")]


def visuals(current="", held=HELD, settings=True, more=()):
    return {"title": "Visualisation", "configure": "Configure" if current and settings else "", "current": current, "held": held, "more": "Get more...", "to_get": list(more)}


@pytest.mark.parametrize("station", ["", "X"])
@pytest.mark.parametrize("current, detail", [("", SAY["off"]), (WAVEFORM, "Waveform")])
def test_the_menu_tells_which_visualisation_runs(station, current, detail):
    rows = music.sheet("now", SAY, station=station, visuals=visuals(current))[1]
    (row,) = [row for row in rows if row["choice"] == "open:visual"]
    assert (row["label"], row["detail"]) == ("Visualisation", detail) and rows[-1]["choice"] == "open:sleep"


@pytest.mark.parametrize("more, there", [((), False), (MORE, True)])
def test_without_an_installed_visualisation_there_is_a_row_only_where_one_can_be_had(more, there):
    rows = music.sheet("now", SAY, visuals=visuals(held=[], more=more))[1]
    assert [row["detail"] for row in rows if row["choice"] == "open:visual"] == [SAY["off"]] * there


@pytest.mark.parametrize("held", [HELD, []])
def test_the_page_ends_with_a_way_to_more_and_that_page_names_them(held):
    page = visuals(held=held, more=MORE)
    row = music.sheet("visual", SAY, visuals=page)[1][-1]
    assert (row["label"], row["choice"]) == ("Get more...", "open:visual_more")
    title, rows = music.sheet("visual_more", SAY, visuals=page)
    assert title == "Visualisation" and [(row["label"], row["choice"]) for row in rows] == [("Goom", "visual_get:visualization.goom"), ("projectM", "visual_get:visualization.projectm")]


@pytest.mark.parametrize("current, settings, chosen, last", [
    ("", True, "visual:", f"visual:{WAVEFORM}"), (SPECTRUM, True, f"visual:{SPECTRUM}", "visual_settings"), (SPECTRUM, False, f"visual:{SPECTRUM}", f"visual:{WAVEFORM}")])
def test_its_page_has_off_what_is_installed_and_the_settings_of_the_one_that_runs(current, settings, chosen, last):
    title, rows = music.sheet("visual", SAY, visuals=visuals(current, settings=settings))
    assert title == "Visualisation" and [row["choice"] for row in rows][:3] == ["visual:", f"visual:{SPECTRUM}", f"visual:{WAVEFORM}"]
    assert [row["choice"] for row in rows if row["chosen"]] == [chosen] and rows[-1]["choice"] == last


@pytest.fixture
def screen(music_area, monkeypatch):
    area, _ = music_area
    kodi = {"value": SPECTRUM, "done": [], "held": list(HELD), "to_get": list(MORE), "asked": []}

    def call(method, params):
        if method == "Settings.SetSettingValue":
            kodi["done"].append((params["setting"], params["value"]))
        if method == "Addons.GetAddons":
            installed = params.get("installed", True)
            kodi["asked"].append(installed)
            assert installed or "enabled" not in params, "Kodi gives nothing that is not installed when it is asked for the enabled ones"
            return {"addons": [{"addonid": one, "name": name, "path": f"/addons/{one}"} for one, name in reversed(kodi["held" if installed else "to_get"])]}
        return {"Settings.GetSettingValue": {"value": kodi["value"]}}.get(method, True)

    monkeypatch.setattr(area.kodi, "call", call)
    for name in ("sheet_gone", "save_kodi"):
        monkeypatch.setattr(area.kodi, name, lambda name=name: kodi["done"].append(name), raising=False)
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, wait=False: kodi["done"].append(command))
    monkeypatch.setattr(area.xbmcvfs, "exists", lambda path: path == f"/addons/{SPECTRUM}/resources/settings.xml")
    monkeypatch.setattr(area.xbmc, "getLocalizedString", lambda number: {250: "Visualisation", 24020: "Configure", 21452: "Get more..."}[number], raising=False)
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


def test_the_one_that_runs_is_not_started_anew(screen, monkeypatch):
    area, kodi = screen
    picked(area, monkeypatch, f"visual:{SPECTRUM}")
    assert kodi["done"] == ["Dialog.Close(1152)"]


@pytest.mark.parametrize("agreed", [True, False])
def test_a_new_one_is_installed_by_kodi_and_then_runs(screen, monkeypatch, agreed):
    """Kodi asks first, and its builtin comes back when the add-on is there or the viewer has said no."""
    area, kodi = screen
    goom = MORE[0]

    def builtin(command, wait=False):
        kodi["done"].append((command, wait) if command.startswith("InstallAddon") else command)
        if agreed and command.startswith("InstallAddon"):
            kodi["held"].append(goom)
    monkeypatch.setattr(area.xbmc, "executebuiltin", builtin)
    monkeypatch.setattr(area.kodi, "sheet_gone", lambda: kodi["done"].append("sheet_gone") or True)
    picked(area, monkeypatch, f"visual_get:{goom[0]}")
    assert kodi["done"][:3] == ["Dialog.Close(1152)", "sheet_gone", (f"InstallAddon({goom[0]})", True)]
    assert (("musicplayer.visualisation", goom[0]) in kodi["done"]) == agreed


def test_the_new_one_is_drawn_once_kodis_dialog_has_gone(screen, monkeypatch):
    """Until its closing has faded the builtins for the control go to the dialog, and the old one is drawn on."""
    area, kodi = screen
    kodi["held"].append(MORE[0])
    fading = [True, True, False]
    monkeypatch.setattr(area.kodi, "sheet_gone", lambda: True)
    monkeypatch.setattr(area.kodi, "wait_for", lambda ready: next(kodi["done"].append("dialog has gone") or True for _ in range(9) if ready()), raising=False)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition == "System.HasVisibleModalDialog" and fading.pop(0))
    picked(area, monkeypatch, f"visual_get:{MORE[0][0]}")
    assert kodi["done"].index("dialog has gone") < kodi["done"].index("Control.SetHidden(7000)") and not fading


def test_kodi_is_asked_what_can_be_had_only_when_it_is_shown(screen):
    area, kodi = screen
    assert area.visualisations(menu=True)["to_get"] == [] and kodi["asked"] == [True]
    kodi["held"].clear()
    assert area.visualisations(menu=True)["to_get"] == MORE
    kodi["asked"].clear()
    assert area.visualisations()["to_get"] == MORE and kodi["asked"] == [True, False]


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
    assert area.visualisations() == visuals(SPECTRUM, more=MORE)
    kodi["value"] = WAVEFORM
    assert area.visualisations() == visuals(WAVEFORM, settings=False, more=MORE)
    kodi["value"] = "visualization.gone"
    assert area.visualisations()["current"] == ""


def test_the_sheet_draws_the_detail_of_a_row(skin_built):
    sheet = ET.parse(skin_built / "xml/Custom_1152_LexMediaMusicSheet.xml").getroot()
    for look in ("itemlayout", "focusedlayout"):
        assert [node for node in sheet.iter(look) for one in node.iter("label") if one.text == "$INFO[ListItem.Label2]"], look
