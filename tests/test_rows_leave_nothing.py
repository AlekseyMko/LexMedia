"""A list written anew shows nothing of the list before it, whatever the rows of either have."""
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
    return {key: value for key, value in area.props.items() if key.startswith(f"{name}.") and key != "pick.title" and value}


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
    monkeypatch.setattr(module.kodi, "home", lambda: SimpleNamespace(setProperty=lambda *_: None))
    monkeypatch.setattr(module, "current_library", lambda: "movies")
    monkeypatch.setattr(module, "tree_state", lambda name: {"expanded": set(), "children": area.children, "loading": set()})
    for write, name, full, empty in (
        (lambda: module.write_tree("movies"), "tree", {module.VIDEO_ROOT: [{"label": "Films", "file": "/films/", "filetype": "directory"}]}, {}),
        (lambda: module.describe_cast({"cast": area.children}, module.put), "cast", [{"name": "Someone", "role": "Captain", "thumbnail": "face.jpg"}], []),
    ):
        area.children = full
        write()
        assert held(area, name)
        area.children = empty
        write()
        assert set(held(area, name)) <= {"tree.library"}, name
