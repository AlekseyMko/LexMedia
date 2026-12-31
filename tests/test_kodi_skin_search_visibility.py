import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pytest

from fake_kodi_library import libraries_are, song

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
sys.path.insert(0, str(LIB))


def test_fresh_sidebar_search_focuses_input_without_overriding_detail_return():
    from builder.assemble import names
    from builder.template import fill

    template = LIB.parents[2] / "src/areas/library/windows/Custom_1107_SearchDialog.xml"
    root = ET.fromstring(fill(template.read_text(), names()))
    assert root.findtext("defaultcontrol[@always='true']") == "2"
    actions = root.findall("onload")
    restore = next(node for node in actions if node.text == "SetFocus($INFO[Window(home).Property(lm.search.focus)])")
    assert "!String.IsEmpty(Window(home).Property(lm.return))" in restore.get("condition")
    assert actions.index(restore) < [node.text for node in actions].index("ClearProperty(lm.return,home)")
    for row in (1000, 1001, 1047):
        clicks = root.findall(f".//control[@id='{row}']/onclick")
        assert clicks[0].text == f"SetProperty(lm.search.focus,{row},home)"
        assert clicks[1].text == f"LexMedia(result,{row - 1000})"


def test_the_spinner_turns_while_nothing_is_found_yet_and_no_matches_waits_for_the_end():
    from builder.assemble import names
    from builder.template import fill

    template = LIB.parents[2] / "src/areas/library/windows/Custom_1107_SearchDialog.xml"
    root = ET.fromstring(fill(template.read_text(), names()))
    spinner = next(control for control in root.iter("control") if "spinner" in control.findtext("control/texture", ""))
    typed, nothing = "!String.IsEmpty(Control.GetLabel(2).index(1))", "String.IsEqual(Window(home).Property(lm.q.found),none)"
    built = "String.IsEmpty(Window(home).Property(lm.q.building))"
    assert spinner.findtext("visible") == f"{typed} + [!String.IsEqual(Control.GetLabel(2).index(1),Window(home).Property(lm.q.done)) | [{nothing} + !{built}]]"
    assert f"{typed} + {nothing} + {built}" in [node.text for node in root.iter("visible")]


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


def with_cartoons(hidden):
    """An own library of the tag that one of the two films has."""
    from lexmedia import libraries
    return libraries.add("movies", "tags", ["Cartoons"], libraries.sound({"hidden": [*hidden]}))


def test_hidden_results_and_people_are_excluded(area, monkeypatch):
    libraries_are(monkeypatch, area.module, state=with_cartoons(("movies", "shows", "music", "radio")))
    found = area.module.found_for("cat")
    assert [item["movieid"] for item in found["movies"]] == [2]
    assert [item["name"] for item in found["people"]] == ["Cat Cartoon", "Cat Shared"]
    assert next(item for item in found["people"] if item["name"] == "Cat Shared")["films"] == 1
    assert area.module.search.present(found) == ["movies", "people"]
    assert area.calls == ["VideoLibrary.GetMovies"]


def test_a_hidden_own_library_does_not_hide_movies(area, monkeypatch):
    from lexmedia import libraries
    libraries_are(monkeypatch, area.module, state=libraries.set_hidden("own1", with_cartoons(()), True))
    found = area.module.found_for("cat")
    assert [item["movieid"] for item in found["movies"]] == [1]
    assert "Cat Cartoon" not in [item["name"] for item in found["people"]]


def test_search_uses_configured_categories_and_invalidates_cached_results(area, monkeypatch):
    module = area.module
    selections = {"movies": ["/media/films"]}
    libraries_are(monkeypatch, module, selections, hidden=area.hidden)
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
    libraries_are(monkeypatch, module, selections)

    def call(method, params):
        if method == "VideoLibrary.GetTVShows":
            assert params["filter"] == {"field": "path", "operator": "startswith", "value": "/selected/"}
            return {"tvshows": [{"tvshowid": 12}]}
        place = {"showtitle": "Show", "season": 1, "episode": 1}
        return {"episodes": [{"file": "/selected/one.mkv", "tvshowid": 12, **place},
                             {"file": "/other/shared.mkv", "tvshowid": 12, **place},
                             {"file": "/other/one.mkv", "tvshowid": 13, **place}]}

    monkeypatch.setattr(module.kodi, "call", call)
    assert module.source_paths("shows") == ["/selected/one.mkv"]


