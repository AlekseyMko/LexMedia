"""The visualisation in the menu of the playing screen."""
import xml.etree.ElementTree as ET

import pytest

from lexmedia import music
from test_kodi_skin_queue_edits import music_area  # noqa: F401

SAY = music.texts("en")
SPECTRUM, WAVEFORM = "visualization.spectrum", "visualization.waveform"
HELD = [(SPECTRUM, "Spectrum"), (WAVEFORM, "Waveform")]
GOOM = "visualization.goom"
MORE = [(GOOM, "Goom"), ("visualization.projectm", "projectM")]
DIALOG, INSTALLED, END = "System.HasVisibleModalDialog", f"System.AddonIsEnabled({GOOM})", "the end of Kodi"


def visuals(current="", held=HELD, settings=True, more=()):
    return {"title": "Visualisation", "configure": "Configure" if current and settings else "", "current": current, "held": held, "more": "Get more...", "to_get": list(more)}


@pytest.mark.parametrize("station", ["", "X"])
@pytest.mark.parametrize("current, detail", [("", SAY["off"]), (WAVEFORM, "Waveform")])
def test_the_menu_tells_which_visualisation_runs(station, current, detail):
    rows = music.sheet("now", SAY, station=station, visuals=visuals(current))[1]
    (row,) = [row for row in rows if row["choice"] == "open:visual"]
    assert (row["label"], row["detail"]) == ("Visualisation", detail) and rows[-2]["choice"] == "open:sleep"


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
    """`time`: what is true from one wait of the helper to the next; the last lasts for ever. Kodi tells of its END only the monitors there are at that moment."""
    area, _ = music_area
    kodi = {"value": SPECTRUM, "done": [], "held": list(HELD), "to_get": list(MORE), "asked": [], "time": [{DIALOG}, {DIALOG}, set()], "waits": 0}
    monitors = []

    def now():
        return kodi["time"][0]

    class Monitor:
        def __init__(self):
            self.told = False
            monitors.append(self)

        def waitForAbort(self, _):
            assert kodi["waits"] < 5000, "waits for ever"
            kodi["waits"] += 1
            if len(kodi["time"]) > 1:
                kodi["time"].pop(0)
            return self.told

    def visible(condition):
        if END in now() and not any(one.told for one in monitors):
            for one in monitors:
                one.told = True
        return condition in now()

    def builtin(command, wait=False):
        assert not command.startswith("Control.") or DIALOG not in now(), "it goes to the dialog that is still seen, not to the page"
        kodi["done"].append((command, wait))

    def call(method, params):
        if method == "Settings.SetSettingValue":
            kodi["done"].append((params["setting"], params["value"]))
        if method == "Addons.GetAddons":
            installed = params.get("installed", True)
            kodi["asked"].append(installed)
            assert installed or "enabled" not in params, "Kodi gives nothing that is not installed when it is asked for the enabled ones"
            found = [{"addonid": one, "name": name, "path": f"/addons/{one}"} for one, name in reversed(kodi["held" if installed else "to_get"])]
            return {"limits": {"total": len(found)}, **({"addons": found} if found else {})}
        return {"Settings.GetSettingValue": {"value": kodi["value"]}}.get(method, True)

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area.kodi, "sheet_gone", lambda: kodi["done"].append("sheet_gone") or True)
    monkeypatch.setattr(area.kodi, "save_kodi", lambda: kodi["done"].append("save_kodi"), raising=False)
    monkeypatch.setattr(area.kodi, "show_sheet", lambda window, name, rows, **_: kodi["done"].append([row["choice"] for row in rows]), raising=False)
    monkeypatch.setattr(area.xbmc, "Monitor", Monitor)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", visible)
    monkeypatch.setattr(area.xbmc, "executebuiltin", builtin)
    monkeypatch.setattr(area.xbmcvfs, "exists", lambda path: path == f"/addons/{SPECTRUM}/resources/settings.xml")
    monkeypatch.setattr(area.xbmc, "getLocalizedString", lambda number: {250: "Visualisation", 24020: "Configure", 21452: "Get more...", 31939: "Queue beside the cover"}[number], raising=False)
    return area, kodi


