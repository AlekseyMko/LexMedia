import importlib
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from fake_kodi_library import FakeKodi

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


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_the_spinner_turns_while_nothing_is_found_yet_and_no_matches_waits_for_the_end(canvas):
    from builder.assemble import names
    from builder.template import fill

    template = LIB.parents[2] / "src/areas/library/windows/Custom_1107_SearchDialog.xml"
    root = ET.fromstring(fill(template.read_text(), names(canvas), canvas))
    spinner = next(control for control in root.iter("control") if "spinner" in control.findtext("texture", ""))
    typed = "!String.IsEmpty(Control.GetLabel(2).index(1))"
    assert spinner.findtext("visible") == f"{typed} + [!String.IsEqual(Control.GetLabel(2).index(1),Window(home).Property(lm.q.done)) | String.IsEqual(Window(home).Property(lm.q.found),wait)]"
    assert f"{typed} + String.IsEqual(Window(home).Property(lm.q.found),none)" in [node.text for node in root.iter("visible")]


@pytest.fixture
def area(monkeypatch, tmp_path):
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
    songs = [{"songid": 8, "title": "Cat song", "artist": ["Cat Whiskerton"], "artistid": [6], "album": "Cat album", "albumid": 7, "thumbnail": "",
              "file": "/media/music/Cat.mp3"}]
    library = FakeKodi(movies, shows, episodes, stations, songs)

    def call(method, params):
        calls.append(method)
        return library.call(method, params)

    monkeypatch.setattr(module, "flag", hidden.__contains__)
    monkeypatch.setattr(module, "place", lambda key: props.get(key, ""))
    monkeypatch.setattr(module, "put", lambda key, value: props.__setitem__(key, value or ""))
    monkeypatch.setattr(module, "typed_text", lambda: field[0])
    monkeypatch.setattr(module.kodi, "call", call)
    monkeypatch.setattr(module.kodi, "call_each", lambda method, many: [module.kodi.call(method, params) for params in many])
    monkeypatch.setattr(module.kodi, "spoken", lambda: "en")
    monkeypatch.setattr(module.xbmcvfs, "translatePath", lambda path: str(tmp_path), raising=False)
    monkeypatch.setattr(module.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=lambda seconds: False), raising=False)
    monkeypatch.setattr(module.xbmc, "log", lambda *_: None, raising=False)
    monkeypatch.setattr(module.xbmc, "LOGWARNING", 2, raising=False)
    monkeypatch.setattr(module.xbmc, "sleep", lambda milliseconds: None, raising=False)
    from lexmedia import area_music
    monkeypatch.setattr(area_music, "music_scope", lambda: (("/media/music/",), ()))
    monkeypatch.setattr(module.wrap, "faces", lambda: {"Regular": module.wrap.Face({})})
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: condition == "Window.IsActive(1107)", raising=False)
    monkeypatch.setattr(module.xbmc, "executebuiltin", builtins.append, raising=False)
    monkeypatch.setattr(module, "skin_string", lambda name: "")
    monkeypatch.setattr(module, "SEARCH_CACHE", (None, {}))
    monkeypatch.setattr(module, "SEARCH_INDEX", {})
    monkeypatch.setattr(module, "SEARCH_DETAILS", {})
    monkeypatch.setattr(module, "NAMES_READY", False, raising=False)
    return SimpleNamespace(module=module, hidden=hidden, props=props, calls=calls, asked=library.asked, field=field, builtins=builtins, episodes=episodes,
                           library=library)


@pytest.fixture
def menu(area, monkeypatch):
    """The item menu over the results: Kodi looks controls up in the dialog on top, so the search field reads as empty."""
    opened = {"System.HasVisibleModalDialog"}
    monkeypatch.setattr(area.module.xbmc, "getCondVisibility", lambda condition: condition == "Window.IsActive(1107)" or condition in opened)
    monkeypatch.setattr(area.module, "typed_text", lambda: "" if "System.HasVisibleModalDialog" in opened else area.field[0])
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
    assert all(module.result_row("movies", module.described("movies", item),module.titles.texts("en"))[-1] == "Movies" for item in found["movies"])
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


