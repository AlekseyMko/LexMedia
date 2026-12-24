"""What a weak box is spared: calls of Kodi that ask for what is known already or write what is empty already."""
import sys
from collections import Counter
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from test_home_refresh import home, music_area  # noqa: F401


@pytest.fixture
def written(area, monkeypatch):
    """How many properties of Home a list writes, by its name."""
    window, count = area.module.kodi.home(), Counter()

    def put(name, value):
        count[name.split(".")[1]] += 1
        window.setProperty(name, value)

    monkeypatch.setattr(area.module.kodi, "home", lambda: SimpleNamespace(getProperty=window.getProperty, setProperty=put, clearProperty=window.clearProperty))
    monkeypatch.setattr(area.module, "put", lambda name, value: put(f"lm.{name}", value or ""))
    return count


def test_a_short_list_writes_only_its_own_rows_and_clears_the_rows_before_it(area, monkeypatch, written):
    module = area.module
    items = [{"title": f"Film {number}", "file": f"/films/{number}.mkv"} for number in range(9)]
    monkeypatch.setattr(module, "playlist_items", lambda path, music: items[:area.length])
    area.props["pl.file"] = "a.m3u"
    fields = 8
    for area.length, rows in ((9, 9), (1, 9), (1, 1)):
        written.clear()
        module.playlist_read_rows()
        assert written["pl"] <= rows * fields + 4
        assert [area.props.get(f"pl.{row}.name", "") for row in range(3)] == ["Film 0", *(["Film 1", "Film 2"] if area.length > 1 else ["", ""])]


def test_the_folder_view_writes_only_its_own_rows(area, monkeypatch, written):
    module = area.module
    monkeypatch.setattr(module, "TREES", {})
    module.tree_state("movies")["children"] = {module.VIDEO_ROOT: [{"label": "Films", "file": "/films/", "filetype": "directory"}]}
    module.write_tree("movies")
    assert area.props["tree.0.name"] == "Films" and written["tree"] <= len(module.TREE_FIELDS) + 3


@pytest.mark.parametrize("what, counted", [("", True), ("scanned", True), ("list", True), ("marks", False)])
def test_titles_are_counted_unless_only_marks_have_changed(home, monkeypatch, what, counted):  # noqa: F811
    asked = []
    monkeypatch.setattr(home.area, "tell_titles", lambda: asked.append(what))
    home.area.refresh(what)
    assert asked == ([what] if counted else []) and "row continue" in home.log
    assert ("row albums" in home.log) == (what not in ("list", "marks"))


def test_a_watched_mark_counts_no_titles_and_the_editor_does(area, monkeypatch):
    module, asked = area.module, []
    monkeypatch.setattr(module.area_home, "refresh", asked.append)
    monkeypatch.setattr(module, "page_is_open", lambda: False)
    module.changed()
    module.changed(titles=True)
    assert asked == ["marks", "list"]


def test_clear_queue_asks_kodi_once_for_many_songs(music_area, monkeypatch):  # noqa: F811
    area, player = music_area
    asked = []

    def call_each(method, many):
        asked.append(method)
        return [player.call(method, params) for params in many]

    monkeypatch.setattr(area.kodi, "call_each", call_each, raising=False)
    current = player.files[player.at]
    player.calls.clear()
    area.queue_clear()
    assert player.files[-1] == current and asked == ["Playlist.Remove"]


def test_the_letters_are_written_once_for_the_same_articles(monkeypatch):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_shared
    put, articles = {}, ["The "]
    monkeypatch.setattr(area_shared, "LETTERED", None)
    monkeypatch.setattr(area_shared, "xbmc", Mock(getCondVisibility=lambda _: True))
    monkeypatch.setattr(area_shared, "xbmcvfs", Mock(exists=lambda path: path.endswith("addon.xml"), File=lambda path: Mock(read=lambda: "")))
    monkeypatch.setattr(area_shared.kodi, "call", lambda method, params: {"value": "resource.language.en_gb", "addon": {"path": "/kodi"}})
    monkeypatch.setattr(area_shared.letters, "articles", lambda text: tuple(articles))
    monkeypatch.setattr(area_shared.kodi, "home", lambda: SimpleNamespace(setProperty=put.__setitem__, getProperty=lambda name: put.get(name, "")))

    def written_now():
        before = dict(put)
        put.update(dict.fromkeys((name for name in put if name != "lm.letter.#"), "old"))
        area_shared.library_letters()
        return put["lm.letter.A"] != "old" and put != before | {"lm.letter.A": "old"}

    area_shared.library_letters()
    assert not written_now()
    articles.append("A ")
    assert written_now()
    put.clear()
    area_shared.library_letters()
    assert put["lm.letter.A"], "another profile or a new start of Kodi"


def test_a_title_that_fits_on_one_line_is_not_wrapped(area, monkeypatch):
    module, wrapped = area.module, []
    lines = module.wrap.lines
    monkeypatch.setattr(module.wrap, "lines", lambda face, text, *more: wrapped.append(text) or lines(face, text, *more))
    films = [{"title": title, "file": f"/films/{title}.mkv"} for title in ("Mill", "The Long Way Down to the Mill")]
    monkeypatch.setattr(module.kodi, "call", lambda method, params: {"movies": films} if method.endswith("Movies") else {})
    module.two_lines()
    assert set(wrapped) == {"The Long Way Down to the Mill"} and area.props["two.rail"] == "The Long Way Down to the Mill.mkv"


@pytest.mark.parametrize("shuffled, asks", [(True, 0), (False, 1)])
def test_seasons_and_episodes_are_asked_for_only_when_a_folder_plays_in_order(area, monkeypatch, shuffled, asks):
    module, asked = area.module, []
    episodes = [{"file": f"/tv/{number}.mkv", "tvshowid": 1, "showtitle": "Harbour", "season": 1, "episode": number} for number in (2, 1)]
    monkeypatch.setattr(module, "current_library", lambda: "shows")
    monkeypatch.setattr(module, "TREES", {})
    monkeypatch.setattr(module.kodi, "call", lambda method, params: asked.append(params.get("properties", [])) or ({"episodes": episodes} if method.endswith("GetEpisodes") else {}))
    monkeypatch.setattr(module, "start_playlist", lambda files, *_, **__: asked.append(files))
    module.show_tree()
    assert not any("season" in properties for properties in asked)
    asked.clear()
    module.play_folder("/tv/", shuffled)
    assert sum("season" in one for one in asked) == asks
    assert sorted(asked[-1]) == ["/tv/1.mkv", "/tv/2.mkv"] and (shuffled or asked[-1] == ["/tv/1.mkv", "/tv/2.mkv"])