def test_search_uses_episodes_from_selected_shows(area, monkeypatch):
    module = area.module
    selections = {"shows": ["/selected"]}
    libraries_are(monkeypatch, module, selections, hidden=area.hidden)
    area.hidden.update({"hide_movies", "hide_music", "hide_radio"})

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
    libraries_are(monkeypatch, module, {"movies": ["/selected"]})
    monkeypatch.setattr(module, "current_library", lambda: "movies")
    rows = []

    def call(method, params):
        assert method == "VideoLibrary.GetMovies"
        assert params["filter"] == {"field": "path", "operator": "startswith", "value": "/selected/"}
        return {"movies": [{"genre": ["Comedy"], "art": {}}]}

    monkeypatch.setattr(module.kodi, "call", call)
    monkeypatch.setattr(module.kodi, "write_rows", lambda name, items, fields: rows.extend(items))
    module.genres()
    assert [row["name"] for row in rows] == ["Comedy"]


def test_search_episode_keeps_the_id_and_uses_details_preference(area, monkeypatch):
    module = area.module
    row = module.result_row("episodes", {**area.episodes[0], "lexmedia_library": "shows"}, module.titles.texts("en"))
    area.props.update({"r.0.kind": row[6], "r.0.ident": str(row[7])})
    assert row[6:8] == ("episode", 4)
    opened = []
    monkeypatch.setattr(module, "open_page", lambda kind, ident, name: opened.append((kind, int(ident))))
    monkeypatch.setattr(module, "play_title", lambda kind, ident, resume: opened.append((kind, ident, resume)))
    monkeypatch.setattr(module, "skin_string", lambda name: "details" if name == "episode_details" else "")
    module.result("0")
    assert opened == [("episode", 4)]
    monkeypatch.setattr(module, "skin_string", lambda name: "")
    module.result("0")
    assert opened[-1] == ("episode", 4, True)


def test_search_episode_reaches_the_episode_menu(area, monkeypatch):
    module = area.module
    row = module.result_row("episodes", {**area.episodes[0], "lexmedia_library": "shows"}, module.titles.texts("en"))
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
    monkeypatch.setattr(module, "found_for", lambda query, names: {"stations": hits})
    module.show_results("cat")
    module.only("stations")
    assert area.props[f"r.{module.search.ROWS - 1}.name"] == "Cat 47"
    assert len(module.SEARCH_CACHE[2]["stations"]) == module.search.ROWS


def test_search_does_not_publish_results_for_previous_text(area, monkeypatch):
    original = area.module.found_for

    def found_for(query, names):
        found = original(query, names)
        area.field[0] = "next"
        return found

    monkeypatch.setattr(area.module, "found_for", found_for)
    area.module.show_results("cat")
    assert not area.props.get("r.0.name")
    assert area.props.get("q.done") != "cat"


def test_search_waits_for_the_latest_text_after_an_in_flight_query(area, monkeypatch):
    module = area.module
    queries, sleeps = [], []

    def found_for(query, names):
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
    area.hidden.update({"hide_movies","hide_series", "hide_music", "hide_radio"})
    area.calls.clear()
    area.module.find()
    assert area.props["q.found"] == "none"
    assert not area.props["r.0.name"]
    assert not area.calls


