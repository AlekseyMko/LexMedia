import json

import pytest
from fake_kodi_library import FakeKodi

from lexmedia import category_paths, continue_watching, libraries, library

USUAL = libraries.sound({})


def made_of(*folders):
    """The list with an own library of films made of these folders."""
    return libraries.set_values("own1", libraries.add("movies", "folders", folders[0], USUAL), [*folders])


def home(file, tags=(), *, selections, state=USUAL):
    """The libraries of films that Kodi finds a film in."""
    film = {"movieid": 1, "file": file, "tag": [*tags]}
    return [name for name in ("movies", "own1") if library.items(FakeKodi([film]).call, name, [], state, selections)]


def outside(root):
    return {"or": [{"field": "path", "operator": "lessthan", "value": root},
                   {"field": "path", "operator": "greaterthan", "value": root[:-1] + "0"}]}


def test_native_exclusion_is_anchored_to_the_root():
    kids = made_of("/Kids/")
    assert home("/Archive/Kids/movie.mkv", selections={}, state=kids) == ["movies"]
    assert libraries.rules("movies", kids, {}) == outside("/Kids/")


def test_multiple_explicit_roots_exclude_other_folders():
    selections, state = {"movies": ["/media/Films", "/usb/Movies/"]}, made_of("/media/Cartoons/", "smb://nas/share/Animation")
    assert home("/media/Films/Film.mkv", ["Cartoons"], selections=selections, state=state) == ["movies"]
    assert home("/usb/Movies/Film.mkv", selections=selections, state=state) == ["movies"]
    assert home("/media/Cartoons/Film.mkv", selections=selections, state=state) == ["own1"]
    assert home("smb://nas/share/Animation/Film.mkv", selections=selections, state=state) == ["own1"]
    assert home("/media/Films2/Film.mkv", selections=selections, state=state) == []
    assert home("smb://nas/share/Animation2/Film.mkv", ["Cartoons"], selections=selections, state=state) == []


def test_without_folders_movies_are_left_with_all_other_folders():
    state = made_of("/media/Cartoons", "/usb/Cartoons/")
    assert home("/media/Cartoons/Film.mkv", selections={}, state=state) == ["own1"]
    assert home("/media/Cartoons2/Film.mkv", ["Cartoons"], selections={}, state=state) == ["movies"]
    assert home("/media/Films/Film.mkv", selections={}, state=state) == ["movies"]
    assert libraries.rules("movies", state, {}) == {"and": [
        outside("/media/Cartoons/"),
        outside("/usb/Cartoons/"),
    ]}


def test_an_own_library_takes_nested_paths_from_movies():
    selections, state = {"movies": ["/media/Video"]}, made_of("/media/Video/Animation", "/media/Other")
    assert home("/media/Video/Animation/Film.mkv", selections=selections, state=state) == ["own1"]
    assert home("/media/Video/Animation2/Film.mkv", selections=selections, state=state) == ["movies"]
    assert libraries.rules("movies", state, selections) == {"and": [
        {"field": "path", "operator": "startswith", "value": "/media/Video/"},
        outside("/media/Video/Animation/"),
        outside("/media/Other/"),
    ]}


def test_windows_multipath_and_stacked_paths_use_native_roots():
    selections = {"movies": ["multipath://smb%3a%2f%2fnas%2fshare%2f/D%3a%5cVideos%5c/"]}
    assert libraries.rules("movies", USUAL, selections) == {"or": [
        {"field": "path", "operator": "startswith", "value": "smb://nas/share/"},
        {"field": "path", "operator": "startswith", "value": "D:\\Videos\\"},
    ]}
    assert home("d:\\videos\\Film.mkv", selections=selections) == ["movies"]
    assert home("stack://smb://nas/share/Part1.mkv , smb://nas/share/Part2.mkv", selections=selections) == ["movies"]
    assert home("smb://nas/share2/Part1.mkv", selections=selections) == []


@pytest.mark.parametrize("name", ["movies", "shows"])
def test_explicit_category_filters_match_either_root_with_directory_boundary(name):
    selections = {name: ["/media/First", "smb://nas/share/Second/"]}
    assert libraries.rules(name, USUAL, selections) == {"or": [
        {"field": "path", "operator": "startswith", "value": "/media/First/"},
        {"field": "path", "operator": "startswith", "value": "smb://nas/share/Second/"},
    ]}


