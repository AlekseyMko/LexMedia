import importlib
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
sys.path.insert(0, str(LIB))


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_fresh_sidebar_search_focuses_input_without_overriding_detail_return(canvas):
    from builder.assemble import names
    from builder.template import fill

    template = LIB.parents[2] / "src/areas/library/windows/Custom_1107_SearchDialog.xml"
    root = ET.fromstring(fill(template.read_text(), names(canvas), canvas))
    assert root.findtext("defaultcontrol[@always='true']") == "2"
    actions = root.findall("onload")
    restore = next(node for node in actions if node.text == "SetFocus($INFO[Window(home).Property(lm.search.focus)])")
    assert "!String.IsEmpty(Window(home).Property(lm.return))" in restore.get("condition")
    assert actions.index(restore) < [node.text for node in actions].index("ClearProperty(lm.return,home)")
    for row in (1000, 1001, 1047):
        clicks = root.findall(f".//control[@id='{row}']/onclick")
        assert clicks[0].text == f"SetProperty(lm.search.focus,{row},home)"
        assert clicks[1].text == f"LexMedia(result,{row - 1000})"


@pytest.fixture
def area(monkeypatch):
    for name in ("xbmc", "xbmcgui", "xbmcvfs"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    module = importlib.import_module("lexmedia.area_library")
    monkeypatch.setattr(module.library_folders, "load", lambda: {})
    hidden = set()
    props, calls, builtins = {}, [], []
    field = ["cat"]
    cast = lambda name: [{"name": f"Cat {name}", "thumbnail": ""}, {"name": "Cat Shared", "thumbnail": ""}]
    movies = [{"movieid": 1, "title": "Cat movie", "file": "/media/films/Cat.mkv", "tag": [], "cast": cast("Movie"), "art": {}},
              {"movieid": 2, "title": "Cat cartoon", "file": "/media/films/Another Cat.mkv", "tag": ["Cartoons"], "cast": cast("Cartoon"), "art": {}}]
    shows = [{"tvshowid": 3, "title": "Cat show", "cast": cast("Show"), "art": {}}]
    episodes = [{"episodeid": 4, "title": "Cat episode", "showtitle": "Cat show", "season": 1, "episode": 1,
                 "file": "/fixtures/Video/TV Shows/Cat/S1E1.mkv", "art": {}}]
    stations = [{"channelid": 5, "label": "Cat FM"}]
    data = {"VideoLibrary.GetMovies": ("movies", movies), "VideoLibrary.GetTVShows": ("tvshows", shows),
            "VideoLibrary.GetEpisodes": ("episodes", episodes), "PVR.GetChannels": ("channels", stations),
            "Settings.GetSettingValue": ("value", False)}

    def call(method, params):
        calls.append(method)
        key, value = data[method]
        return {key: value}

    def music_files(query, roots, access):
        assert roots == ("/media/music/",)
        calls.append("music")
        return [{"title": "Cat album", "folder": "/fixtures/Music/Cat"}], [{"title": "Cat song", "artist": "", "folder": "", "file": "/fixtures/Music/Cat/song.mp3"}]

    monkeypatch.setattr(module, "flag", hidden.__contains__)
    monkeypatch.setattr(module, "place", lambda key: props.get(key, ""))
    monkeypatch.setattr(module, "put", lambda key, value: props.__setitem__(key, value or ""))
    monkeypatch.setattr(module, "typed_text", lambda: field[0])
    monkeypatch.setattr(module.kodi, "call", call)
    monkeypatch.setattr(module.kodi, "spoken", lambda: "en")
    monkeypatch.setattr(module.search, "music_files", music_files)
    from lexmedia import area_music
    monkeypatch.setattr(area_music, "music_roots", lambda: ("/media/music/",))
    monkeypatch.setattr(area_music, "local_music_access", lambda *args: module.music.LocalAccess(("/media/music/",), lambda: True))
    monkeypatch.setattr(area_music, "local_music_scan_key", lambda: "fixture-access")
    monkeypatch.setattr(area_music, "tagged_songs", lambda options: [])
    monkeypatch.setattr(module.music, "contents", lambda *args: ([], []))
    monkeypatch.setattr(module.music, "cover", lambda *args: "")
    monkeypatch.setattr(module.music, "embedded", lambda *args: "")
    monkeypatch.setattr(module.wrap, "faces", lambda: {"Regular": module.wrap.Face({})})
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: condition == "Window.IsActive(1107)", raising=False)
    monkeypatch.setattr(module.xbmc, "executebuiltin", builtins.append, raising=False)
    monkeypatch.setattr(module, "skin_string", lambda name: "")
    monkeypatch.setattr(module, "SEARCH_CACHE", (None, {}))
    return SimpleNamespace(module=module, hidden=hidden, props=props, calls=calls, field=field, builtins=builtins, episodes=episodes)