def test_video_names_are_asked_once_while_the_search_is_open(area, monkeypatch):
    module = area.module
    libraries_are(monkeypatch, module, state=with_cartoons(()))
    module.show_results("cat")
    area.field[0] = "ca"
    module.show_results("ca")
    index = [method for method in area.calls if method in ("VideoLibrary.GetMovies", "VideoLibrary.GetTVShows", "VideoLibrary.GetEpisodes", "PVR.GetChannels")]
    assert index == ["VideoLibrary.GetMovies"] * 3 + ["VideoLibrary.GetTVShows", "VideoLibrary.GetEpisodes", "PVR.GetChannels"], "the films, then which of them each library has"
    assert [params["properties"] for method, params in area.asked if method == "VideoLibrary.GetMovies"] == [["title", "originaltitle", "cast"], [], []]
    assert dict(area.asked)["VideoLibrary.GetEpisodes"] == {"properties": ["title", "tvshowid"]}, "Kodi tells the show of an episode only when it is asked"
    area.calls.clear()
    area.field[0] = "cat"
    module.find("open")
    assert "VideoLibrary.GetEpisodes" in area.calls


def test_only_shown_rows_ask_for_their_details(area, monkeypatch):
    module = area.module
    area.episodes[:] = [{"episodeid": n, "tvshowid": 3, "title": f"Cat episode {n}", "showtitle": "Cat show", "season": 1, "episode": n, "art": {}} for n in range(20)]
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
    assert module.search.present(module.SEARCH_CACHE[2]) == ["movies", "shows", "episodes", "artists", "albums", "songs", "people", "stations"]
    *_, songs = (params for method, params in area.asked if method == "AudioLibrary.GetSongs" and "albumid" not in params["filter"])
    assert songs["filter"] == {"or": [{"field": "title", "operator": "contains", "value": "cat"}]}
    assert songs["limits"] == {"start": 0, "end": module.search.MUSIC_ROWS}
    rows = {area.props[f"r.{n}.kind"]: (area.props[f"r.{n}.ident"], area.props[f"r.{n}.where"]) for n in range(module.search.ROWS) if area.props.get(f"r.{n}.kind")}
    assert rows["artist"][0] == module.tag_music.address("albums", artists=6, title="Cat Whiskerton")
    assert rows["album"] == (module.tag_music.address("tracks", albums=7, title="Cat album"), "Cat Whiskerton • Music")
    assert rows["song"] == ("8", "Cat Whiskerton • Cat album • Music")


@pytest.mark.parametrize("cover, shown", [("album.jpg", "album.jpg"), ("", "song.jpg")])
def test_a_found_album_has_the_picture_of_its_card_in_music(area, cover, shown):
    area.library.songs = [{**song(number, f"Cat {number}", album="Cat album", number=6, albumid=7), "cover": cover, "thumbnail": picture} for number, picture in ((8, ""), (9, "song.jpg"))]
    area.module.show_results("cat")
    pictures = {area.props[f"r.{row}.kind"]: area.props.get(f"r.{row}.thumb") for row in range(area.module.search.ROWS) if area.props.get(f"r.{row}.kind")}
    assert pictures["album"] == shown


def cat_song(songid, number, file):
    return song(songid, f"Cat {songid}", f"Cat {number}", f"Cat {number}", file, number, number)


def test_music_in_sources_left_out_is_not_found(area, monkeypatch):
    """Kodi holds an artist against each source on its own, so number 6 with songs in two sources left out comes back; its songs do not."""
    module = area.module
    scope = (("/media/music/",), ("/media/books/", "/media/podcasts/"))
    monkeypatch.setattr(area.music,"music_scope", lambda: scope)
    rule = module.category_paths.scope_rule(scope)
    area.library.songs = [cat_song(61, 6, "/media/books/1.mp3"), cat_song(62, 6, "/media/podcasts/2.mp3"), cat_song(7, 7, "/media/music/7.mp3"),
                          cat_song(9, 9, "http://server/9.mp3")]
    area.hidden.update({"hide_movies","hide_series", "hide_radio"})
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
    area.hidden.update({"hide_movies","hide_series", "hide_radio"})
    results = module.found_for("cat")
    assert [item["artistid"] for item in results["artists"]] == [7, 8, 9]
    assert [item["albumid"] for item in results["albums"]] == [7, 8, 9]
    assert [item["songid"] for item in results["songs"]] == [72, 81, 91]


