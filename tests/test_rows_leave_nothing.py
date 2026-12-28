"""A list written anew shows nothing of the list before it, whatever the rows of either have."""
import re
from types import SimpleNamespace

import pytest


@pytest.fixture
def lists(area, monkeypatch):
    """The sheet "Add to" with these playlists and collections."""
    module = area.module
    area.cards = [{"name": "Rainy days", "file": "rainy.m3u", "smart": "", "subtitle": "3 items"}, {"name": "New", "file": "new.xsp", "smart": "1", "subtitle": "Smart"}]
    area.sets = []
    monkeypatch.setattr(module, "playlist_cards", lambda: area.cards)
    monkeypatch.setattr(module.kodi, "call", lambda method, params: {"sets": [{"title": title} for title in area.sets]})
    monkeypatch.setitem(module.ADDING, "target", "")
    return area


def held(area, name):
    return {key: value for key, value in area.props.items() if re.match(rf"{name}\.\d", key) and value}


def test_a_row_of_a_playlist_has_its_stamp_only_while_all_of_it_belongs_to_it(area, monkeypatch):
    module, window, moments, times = area.module, area.module.kodi.home(), [], iter((1.5, 2.5))
    area.props["pl.file"] = "a.m3u"
    monkeypatch.setattr(module, "playlist_items", lambda path, music: [{"title": f"{area.word} {number}", "file": f"/{area.word}/{number}.mkv"} for number in range(3)])
    monkeypatch.setattr(module.time, "time", lambda: next(times))
    monkeypatch.setattr(module, "PLAYLIST_ROWS", 2)

    def put(name, value):
        window.setProperty(name, value)
        moments.append(held(area, "pl"))
    monkeypatch.setattr(module.kodi, "home", lambda: SimpleNamespace(getProperty=window.getProperty, setProperty=put, clearProperty=window.clearProperty))
    whole = {}
    for area.word, area.props["pl.page"], stamp, steps in (("Film", "1", "1.5", {"pl.2.turn": "2"}), ("Song", "2", "2.5", {"pl.0.turn": "1"})):
        module.playlist_read_rows()
        whole[stamp] = held(area, "pl")
        assert whole[stamp]["pl.1.stamp"] == stamp and steps.items() <= whole[stamp].items()
    for moment in moments:
        for at in range(3):
            def row(properties, at=at):
                return {name: value for name, value in properties.items() if name.startswith(f"pl.{at}.")}
            assert f"pl.{at}.stamp" not in moment or row(moment) == row(whole[moment[f"pl.{at}.stamp"]])


@pytest.mark.parametrize("sets", [[], ["Harbour films"]])
def test_the_collections_show_no_playlist(lists, sets):
    lists.module.show_pick("playlist")
    assert len(held(lists, "pick")) == 5
    lists.sets = sets
    lists.module.show_pick("collection")
    assert held(lists, "pick") == ({"pick.0.label": sets[0], "pick.0.name": sets[0]} if sets else {})


def test_the_playlists_show_no_collection(lists):
    lists.sets = ["One", "Two", "Three"]
    lists.module.show_pick("collection")
    lists.cards = lists.cards[:1]
    lists.module.show_pick("playlist")
    assert held(lists, "pick") == {"pick.0.label": "Rainy days  \u00b7  3 items", "pick.0.file": "rainy.m3u"}


def test_an_empty_list_after_a_full_one_keeps_nothing(area, monkeypatch):
    module = area.module
    monkeypatch.setattr(module, "current_library", lambda: "movies")
    monkeypatch.setattr(module, "tree_state", lambda name: {"expanded": set(), "children": area.children, "loading": set(), "page": 1})
    for write, name, full, empty in (
        (lambda: module.write_tree("movies"), "tree", {module.VIDEO_ROOT: [{"label": "Films", "file": "/films/", "filetype": "directory"}]}, {}),
        (lambda: module.describe_cast({"cast": area.children}, module.put), "cast", [{"name": "Someone", "role": "Captain", "thumbnail": "face.jpg"}], []),
    ):
        area.children = full
        write()
        assert held(area, name)
        area.children = empty
        write()
        assert not held(area, name)