def test_xsp_keeps_the_rule_tree_and_converts_values_to_lists():
    rule = {"and": [{"field": "tag", "operator": "is", "value": "Cartoons"},
                    {"or": [{"field": "path", "operator": "startswith", "value": "/Films/"},
                            {"field": "year", "operator": "is", "value": ["2020", "2021"]}]}]}
    assert json.loads(category_paths.as_xsp(rule)) == {"and": [
        {"field": "tag", "operator": "is", "value": ["Cartoons"]},
        {"or": [{"field": "path", "operator": "startswith", "value": ["/Films/"]},
                {"field": "year", "operator": "is", "value": ["2020", "2021"]}]}]}
    assert category_paths.as_xsp({}) == ""


def test_query_combines_folder_rule_and_panel_filters():
    selections = {"movies": ["/first", "/second"]}
    method, params, key = library.question("movies", ["file"], USUAL, selections, {"year": ["2020"]})
    assert (method, key) == ("VideoLibrary.GetMovies", "movies")
    assert params["filter"] == {"and": [
        {"or": [{"field": "path", "operator": "startswith", "value": "/first/"},
                {"field": "path", "operator": "startswith", "value": "/second/"}]},
        {"field": "year", "operator": "is", "value": ["2020"]},
    ]}


def test_continue_watching_filters_movies_and_shows_before_limit():
    begun = {"position": 60, "total": 600}
    movies = [{"movieid": n, "title": "Film", "file": f"/other/{n}.mkv", "tag": [], "lastplayed": "2026-03-01", "resume": begun} for n in range(25)]
    movies.append({**movies[0], "movieid": 26, "file": "/movies/film.mkv", "lastplayed": "2026-02-01"})
    shows = [{"tvshowid": n, "file": f"/shows/{n}/", "lastplayed": ""} for n in (1, 2)]
    episodes = [{"episodeid": n, "tvshowid": n, "title": "Episode", "showtitle": "Show", "season": 1, "episode": 1, "file": f"/shows/{n}/episode.mkv",
                 "lastplayed": "2026-01-01", "resume": begun} for n in (1, 2)]
    episodes.append({**episodes[1], "episodeid": 3, "file": "/other/episode.mkv"})
    kodi = FakeKodi(movies, shows, episodes)
    selections = {"movies": ["/movies"], "shows": ["/shows/2"]}
    assert [entry["dbid"] for entry in continue_watching.collect(kodi.call, USUAL, selections)] == [26, 2]
    assert [entry["dbid"] for entry in continue_watching.collect(kodi.call, libraries.set_hidden("movies", USUAL, True), selections)] == [2]


def test_music_scope_keeps_selected_folders_and_paths_outside_every_source():
    sources = ["/media/music", "/media/audiobooks", "smb://nas/podcasts"]
    scope = category_paths.scope(["/media/music/"], sources)
    assert scope == (("/media/music/",), ("/media/audiobooks/", "smb://nas/podcasts/"))
    kept = ["/media/music/song.mp3", "/media/audiobooks-old/song.mp3", "http://server/Audio/1/stream"]
    assert all(category_paths.in_scope(path, scope) for path in kept)
    assert not any(category_paths.in_scope(path, scope) for path in ("/media/audiobooks/1.mp3", "smb://nas/podcasts/show/1.mp3"))


def test_music_scope_selects_a_folder_inside_a_source():
    scope = category_paths.scope(["/media/music/Rock"], ["/media/music"])
    assert category_paths.in_scope("/media/music/Rock/song.mp3", scope)
    assert not category_paths.in_scope("/media/music/Pop/song.mp3", scope)


@pytest.mark.parametrize("sources", [["/one", "/two"], ["multipath://%2fone/%2ftwo/"], []])
def test_music_scope_leaves_nothing_out_when_every_source_is_selected(sources):
    scope = category_paths.scope(sources, sources)
    assert scope[1] == ()
    assert category_paths.scope_rule(scope) == {}
    assert category_paths.in_scope("/one/song.mp3", scope)


def test_music_scope_rule_leaves_out_the_sources_not_selected():
    def outside(path, after):
        return {"or": [{"field": "path", "operator": "lessthan", "value": path}, {"field": "path", "operator": "greaterthan", "value": after}]}

    books, podcasts = outside("/books/", "/books0"), outside("smb://nas/podcasts/", "smb://nas/podcasts0")
    assert category_paths.scope_rule(category_paths.scope(["/music"], ["/music", "/books"])) == books
    assert category_paths.scope_rule(category_paths.scope(["/music"], ["/music", "/books", "smb://nas/podcasts"])) == {"and": [books, podcasts]}
    assert category_paths.scope_rule(category_paths.scope(["/books/Songs"], ["/books"])) == {"or": [
        {"field": "path", "operator": "startswith", "value": "/books/Songs/"}, books]}