def test_video_names_are_asked_once_while_the_search_is_open(area):
    module = area.module
    module.show_results("cat")
    area.field[0] = "ca"
    module.show_results("ca")
    index = [method for method in area.calls if method in ("VideoLibrary.GetMovies", "VideoLibrary.GetTVShows", "VideoLibrary.GetEpisodes", "PVR.GetChannels")]
    assert index == ["VideoLibrary.GetMovies", "VideoLibrary.GetTVShows", "VideoLibrary.GetEpisodes", "PVR.GetChannels"]
    assert dict(area.asked)["VideoLibrary.GetEpisodes"] == {"properties": ["title"]}
    area.calls.clear()
    area.field[0] = "cat"
    module.find("open")
    assert "VideoLibrary.GetEpisodes" in area.calls


def test_only_shown_rows_ask_for_their_details(area, monkeypatch):
    module = area.module
    area.episodes[:] = [{"episodeid": n, "title": f"Cat episode {n}", "showtitle": "Cat show", "season": 1, "episode": n, "art": {}} for n in range(20)]
    module.show_results("cat")
    assert area.calls.count("VideoLibrary.GetEpisodeDetails") == module.search.LIMIT["episodes"]
    assert dict(area.asked)["VideoLibrary.GetEpisodeDetails"]["properties"] == module.DETAILS["episodes"][3]
    module.only("episodes")
    assert area.calls.count("VideoLibrary.GetEpisodeDetails") == 20
    module.only("")
    assert area.calls.count("VideoLibrary.GetEpisodeDetails") == 20


def test_music_comes_from_the_library_filtered_by_kodi(area):
    module = area.module
    module.show_results("cat")
    assert module.search.present(module.SEARCH_CACHE[1]) == ["movies", "shows", "episodes", "artists", "albums", "songs", "people", "stations"]
    songs = dict(area.asked)["AudioLibrary.GetSongs"]
    assert songs["filter"] == {"or": [{"field": "title", "operator": "contains", "value": "cat"}]}
    assert songs["limits"] == {"start": 0, "end": module.search.MUSIC_ROWS}
    rows = {area.props[f"r.{n}.kind"]: (area.props[f"r.{n}.ident"], area.props[f"r.{n}.where"]) for n in range(module.search.ROWS) if area.props.get(f"r.{n}.kind")}
    assert rows["artist"][0] == module.tag_music.address("albums", artists=6, title="Cat Whiskerton")
    assert rows["album"] == (module.tag_music.address("tracks", albums=7, title="Cat album"), "Cat Whiskerton • Music")
    assert rows["song"] == ("8", "Cat Whiskerton • Cat album • Music")


def cat_song(songid, number, file):
    return {"songid": songid, "title": f"Cat {songid}", "artistid": [number], "artist": [f"Cat {number}"], "albumid": number, "album": f"Cat {number}",
            "file": file, "thumbnail": ""}


def test_music_in_sources_left_out_is_not_found(area, monkeypatch):
    """Kodi holds an artist against each source on its own, so number 6 with songs in two sources left out comes back; its songs do not."""
    module = area.module
    from lexmedia import area_music
    scope = (("/media/music/",), ("/media/books/", "/media/podcasts/"))
    monkeypatch.setattr(area_music, "music_scope", lambda: scope)
    rule = module.category_paths.scope_rule(scope)
    area.library.songs = [cat_song(61, 6, "/media/books/1.mp3"), cat_song(62, 6, "/media/podcasts/2.mp3"), cat_song(7, 7, "/media/music/7.mp3"),
                          cat_song(9, 9, "http://server/9.mp3")]
    area.hidden.update({"hide_movies", "hide_cartoons", "hide_series", "hide_radio"})
    results = module.found_for("cat")
    assert [item["artistid"] for item in results["artists"]] == [7, 9]
    assert [item["albumid"] for item in results["albums"]] == [7, 9]
    assert [item["songid"] for item in results["songs"]] == [7, 9]
    filtered = [params["filter"]["and"] for _, params in area.asked if "and" in params.get("filter", {})]
    assert [(scoped, named["or"][0]["field"]) for scoped, named in filtered] == [(rule, "artist"), (rule, "album"), (rule, "title")]