def picked(area, monkeypatch, choice):
    monkeypatch.setattr(area, "label", lambda name: choice if name.endswith("Property(choice)") else "")
    area.pick()


CLOSED = ("Dialog.Close(1152)", True)


def drawn(wanted):
    return [("musicplayer.visualisation", wanted), "save_kodi", ("Control.SetHidden(7000)", False), ("Control.SetVisible(7000)", False)]


@pytest.mark.parametrize("wanted", [WAVEFORM, ""])
def test_the_page_takes_the_chosen_one_once_the_sheet_has_gone(screen, monkeypatch, wanted):
    area, kodi = screen
    picked(area, monkeypatch, f"visual:{wanted}")
    assert kodi["done"] == [CLOSED, *drawn(wanted)]


def test_the_one_that_runs_is_not_started_anew(screen, monkeypatch):
    area, kodi = screen
    picked(area, monkeypatch, f"visual:{SPECTRUM}")
    assert kodi["done"] == [CLOSED]


ASKED = [CLOSED, "sheet_gone", (f"InstallAddon({GOOM})", False)]
SOON, QUESTION, PROGRESS = [set()] * 20, [{DIALOG}] * 2000, [{DIALOG}] * 100


@pytest.mark.parametrize("before", ["", SPECTRUM, GOOM])
def test_a_new_one_is_installed_by_kodi_and_then_runs(screen, monkeypatch, before):
    """The setting may name it already: Kodi keeps the name of one that was removed. A builtin that is waited for keeps Python's lock, so while Kodi asks the
    helper would hear nothing and Kodi could not end."""
    area, kodi = screen
    kodi["value"] = before
    kodi["time"] = [*SOON, *QUESTION, *SOON, *PROGRESS, {DIALOG, INSTALLED}, {DIALOG, INSTALLED}, {INSTALLED}]
    picked(area, monkeypatch, f"visual_get:{GOOM}")
    assert kodi["done"] == [*ASKED, *drawn(GOOM)]


@pytest.mark.parametrize("time", [[*SOON, *QUESTION, set()], [*SOON, *QUESTION, *SOON, *PROGRESS, set()], [*SOON, {END}], [*SOON, *PROGRESS, {DIALOG, END}]],
                         ids=["said no", "failed", "Kodi ends before it asks", "Kodi ends while it asks"])
def test_without_a_yes_or_when_it_fails_or_kodi_ends_nothing_changes(screen, monkeypatch, time):
    area, kodi = screen
    kodi["time"] = time
    picked(area, monkeypatch, f"visual_get:{GOOM}")
    assert kodi["done"] == ASKED


@pytest.mark.parametrize("held, kind, asked, choices", [
    (HELD, "now", [True], ["folder", "info", "open:visual", "open:sleep", "beside"]), ([], "now", [True, False], ["folder", "info", "open:visual", "open:sleep", "beside"]),
    (HELD, "visual", [True, False], ["visual:", f"visual:{SPECTRUM}", f"visual:{WAVEFORM}", "visual_settings", "open:visual_more"]),
    (HELD, "visual_more", [True, False], [f"visual_get:{one}" for one, _ in MORE])])
def test_the_pages_open_and_the_menu_asks_what_can_be_had_only_without_an_installed_one(screen, monkeypatch, held, kind, asked, choices):
    area, kodi = screen
    kodi["held"], kodi["time"] = held, [{"Player.HasMedia"}]
    picked(area, monkeypatch, f"open:{kind}")
    assert kodi["done"] == [choices] and kodi["asked"] == asked


def test_the_settings_of_the_one_that_runs_open(screen, monkeypatch):
    area, kodi = screen
    picked(area, monkeypatch, "visual_settings")
    assert kodi["done"] == [CLOSED, "sheet_gone", ("Addon.Default.OpenSettings(xbmc.player.musicviz)", False)]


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
