import importlib
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
sys.path.insert(0, str(LIB))


@pytest.fixture
def area(monkeypatch):
    for name in ("xbmc", "xbmcgui", "xbmcvfs"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    module = importlib.import_module("lexmedia.area_library")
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
    artists = [{"artistid": 6, "artist": "Cat Stevens", "thumbnail": ""}]
    albums = [{"albumid": 7, "title": "Cat album", "artist": ["Cat Stevens"], "thumbnail": ""}]
    songs = [{"songid": 8, "title": "Cat song", "artist": ["Cat Stevens"], "album": "Cat album", "thumbnail": ""}]
    data = {"VideoLibrary.GetMovies": ("movies", movies), "VideoLibrary.GetTVShows": ("tvshows", shows),
            "VideoLibrary.GetEpisodes": ("episodes", episodes), "PVR.GetChannels": ("channels", stations),
            "AudioLibrary.GetArtists": ("artists", artists), "AudioLibrary.GetAlbums": ("albums", albums), "AudioLibrary.GetSongs": ("songs", songs)}
    details = {"VideoLibrary.GetMovieDetails": ("movieid", "moviedetails", movies), "VideoLibrary.GetTVShowDetails": ("tvshowid", "tvshowdetails", shows),
               "VideoLibrary.GetEpisodeDetails": ("episodeid", "episodedetails", episodes)}
    asked = []

    def call(method, params):
        calls.append(method)
        asked.append((method, params))
        if method in details:
            field, key, items = details[method]
            return {key: next(item for item in items if item[field] == params[field])}
        if method == "Player.Open":
            return "OK"
        key, value = data[method]
        return {key: value}

    monkeypatch.setattr(module, "flag", hidden.__contains__)
    monkeypatch.setattr(module, "place", lambda key: props.get(key, ""))
    monkeypatch.setattr(module, "put", lambda key, value: props.__setitem__(key, value or ""))
    monkeypatch.setattr(module, "typed_text", lambda: field[0])
    monkeypatch.setattr(module.kodi, "call", call)
    monkeypatch.setattr(module.kodi, "spoken", lambda: "en")
    monkeypatch.setattr(module.wrap, "faces", lambda: {"Regular": module.wrap.Face({})})
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: condition == "Window.IsActive(1107)", raising=False)
    monkeypatch.setattr(module.xbmc, "executebuiltin", builtins.append, raising=False)
    monkeypatch.setattr(module, "skin_string", lambda name: "")
    monkeypatch.setattr(module, "SEARCH_CACHE", (None, {}))
    monkeypatch.setattr(module, "SEARCH_INDEX", {})
    monkeypatch.setattr(module, "SEARCH_DETAILS", {})
    return SimpleNamespace(module=module, hidden=hidden, props=props, calls=calls, asked=asked, field=field, builtins=builtins, episodes=episodes)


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
    assert dict(area.asked)["AudioLibrary.GetArtists"]["albumartistsonly"] is False
    rows = {area.props[f"r.{n}.kind"]: (area.props[f"r.{n}.ident"], area.props[f"r.{n}.where"]) for n in range(module.search.ROWS) if area.props.get(f"r.{n}.kind")}
    assert rows["artist"][0] == module.tag_music.address("albums", artists=6, title="Cat Stevens")
    assert rows["album"] == (module.tag_music.address("tracks", albums=7, title="Cat album"), "Cat Stevens • Music")
    assert rows["song"] == ("8", "Cat Stevens • Cat album • Music")


def test_hidden_music_is_not_asked(area):
    area.hidden.add("hide_music")
    found = area.module.found_for("cat")
    assert not (found["artists"] or found["albums"] or found["songs"])
    assert not [method for method in area.calls if method.startswith("AudioLibrary.")]


def test_music_results_open_the_library_pages_or_play_the_song(area):
    module = area.module
    page = module.tag_music.address("albums", artists=6, title="Cat Stevens")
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