def test_music_in_hidden_folders_is_not_found(area, monkeypatch):
    """Number 6 has songs in a hidden folder only, 7 there and elsewhere, 8 is a radio recording and 9 a media server's song."""
    module = area.module
    area.library.songs = [cat_song(61, 6, "/media/music/.trash/1.mp3"), cat_song(71, 7, "/media/music/.trash/2.mp3"), cat_song(72, 7, "/media/music/2.mp3"),
                          cat_song(81, 8, "/media/music/Radio/Station/1.mp3"), cat_song(91, 9, "http://server/.cache/1.mp3")]
    area.hidden.update({"hide_movies", "hide_cartoons", "hide_series", "hide_radio"})
    results = module.found_for("cat")
    assert [item["artistid"] for item in results["artists"]] == [7, 8, 9]
    assert [item["albumid"] for item in results["albums"]] == [7, 8, 9]
    assert [item["songid"] for item in results["songs"]] == [72, 81, 91]


def test_search_starts_anew_when_the_music_folders_change(area, monkeypatch):
    from lexmedia import area_music
    area.module.show_results("cat")
    before = area.module.search_key("cat")
    monkeypatch.setattr(area_music, "music_scope", lambda: (("/media/music/",), ("/media/books/",)))
    assert area.module.search_key("cat") != before


def test_hidden_music_is_not_asked(area):
    area.hidden.add("hide_music")
    found = area.module.found_for("cat")
    assert not (found["artists"] or found["albums"] or found["songs"])
    assert not [method for method in area.calls if method.startswith("AudioLibrary.")]


def test_music_results_open_the_library_pages_or_play_the_song(area):
    module = area.module
    page = module.tag_music.address("albums", artists=6, title="Cat Whiskerton")
    area.props.update({"r.0.kind": "artist", "r.0.ident": page, "r.1.kind": "song", "r.1.ident": "8"})
    module.result("0")
    assert area.builtins[-1] == f'ActivateWindow(Music,"{page}",return)'
    module.result("1")
    assert area.asked[-1] == ("Player.Open", {"item": {"songid": 8}})


def test_text_typed_before_the_timer_stopped_is_searched(area, monkeypatch):
    """Kodi stops lm_search only when it sees the searched text. Text typed in between was left unsearched for good."""
    module = area.module
    queries, running = [], [True]

    def found_for(query):
        queries.append(query)
        return {}

    def sleep(milliseconds):
        if area.field[0] == "cat":
            area.field[0] = "cats"
        elif queries[-1] == "cats":
            running[0] = False

    def visible(condition):
        return condition == "Window.IsActive(1107)" or (condition == module.SEARCH_TIMER and running[0])

    monkeypatch.setattr(module, "found_for", found_for)
    monkeypatch.setattr(module.xbmc, "sleep", sleep, raising=False)
    monkeypatch.setattr(module.xbmc, "getCondVisibility", visible, raising=False)
    module.find()
    assert queries == ["cat", "cats"]
    assert area.props["q.done"] == "cats"


def test_a_removed_film_leaves_the_results_and_the_next_one_takes_its_place(area):
    """Kodi has no details for a film removed while the search is open."""
    module, films = area.module, area.library.video["Movie"]
    films[:] = [{**films[0], "movieid": number, "title": f"Cat {number:02}", "cast": []} for number in range(20)]
    module.show_results("cat")
    del films[3]
    area.field[0] = "cat "
    module.SEARCH_DETAILS.clear()
    module.find()
    assert area.props["q.done"] == "cat "
    names = [area.props[f"r.{row}.name"] for row in range(module.search.LIMIT["movies"])]
    assert names == [f"Cat {number:02}" for number in range(16) if number != 3]
    assert 3 not in [film["movieid"] for film in module.SEARCH_INDEX["movies"]]


def test_the_chip_of_a_kind_goes_with_its_last_item(area):
    module = area.module
    module.show_results("cat")
    module.only("shows")
    assert area.props["q.only"] == "shows"
    area.library.video["TVShow"].clear()
    module.SEARCH_DETAILS.clear()
    module.only("shows")
    assert area.props["q.only"] == "" and "shows" not in area.props["q.kinds"].split()
    assert area.props["r.0.name"] == "Cat movie"