def test_search_starts_anew_when_the_music_folders_change(area, monkeypatch):
    area.module.show_results("cat")
    before = area.module.search_key("cat")
    monkeypatch.setattr(area.music,"music_scope", lambda: (("/media/music/",), ("/media/books/",)))
    assert area.module.search_key("cat") != before


def test_hidden_music_is_not_asked(area):
    area.hidden.add("hide_music")
    found = area.module.found_for("cat")
    assert not (found["artists"] or found["albums"] or found["songs"])
    assert not [method for method in area.calls if method.startswith("AudioLibrary.")]


def test_music_results_open_the_library_pages_or_play_the_song(area, monkeypatch):
    module = area.module
    monkeypatch.setattr(area.music, "remember_source", lambda: None)
    page = module.tag_music.address("albums", artists=6, title="Cat Whiskerton")
    area.props.update({"r.0.kind": "artist", "r.0.ident": page, "r.1.kind": "song", "r.1.ident": "8"})
    module.result("0")
    assert area.builtins[-1] == f'ActivateWindow(Music,"{page}",return)'
    module.result("1")
    assert area.asked[-1] == ("Player.Open", {"item": {"songid": 8}})


def test_text_typed_before_the_timer_stopped_is_searched(area, monkeypatch):
    """Kodi stops lm_search only when it sees the searched text. Text typed in between was left unsearched for good."""
    module = area.module
    queries, running, sleeps = [], [True], []

    def found_for(query, names):
        queries.append(query)
        return {}

    def sleep(milliseconds):
        sleeps.append(milliseconds)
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
    assert queries == ["cat", "cats"] and sleeps[:2] == [module.SEARCH_POLL_MS, module.SEARCH_SETTLE_MS]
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
    assert names == [f"Cat {number:02}" for number in range(module.search.LIMIT["movies"] + 1) if number != 3]
    assert 3 not in [film["movieid"] for film in module.SEARCH_INDEX["movies"][1]]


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
    assert 9 not in [film["movieid"] for film in module.SEARCH_CACHE[2]["movies"]]
    module.invalidate_trees()
    module.show_results("cat")
    assert 9 in [film["movieid"] for film in module.SEARCH_CACHE[2]["movies"]]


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
    assert area.calls.count("VideoLibrary.GetMovies") == 1 and area.calls.count("VideoLibrary.GetTVShows") == 1


OF_A_KIND = {"movie": ("Movie", "movieid", "movies"), "tvshow": ("TVShow", "tvshowid", "shows"), "episode": ("Episode", "episodeid", "episodes")}


def tells(area, kind="movie", number=1, **more):
    """Kodi names a title that has changed, as VideoDatabase.cpp does for one it writes and as AnnouncementManager.cpp does for one it plays or marks."""
    title = {"id": number, "type": kind}
    area.module.title_told({"item": title, **more} if more else title)
    area.module.invalidate_trees(items=False)


def found_now(area, typed, kind="movies"):
    area.field[0] = typed
    area.module.find()
    field = "name" if kind == "people" else area.module.DETAILS[kind][1]
    return [item[field] for item in area.module.SEARCH_CACHE[2].get(kind, [])]


def asked_for_all(area):
    """The questions for a whole library of films, shows or episodes."""
    return [method for method, params in area.asked if method in ("VideoLibrary.GetMovies", "VideoLibrary.GetTVShows", "VideoLibrary.GetEpisodes")
            and "'title'" not in repr(params.get("filter"))]


@pytest.mark.parametrize("more", [{}, {"playcount": 1}, {"added": True}], ids=["written", "marked", "read again"])
@pytest.mark.parametrize("kind", OF_A_KIND)
def test_a_title_renamed_while_the_search_is_open_is_found_by_its_new_name_alone(area, kind, more):
    name, field, group = OF_A_KIND[kind]
    title = area.library.video[name][0]
    assert found_now(area, "cat", group)[0] == title[field]
    title["title"] = "Paper Cities"
    area.asked.clear()
    tells(area, kind, title[field], **more)
    assert found_now(area, "paper", group) == [title[field]]
    assert title[field] not in found_now(area, "cat", group)
    assert not asked_for_all(area)