@pytest.fixture
def menu(area, monkeypatch):
    """The item menu over the results: Kodi looks controls up in the dialog on top, so the search field reads as empty."""
    opened = {"System.HasVisibleModalDialog"}
    monkeypatch.setattr(area.module.xbmc, "getCondVisibility", lambda condition: condition == "Window.IsActive(1107)" or condition in opened)
    monkeypatch.setattr(area.module, "typed_text", lambda: "" if opened else area.field[0])
    return opened


def test_the_results_stay_under_the_item_menu(area, menu):
    menu.clear()
    area.module.find()
    shown = dict(area.props)
    assert shown["q.done"] == "cat" and shown["r.0.name"]
    menu.add("System.HasVisibleModalDialog")
    area.module.find()
    assert area.props == shown


def test_a_dialog_over_the_search_stops_its_timer_and_does_not_start_it():
    timers = ET.parse(LIB.parents[2] / "src/areas/library/timers.xml").getroot()
    timer = next(node for node in timers if node.findtext("name") == "lm_search")
    assert "!System.HasVisibleModalDialog" in timer.findtext("start").split(" + ")
    assert "System.HasVisibleModalDialog" in timer.findtext("stop").split(" | ")


def test_hidden_results_and_people_are_excluded(area):
    area.hidden.update({"hide_movies", "hide_series", "hide_music", "hide_radio"})
    found = area.module.found_for("cat")
    assert [item["movieid"] for item in found["movies"]] == [2]
    assert [item["name"] for item in found["people"]] == ["Cat Cartoon", "Cat Shared"]
    assert next(item for item in found["people"] if item["name"] == "Cat Shared")["films"] == 1
    assert area.module.search.present(found) == ["movies", "people"]
    assert area.calls == ["VideoLibrary.GetMovies"]


def test_hide_cartoons_does_not_hide_movies(area):
    area.hidden.add("hide_cartoons")
    found = area.module.found_for("cat")
    assert [item["movieid"] for item in found["movies"]] == [1]
    assert "Cat Cartoon" not in [item["name"] for item in found["people"]]


def test_search_uses_configured_categories_and_invalidates_cached_results(area, monkeypatch):
    module = area.module
    selections = {"movies": ["/media/films"], "cartoons": ["/media/cartoons"]}
    monkeypatch.setattr(module.library_folders, "load", lambda: selections)
    area.hidden.update({"hide_music", "hide_radio", "hide_series"})
    original_key = module.search_key("cat")
    found = module.found_for("cat")
    assert [item["movieid"] for item in found["movies"]] == [1, 2]
    assert all(module.result_row("movies", item, module.titles.texts("en"))[-1] == "Movies" for item in found["movies"])
    selections["movies"] = ["/other"]
    assert module.search_key("cat") != original_key
    found = module.found_for("cat")
    assert not found["movies"] and not found["people"]


def test_series_folder_view_uses_episodes_of_selected_shows(area, monkeypatch):
    module = area.module
    selections = {"shows": ["/selected"]}
    monkeypatch.setattr(module.library_folders, "load", lambda: selections)

    def call(method, params):
        if method == "VideoLibrary.GetTVShows":
            assert params["filter"] == {"field": "path", "operator": "startswith", "value": "/selected/"}
            return {"tvshows": [{"tvshowid": 12}]}
        return {"episodes": [{"file": "/selected/one.mkv", "tvshowid": 12},
                             {"file": "/other/shared.mkv", "tvshowid": 12},
                             {"file": "/other/one.mkv", "tvshowid": 13}]}

    monkeypatch.setattr(module.kodi, "call", call)
    assert module.source_paths("shows") == {"/selected/one.mkv"}


def test_search_uses_episodes_from_selected_shows(area, monkeypatch):
    module = area.module
    selections = {"shows": ["/selected"]}
    monkeypatch.setattr(module.library_folders, "load", lambda: selections)
    area.hidden.update({"hide_movies", "hide_cartoons", "hide_music", "hide_radio"})

    def call(method, params):
        if method == "VideoLibrary.GetTVShows":
            assert params["filter"] == {"field": "path", "operator": "startswith", "value": "/selected/"}
            return {"tvshows": [{"tvshowid": 12, "title": "Cat show", "cast": [], "art": {}}]}
        return {"episodes": [{**area.episodes[0], "tvshowid": 12, "file": "/selected/episode.mkv"},
                             {**area.episodes[0], "tvshowid": 12, "episodeid": 6, "file": "/other/shared.mkv"},
                             {**area.episodes[0], "tvshowid": 13, "episodeid": 5}]}

    monkeypatch.setattr(module.kodi, "call", call)
    found = module.found_for("cat")
    assert [item["tvshowid"] for item in found["shows"]] == [12]
    assert [item["episodeid"] for item in found["episodes"]] == [4]