def test_the_names_are_asked_anew_after_the_video_library_changed(area):
    module = area.module
    module.show_results("cat")
    area.library.video["Movie"].append({"movieid": 9, "title": "Cat news", "file": "/media/films/News.mkv", "tag": [], "cast": [], "art": {}})
    module.show_results("cat")
    assert 9 not in [film["movieid"] for film in module.SEARCH_CACHE[1]["movies"]]
    module.invalidate_trees()
    module.show_results("cat")
    assert 9 in [film["movieid"] for film in module.SEARCH_CACHE[1]["movies"]]


def test_an_empty_list_is_asked_again_only_when_search_is_opened_again(area):
    stations = area.library.stations.copy()
    area.library.stations.clear()
    area.module.show_results("cat")
    area.library.stations.extend(stations)
    area.module.show_results("cat")
    assert area.calls.count("PVR.GetChannels") == 1 and "stations" not in area.props["q.kinds"].split()
    area.props["q.done"] = ""
    area.module.find("open")
    assert "stations" in area.props["q.kinds"].split()


def test_a_watched_mark_does_not_read_all_names_again(area):
    """A scan announces an update for every film; the names are asked again when it ends."""
    module = area.module
    module.show_results("cat")
    area.library.video["Movie"][0]["plot"] = "Another plot"
    area.calls.clear()
    module.invalidate_trees(items=False)
    module.show_results("cat")
    assert area.props["r.0.plot"] == "Another plot"
    assert not {"VideoLibrary.GetMovies", "VideoLibrary.GetTVShows", "VideoLibrary.GetEpisodes"} & set(area.calls)
    module.invalidate_trees()
    module.show_results("cat")
    assert area.calls.count("VideoLibrary.GetMovies") == 1


def test_an_artist_without_songs_is_not_found(area):
    area.library.credited = [(60, "Cat Compilers", 7)]
    area.hidden.update({"hide_movies", "hide_cartoons", "hide_series", "hide_radio"})
    assert [item["artistid"] for item in area.module.found_for("cat")["artists"]] == [6]


@pytest.mark.parametrize("folder", ["/media/music/", "/media/music/.trash/"])
@pytest.mark.parametrize("typed", ["a", "Cat 77", "+"])
def test_a_search_without_the_names_file_asks_little_of_a_large_library(area, monkeypatch, typed, folder):
    """One question for each kind with a limit: every one of them reads the whole table on a slow box."""
    from lexmedia import area_music
    monkeypatch.setattr(area_music, "music_scope", lambda: (("/media/music/",), ("/media/books/",)))
    area.library.songs = [cat_song(number, number // 40, f"{folder}{number}.mp3") for number in range(40, 20000)]
    area.hidden.update({"hide_movies", "hide_cartoons", "hide_series", "hide_radio"})
    given = []
    listed = area.library.listed
    area.library.listed = lambda *asked: given.append(listed(*asked)) or given[-1]
    found = area.module.found_for(typed)
    assert len(given) == 3 and max(len(answer["songs"]) for answer in given) <= area.module.search.MUSIC_ROWS
    assert area.module.search.present(found) == ([] if typed == "+" or folder.endswith("trash/") else ["artists", "albums", "songs"])


def test_a_menu_closed_before_the_timer_noticed_it_leaves_nothing_unsearched(area, menu, monkeypatch):
    """Kodi looks at its timers twice a second. A menu that was open in between does not stop lm_search, so nothing starts the search again."""
    module, naps = area.module, []
    monkeypatch.setattr(module.xbmc, "getCondVisibility",
                        lambda condition: condition in menu or condition in ("Window.IsActive(1107)", module.SEARCH_TIMER) and (
                            condition != module.SEARCH_TIMER or area.props.get("q.done") != "cat"))

    def sleep(milliseconds):
        naps.append(milliseconds)
        menu.clear()

    monkeypatch.setattr(module.xbmc, "sleep", sleep)
    module.find()
    assert area.props["q.done"] == "cat" and naps