def test_a_new_cast_is_found_while_the_search_is_open(area):
    found_now(area, "cat")
    area.library.video["Movie"][0]["cast"] = [{"name": "Ada Quill", "thumbnail": ""}]
    tells(area)
    assert found_now(area, "quill", "people") == ["Ada Quill"] and "Cat Movie" not in found_now(area, "cat", "people")


@pytest.mark.parametrize("hidden, where", [((), "own1"), (("own1",), None)])
def test_a_film_with_another_tag_is_in_its_other_library(area, monkeypatch, hidden, where):
    from lexmedia import libraries
    state = with_cartoons(())
    for slot in hidden:
        state = libraries.set_hidden(slot, state, True)
    libraries_are(monkeypatch, area.module, state=state)
    assert 1 in found_now(area, "cat")
    area.library.video["Movie"][0]["tag"] = ["Cartoons"]
    area.asked.clear()
    tells(area)
    assert (1 in found_now(area, "cat movie")) is bool(where)
    assert {item["movieid"]: item["lexmedia_library"] for item in area.module.SEARCH_INDEX["movies"][1]}.get(1) == where
    assert not asked_for_all(area)
    area.library.video["Movie"][0]["tag"] = []
    tells(area)
    assert 1 in found_now(area, "cat")


def test_the_episodes_go_and_come_with_a_show_that_changes_its_library(area, monkeypatch):
    from lexmedia import libraries
    libraries_are(monkeypatch, area.module, state=libraries.set_hidden("own1", libraries.add("shows", "tags", ["Late"], libraries.sound({})), True))
    show = area.library.video["TVShow"][0]
    show.update(tag=[], file="/fixtures/Video/TV Shows/Cat/")
    assert found_now(area, "cat", "episodes") == [4]
    for tag, left in ((["Late"], []), ([], [4])):
        show["tag"] = tag
        tells(area, "tvshow", 3)
        assert found_now(area, "cat ep", "episodes") == found_now(area, "cat", "episodes") == left


def many_cats(area, count):
    area.library.video["Movie"][:] = [{"movieid": number, "title": f"Cat {number}", "file": f"/media/films/{number}.mkv", "tag": [], "cast": [], "art": {}} for number in range(1, count + 1)]


def test_marks_in_a_large_library_ask_for_the_marked_films_alone(area):
    many_cats(area, 5000)
    found_now(area, "cat")
    held, answers, usual = area.module.SEARCH_INDEX["movies"][1], [], area.library.listed
    area.library.listed = lambda *asked: answers.append(usual(*asked)) or answers[-1]
    tells(area, number=17, playcount=1)
    found_now(area, "cat 4")
    assert area.module.SEARCH_INDEX["movies"][1] is held, "nothing to find by has changed"
    assert [len(answer["movies"]) for answer in answers if "movies" in answer] == [1]
    answers.clear()
    for number in range(1, 201):
        tells(area, number=number, playcount=1)
    found_now(area, "cat 5")
    assert [len(answer["movies"]) for answer in answers if "movies" in answer] == [100, 100]


def test_more_than_two_hundred_marks_read_the_whole_kind_once(area):
    many_cats(area, 5000)
    found_now(area, "cat")
    for number in range(1, 202):
        tells(area, number=number, playcount=1)
    area.calls.clear()
    area.asked.clear()
    found_now(area, "cat 5")
    assert asked_for_all(area) == ["VideoLibrary.GetMovies"] and area.calls.count("VideoLibrary.GetMovies") == 1
    assert area.calls.count("VideoLibrary.GetMovieDetails") <= area.module.search.ROWS, "the rows alone"


