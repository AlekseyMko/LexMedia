"""The second layout of Now playing: the queue stands beside the cover."""
import re

import pytest
from kodi_walk import Walk
from lexmedia import music
from test_kodi_skin_queue_edits import music_area  # noqa: F401
from test_page_header import control

FILE = "MyPlaylist.xml"
SAY = music.texts("en")
SONG = ("Player.HasMedia", "Player.HasAudio", "Integer.IsGreater(Player.Duration(secs),0)")
QUEUED = ("Integer.IsGreater(Playlist.Length(music),0)",)
MIXED = "Playlist.IsRandom(music)"


# the state of the queue in words

@pytest.mark.parametrize("facts, said", [((), ""), (QUEUED, ", $LOCALIZE[31414]"), ((*QUEUED, MIXED), ", $LOCALIZE[31415]")])
def test_the_queue_says_whether_it_is_shuffled(skin_built, facts, said):
    walk = Walk(skin_built, FILE, facts=facts)
    assert walk.variable("LM_QueueOrder") == said
    counts = [one.findtext("label") for one in control(walk.root, 7100).iter("control") if "LM_QueueCount" in (one.findtext("label") or "")]
    assert counts and set(counts) == {"$VAR[LM_QueueCount]$VAR[LM_QueueOrder]"}


# the row in the menu

@pytest.mark.parametrize("on", [False, True])
@pytest.mark.parametrize("station", ["", "X"])
def test_the_menu_ends_with_the_layout_and_a_tick(station, on):
    rows = music.sheet("now", SAY, station=station, beside=("Queue beside the cover", on))[1]
    assert (rows[-1]["label"], rows[-1]["choice"], rows[-1]["chosen"]) == ("Queue beside the cover", "beside", on) and rows[-2]["choice"] == "open:sleep"


def test_with_nothing_playing_the_layout_stands_alone():
    assert [row["choice"] for row in music.sheet("now", SAY, beside=("Queue beside the cover", False), idle=True)[1]] == ["beside"]


@pytest.fixture
def menu(music_area, monkeypatch):
    """What the helper does while these conditions hold."""
    area, _ = music_area
    kodi = {"facts": set(), "labels": {}, "done": [], "told": {}}
    monkeypatch.setattr(area, "label", lambda name: kodi["labels"].get(name, ""))
    monkeypatch.setattr(area, "tell", lambda **told: kodi["told"].update(told))
    monkeypatch.setattr(area, "visualisations", lambda *_: None)
    monkeypatch.setattr(area, "current_station", lambda: "")
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition in kodi["facts"])
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, wait=False: kodi["done"].append(command))
    monkeypatch.setattr(area.xbmc, "getLocalizedString", lambda number: {31939: "Queue beside the cover"}[number], raising=False)
    monkeypatch.setattr(area.kodi, "sheet_gone", lambda: kodi["done"].append("sheet_gone") or True)
    monkeypatch.setattr(area.kodi, "show_sheet", lambda window, name, rows, **how: kodi["done"].append(([row["choice"] for row in rows], how)), raising=False)
    return area, kodi


@pytest.mark.parametrize("facts, rows, title", [
    ({"Player.HasMedia"}, ["folder", "info", "open:sleep", "beside"], "This song"), (set(), ["beside"], "The last one")])
def test_the_menu_opens_on_its_first_row_whatever_is_ticked(menu, facts, rows, title):
    area, kodi = menu
    kodi["facts"] = facts | {"Skin.HasSetting(queue_beside)"}
    kodi["labels"] = {"MusicPlayer.Title": "This song" if facts else "", "Window(home).Property(lm.last.title)": "The last one"}
    area.open_sheet("now")
    (choices, how), = kodi["done"]
    assert choices == rows and how["place"] == 0 and kodi["told"]["sheet_title"] == title


def test_the_row_loads_the_screen_anew_with_the_focus_on_the_dots(menu):
    """The window of the queue does not take its own place: 1150 does, and gives it back."""
    area, kodi = menu
    kodi["labels"] = {f"Container({area.SHEET_LIST}).ListItem.Property(choice)": "beside"}
    area.pick()
    assert kodi["done"] == ["Dialog.Close(1152)", "sheet_gone", "Skin.ToggleSetting(queue_beside)", "ReplaceWindow(1150)"] and kodi["told"] == {"now_dots": "1"}


def test_the_screen_comes_back_on_the_dots_once(skin_built):
    root = Walk(skin_built, FILE).root
    marked = "!String.IsEmpty(Window(home).Property(lm.now.dots))"
    ways = [(way.get("condition"), way.text) for way in root.findall("onload")]
    assert ways.index((marked, "SetFocus(709)")) < ways.index((None, "ClearProperty(lm.now.dots,home)"))
