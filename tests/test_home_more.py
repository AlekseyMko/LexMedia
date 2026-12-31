"""See all at the end of a row of Home: a row of several libraries asks which of them to open, or its titles would be missing behind it."""
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"


@pytest.fixture
def more(monkeypatch):
    """`more(row, own, hidden)`: what the helper does for See all of this row. own: the kinds of the own libraries, which stand with the built-in one of their kind."""
    monkeypatch.syspath_prepend(str(LIB))
    for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
        monkeypatch.delitem(sys.modules, name)
    for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
        monkeypatch.setitem(sys.modules, name, Mock())
    sys.modules["xbmcgui"].WindowXMLDialog = object
    from lexmedia import area_library as area

    def ask(row, own=(), hidden=()):
        state, done = area.libraries.sound({}), []
        for number, kind in enumerate(own, 1):
            state = area.libraries.add(kind, "tags", [f"Tag {number}"], state)
        for name in hidden:
            state = area.libraries.set_hidden(name, state, True)
        films, shows = (["movies"], ["shows"])
        for slot, one in state["own"].items():
            (films if one["kind"] == "movies" else shows).append(slot)
        said = {"Skin.String(home_place_1)": "_".join(films), "Skin.String(home_place_2)": "_".join(shows), **{f"Skin.String(kind_{slot})": one["kind"] for slot, one in state["own"].items()}}
        monkeypatch.setattr(area.library_list, "now", lambda: (state, {}))
        monkeypatch.setattr(area.library_list, "called", lambda name, _: area.libraries.name_of(name, state) if name in state["own"] else name.title(), raising=False)
        monkeypatch.setattr(area.kodi, "skin_strings", lambda names: {f"Skin.String({name})": said.get(f"Skin.String({name})", "") for name in names}, raising=False)
        monkeypatch.setattr(area, "open_library", done.append)
        monkeypatch.setattr(area.kodi, "show_sheet", lambda window, name, rows, **_: done.append([(one["label"], one["glyph"], one["choice"]) for one in rows]), raising=False)
        area.home_more(str(row))
        return done
    return ask


def test_a_row_of_one_library_opens_it(more):
    assert more(102) == ["movies"] and more(103) == ["shows"]
    assert more(102, own=["movies"], hidden=["own1"]) == ["movies"] and more(102, own=["movies"], hidden=["movies"]) == ["own1"]


def test_a_row_whose_libraries_have_just_gone_does_nothing(more):
    assert more(102, hidden=["movies"]) == []


def test_a_library_opens_once_the_sheet_is_gone(more):
    """Kodi gives the first focus of a window to a sheet that still fades."""
    from lexmedia import area_library as area
    area.kodi.sheet_gone, area.kodi.open_window = Mock(), Mock(side_effect=lambda _: area.kodi.sheet_gone.assert_called_once())
    area.open_library("own1")
    assert area.kodi.open_window.called


@pytest.mark.parametrize("row, own, asked", [
    (102, ["movies"], [("Movies", "Movie", "movies"), ("Tag 1", "Movie", "own1")]),
    (102, ["movies", "shows", "movies"], [("Movies", "Movie", "movies"), ("Tag 1", "Movie", "own1"), ("Tag 3", "Movie", "own3")]),
    (103, ["movies", "shows"], [("Shows", "Tv", "shows"), ("Tag 2", "Tv", "own2")])])
def test_a_row_of_several_asks_which_one(more, row, own, asked):
    assert more(row, own) == [[(name, icon, f"run:NotifyAll(script.lexmedia,library|{library})") for name, icon, library in asked]]


def test_the_card_asks_the_helper(skin_built):
    from kodi_walk import Walk
    walk = Walk(skin_built, "Home.xml")
    ways = {way.text for one in walk.root.iter("control") for way in one.findall("onclick") if way.get("condition") == "String.IsEqual(ListItem.Property(node.type),target_folder)"}
    assert {"NotifyAll(script.lexmedia,home_more|102)", "NotifyAll(script.lexmedia,home_more|103)"} <= ways