def test_two_films_of_one_title_stand_once_each_after_one_was_marked(area):
    films = area.library.video["Movie"]
    films[1]["title"] = films[0]["title"]
    both = sorted([films[0]["movieid"], films[1]["movieid"]])
    assert sorted(found_now(area, films[0]["title"])) == both
    tells(area, number=films[0]["movieid"], playcount=1)
    assert sorted(found_now(area, films[0]["title"][:-1])) == both


def test_the_titles_of_a_scan_are_not_read_one_by_one(area):
    found_now(area, "cat")
    area.calls.clear()
    tells(area, added=True, transaction=True)
    found_now(area, "cat m")
    assert "VideoLibrary.GetMovies" not in area.calls and area.calls.count("VideoLibrary.GetMovieDetails") == 1, "only its row"


def test_what_changed_before_all_names_were_read_is_not_read_again(area):
    tells(area, playcount=1)
    found_now(area, "cat")
    tells(area, playcount=0)
    area.module.invalidate_trees()
    found_now(area, "cat m")
    found_now(area, "cat mo")
    assert [params for method, params in area.asked if method == "VideoLibrary.GetMovies"] == [{"properties": ["title", "originaltitle", "cast"]}] * 2
    assert ["title"] not in [params["properties"] for method, params in area.asked if method == "VideoLibrary.GetMovieDetails"]


def test_a_film_that_kodi_has_read_anew_is_found_with_its_new_number(area):
    """Refresh takes the film out of the library and puts it in with another number."""
    found_now(area, "cat")
    film = area.library.video["Movie"].pop(0)
    area.module.invalidate_trees()
    assert found_now(area, "cat m") == []
    area.library.video["Movie"].append({**film, "movieid": 9})
    tells(area, number=9, added=True)
    assert found_now(area, "cat movie") == [9]


def test_a_name_that_changes_while_the_names_are_read_is_not_lost(area):
    usual = area.library.listed

    def listed(kind, *asked):
        answer = usual(kind, *asked)
        if kind == "movies" and area.library.video["Movie"][0]["title"] != "Paper Cities":
            area.library.video["Movie"][0]["title"] = "Paper Cities"
            tells(area)
        return answer
    area.library.listed = listed
    found_now(area, "cat")
    assert found_now(area, "paper") == [1]


@pytest.mark.parametrize("on_a_result", [False, True])
def test_a_new_name_reaches_the_results_on_screen(area, monkeypatch, on_a_result):
    """They are searched anew. While one has the focus they stay where they are, or OK could open another than the one seen, and only the name is new."""
    monkeypatch.setattr(area.module.xbmc, "getCondVisibility", lambda condition: condition == "Window.IsActive(1107)" or on_a_result and condition == area.module.ON_A_RESULT)
    before = found_now(area, "cat")
    area.library.video["Movie"][0]["title"] = "Paper Cities"
    tells(area)
    assert found_now(area, "cat") == (before if on_a_result else before[1:])
    assert area.props["r.0.name"] == ("Paper Cities" if on_a_result else "Cat cartoon")


def test_new_names_of_several_kinds_ask_once_where_the_focus_is(area, monkeypatch):
    found_now(area, "cat")
    asked = []
    monkeypatch.setattr(area.module.xbmc, "getCondVisibility", lambda condition: asked.append(condition) or condition == "Window.IsActive(1107)")
    for kind, held in (("movie", "Movie"), ("tvshow", "TVShow")):
        area.library.video[held][0]["title"] += " anew"
        tells(area, kind, number=area.library.video[held][0][f"{kind}id"])
    assert area.module.show_results("cat")
    assert asked.count(area.module.ON_A_RESULT) == 1