def test_genres_are_read_from_selected_library_folders(area, monkeypatch):
    module = area.module
    monkeypatch.setattr(module.library_folders, "load", lambda: {"movies": ["/selected"]})
    monkeypatch.setattr(module, "current_library", lambda: "movies")
    rows = []

    def call(method, params):
        assert method == "VideoLibrary.GetMovies"
        assert params["filter"] == {"field": "path", "operator": "startswith", "value": "/selected/"}
        return {"movies": [{"genre": ["Comedy"], "art": {}}]}

    monkeypatch.setattr(module.kodi, "call", call)
    monkeypatch.setattr(module, "put_rows", lambda name, items, count: rows.extend(items))
    module.genres()
    assert [row["name"] for row in rows] == ["Comedy"]


def test_search_without_consent_uses_indexed_metadata(area, monkeypatch):
    module = area.module
    from lexmedia import area_music
    monkeypatch.setattr(area_music, "local_music_access", lambda *args: module.music.NO_ACCESS)
    monkeypatch.setattr(area_music, "local_music_scan_key", lambda: "")
    monkeypatch.setattr(module.search, "music_files", lambda *args: pytest.fail("direct scan without consent"))
    monkeypatch.setattr(area_music, "tagged_songs", lambda options: [{"albumid": 7, "album": "Cat album", "title": "Cat song", "artist": ["Artist"], "file": "smb://nas/music/track.mp3"}])
    found = module.found_for("cat")
    assert found["albums"][0]["title"] == "Cat album"
    assert found["albums"][0]["path"].startswith(area_music.tag_music.SONGS)
    assert found["songs"][0]["file"] == "smb://nas/music/track.mp3"


def test_search_episode_keeps_the_id_and_uses_details_preference(area, monkeypatch):
    module = area.module
    row = module.result_row("episodes", area.episodes[0], module.titles.texts("en"))
    area.props.update({"r.0.kind": row[6], "r.0.ident": str(row[7])})
    assert row[6:8] == ("episode", 4)
    opened = []
    monkeypatch.setattr(module, "open_page", lambda kind, ident: opened.append((kind, int(ident))))
    monkeypatch.setattr(module, "play_title", lambda kind, ident, resume: opened.append((kind, ident, resume)))
    monkeypatch.setattr(module, "skin_string", lambda name: "details" if name == "episode_details" else "")
    module.result("0")
    assert opened == [("episode", 4)]
    monkeypatch.setattr(module, "skin_string", lambda name: "")
    module.result("0")
    assert opened[-1] == ("episode", 4, True)


def test_search_episode_reaches_the_episode_menu(area, monkeypatch):
    module = area.module
    row = module.result_row("episodes", area.episodes[0], module.titles.texts("en"))
    area.props.update({"r.0.kind": row[6], "r.0.ident": str(row[7])})
    requested = []
    monkeypatch.setattr(module.xbmc, "getInfoLabel", lambda condition: "1000", raising=False)
    monkeypatch.setattr(module, "details", lambda kind, ident: requested.append((kind, ident)) or area.episodes[0])
    monkeypatch.setattr(module.xbmcgui, "Dialog", lambda: SimpleNamespace(contextmenu=lambda options: -1), raising=False)
    module.menu_command()
    assert requested == [("episode", 4)]


def test_category_changes_reuse_results(area):
    area.module.show_results("cat")
    before = area.calls.copy()
    area.module.only("episodes")
    assert area.calls == before
    assert area.props["r.0.name"] == "Cat episode"


def test_search_cache_never_keeps_more_than_a_category_can_display(area, monkeypatch):
    module = area.module
    hits = [{"label": f"Cat {n}", "channelid": n} for n in range(500)]
    monkeypatch.setattr(module, "found_for", lambda query: {"stations": hits})
    module.show_results("cat")
    module.only("stations")
    assert area.props[f"r.{module.search.ROWS - 1}.name"] == "Cat 47"
    assert len(module.SEARCH_CACHE[1]["stations"]) == module.search.ROWS


def test_search_does_not_publish_results_for_previous_text(area, monkeypatch):
    original = area.module.found_for

    def found_for(query):
        found = original(query)
        area.field[0] = "next"
        return found

    monkeypatch.setattr(area.module, "found_for", found_for)
    area.module.show_results("cat")
    assert not area.props.get("r.0.name")
    assert area.props.get("q.done") != "cat"


def test_search_waits_for_the_latest_text_after_an_in_flight_query(area, monkeypatch):
    module = area.module
    queries, sleeps = [], []

    def found_for(query):
        queries.append(query)
        if query == "cat":
            area.field[0] = "cater"
        return {}

    def sleep(milliseconds):
        sleeps.append(milliseconds)
        area.field[0] = "caterpillar"

    monkeypatch.setattr(module, "found_for", found_for)
    monkeypatch.setattr(module.xbmc, "sleep", sleep, raising=False)
    module.find()
    assert queries == ["cat", "caterpillar"]
    assert sleeps
    assert area.props["q.done"] == "caterpillar"


def test_search_reopens_with_updated_visibility(area):
    area.module.find()
    area.hidden.update({"hide_movies", "hide_cartoons", "hide_series", "hide_music", "hide_radio"})
    area.calls.clear()
    area.module.find()
    assert area.props["q.found"] == "none"
    assert not area.props["r.0.name"]
    assert not area.calls