def test_the_old_rows_are_searched_anew_when_the_focus_leaves_them(area, monkeypatch):
    """The field and the chips set q.stale then, see the test of the skin below."""
    on_a_result = [True]
    monkeypatch.setattr(area.module.xbmc, "getCondVisibility",
                        lambda condition: condition == "Window.IsActive(1107)" or on_a_result[0] and condition == area.module.ON_A_RESULT)
    before = found_now(area, "cat")
    area.library.video["Movie"][0]["title"] = "Paper Cities"
    tells(area)
    assert found_now(area, "cat") == before and area.props["q.renamed"]
    on_a_result[0] = False
    area.props["q.stale"] = "1"
    area.module.find()
    assert area.module.SEARCH_CACHE[2]["movies"] == [item for item in area.module.SEARCH_CACHE[2]["movies"] if item["movieid"] != 1]
    assert area.props["r.0.name"] == "Cat cartoon" and not area.props.get("q.renamed")


def test_the_field_and_the_chips_have_renamed_rows_searched_anew():
    src = LIB.parents[2] / "src/areas/library"
    renamed, search_anew = "!String.IsEmpty(Window(home).Property(lm.q.renamed))", "SetProperty(lm.q.stale,1,home)"
    field = next(node for node in ET.parse(src / "timers.xml").getroot() if node.findtext("name") == "lm_field")
    assert (renamed, search_anew) in [(one.get("condition"), one.text) for one in field.iter("onstart")]
    assert f'<onfocus condition="{renamed}">{search_anew}</onfocus>\n\t\t\t\t\t<onclick>LexMedia(only,' in (src / "windows/Custom_1107_SearchDialog.xml").read_text()


def test_names_are_simplified_again_only_after_items_came_or_went(area):
    """Simplifying the names of a large library takes seconds on a slow box, and they do not change when Search is opened again."""
    module, counted = area.module, area.module.search.simplified_once
    counted.cache_clear()
    module.find()
    first = counted.cache_info()
    module.invalidate_trees(items=False)
    module.find("open")
    again = counted.cache_info()
    assert again.misses == first.misses and again.hits > first.hits
    module.invalidate_trees()
    assert not counted.cache_info().currsize


def test_kodi_is_asked_about_no_other_kind_once_the_text_has_changed(area, monkeypatch):
    """Without the names file each kind of music can take Kodi seconds."""
    module, asked = area.module, []
    monkeypatch.setattr(module, "music_found", lambda kind, query, scope: asked.append(kind) or area.field.__setitem__(0, "cats") or [])
    assert module.found_for("cat") is None and len(asked) == 1
    area.field[0] = "cat"
    monkeypatch.setattr(module, "search_active", lambda: False)
    assert module.found_for("cat") is None and len(asked) == 1


def test_the_search_compares_only_the_text_while_it_waits_for_the_timer(area, monkeypatch):
    module, polls, keys = area.module, [], []
    key = module.search_key
    monkeypatch.setattr(module, "search_key", lambda query: keys.append(len(polls)) or key(query))
    monkeypatch.setattr(module.xbmc, "sleep", polls.append)
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: condition == "Window.IsActive(1107)" or condition == module.SEARCH_TIMER and len(polls) < 10)
    module.find()
    assert polls == [module.SEARCH_POLL_MS] * 10 and set(keys) == {0}


def test_an_artist_without_songs_is_not_found(area):
    area.library.credited = [(60, "Cat Compilers", 7)]
    area.hidden.update({"hide_movies","hide_series", "hide_radio"})
    assert [item["artistid"] for item in area.module.found_for("cat")["artists"]] == [6]


@pytest.mark.parametrize("folder", ["/media/music/", "/media/music/.trash/"])
@pytest.mark.parametrize("typed", ["a", "Cat 77", "+"])
def test_a_search_without_the_names_file_asks_little_of_a_large_library(area, monkeypatch, typed, folder):
    """One question for each kind with a limit: every one of them reads the whole table on a slow box."""
    monkeypatch.setattr(area.music, "music_scope", lambda: (("/media/music/",), ("/media/books/",)))
    area.field[0] = typed
    area.library.songs = [cat_song(number, number // 40, f"{folder}{number}.mp3") for number in range(40, 20000)]
    area.hidden.update({"hide_movies","hide_series", "hide_radio"})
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
