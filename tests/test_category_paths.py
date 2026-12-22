import json

import pytest

from lexmedia import category_paths, continue_watching, library


def movie(file, tags=()):
    return {"file": file, "tag": list(tags)}


@pytest.mark.parametrize("name, expected", [
    ("movies", {"field": "tag", "operator": "isnot", "value": "Cartoons"}),
    ("cartoons", {"field": "tag", "operator": "is", "value": "Cartoons"}),
    ("shows", {}),
])
def test_unset_categories_preserve_tag_filters(name, expected):
    assert category_paths.rules(name, {}) == expected


def outside(root):
    return {"or": [{"field": "path", "operator": "lessthan", "value": root},
                   {"field": "path", "operator": "greaterthan", "value": root[:-1] + "0"}]}


def test_native_exclusion_is_anchored_to_the_root():
    selection = {"cartoons": ["/Kids/"]}
    assert category_paths.category(movie("/Archive/Kids/movie.mkv"), selection) == "movies"
    assert category_paths.rules("movies", selection) == outside("/Kids/")


def test_unset_categories_preserve_tag_classification():
    assert category_paths.category(movie("/media/Cartoons/untagged.mkv"), {}) == "movies"
    assert category_paths.category(movie("/media/Films/tagged.mkv", ["CARTOONS"]), {}) == "cartoons"


def test_multiple_explicit_roots_override_tags_and_exclude_other_folders():
    selections = {"movies": ["/media/Films", "/usb/Movies/"],
                  "cartoons": ["/media/Cartoons/", "smb://nas/share/Animation"]}
    assert category_paths.category(movie("/media/Films/Film.mkv", ["Cartoons"]), selections) == "movies"
    assert category_paths.category(movie("/usb/Movies/Film.mkv"), selections) == "movies"
    assert category_paths.category(movie("/media/Cartoons/Film.mkv"), selections) == "cartoons"
    assert category_paths.category(movie("smb://nas/share/Animation/Film.mkv"), selections) == "cartoons"
    assert category_paths.category(movie("/media/Films2/Film.mkv"), selections) == ""
    assert category_paths.category(movie("smb://nas/share/Animation2/Film.mkv", ["Cartoons"]), selections) == ""


def test_cartoons_selection_defaults_movies_to_other_folders():
    selections = {"cartoons": ["/media/Cartoons"]}
    assert category_paths.category(movie("/media/Cartoons/Film.mkv"), selections) == "cartoons"
    assert category_paths.category(movie("/media/Cartoons2/Film.mkv", ["Cartoons"]), selections) == "movies"
    assert category_paths.category(movie("/media/Films/Film.mkv"), selections) == "movies"


def test_movies_selection_retains_cartoon_tag_fallback_outside_movie_roots():
    selections = {"movies": ["/media/Films"]}
    assert category_paths.category(movie("/media/Films/Film.mkv", ["Cartoons"]), selections) == "movies"
    assert category_paths.category(movie("/media/Cartoons/Film.mkv", ["Cartoons"]), selections) == "cartoons"
    assert category_paths.category(movie("/media/Other/Film.mkv"), selections) == ""


def test_unset_movies_excludes_every_explicit_cartoon_root():
    selections = {"cartoons": ["/media/Cartoons", "/usb/Cartoons/"]}
    assert category_paths.rules("movies", selections) == {"and": [
        outside("/media/Cartoons/"),
        outside("/usb/Cartoons/"),
    ]}


def test_unset_cartoons_requires_tag_and_excludes_explicit_movie_roots():
    selections = {"movies": ["/media/Films", "/usb/Movies/"]}
    assert category_paths.rules("cartoons", selections) == {"and": [
        {"field": "tag", "operator": "is", "value": "Cartoons"},
        outside("/media/Films/"),
        outside("/usb/Movies/"),
    ]}


def test_explicit_cartoons_take_nested_paths_from_movies():
    selections = {"movies": ["/media/Video"], "cartoons": ["/media/Video/Animation", "/media/Other"]}
    assert category_paths.category(movie("/media/Video/Animation/Film.mkv"), selections) == "cartoons"
    assert category_paths.category(movie("/media/Video/Animation2/Film.mkv"), selections) == "movies"
    assert category_paths.rules("movies", selections) == {"and": [
        {"field": "path", "operator": "startswith", "value": "/media/Video/"},
        outside("/media/Video/Animation/"),
    ]}


def test_windows_multipath_and_stacked_paths_use_native_roots():
    selections = {"movies": ["multipath://smb%3a%2f%2fnas%2fshare%2f/D%3a%5cVideos%5c/"]}
    assert category_paths.rules("movies", selections) == {"or": [
        {"field": "path", "operator": "startswith", "value": "smb://nas/share/"},
        {"field": "path", "operator": "startswith", "value": "D:\\Videos\\"},
    ]}
    assert category_paths.category(movie("d:\\videos\\Film.mkv"), selections) == "movies"
    assert category_paths.category(movie("stack://smb://nas/share/Part1.mkv , smb://nas/share/Part2.mkv"), selections) == "movies"
    assert category_paths.category(movie("smb://nas/share2/Part1.mkv"), selections) == ""


@pytest.mark.parametrize("name", ["movies", "cartoons", "shows"])
def test_explicit_category_filters_match_either_root_with_directory_boundary(name):
    selections = {name: ["/media/First", "smb://nas/share/Second/"]}
    assert category_paths.rules(name, selections) == {"or": [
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
    method, params, key = library.question("movies", ["file"], {"year": ["2020"]}, selections)
    assert (method, key) == ("VideoLibrary.GetMovies", "movies")
    assert params["filter"] == {"and": [
        {"or": [{"field": "path", "operator": "startswith", "value": "/first/"},
                {"field": "path", "operator": "startswith", "value": "/second/"}]},
        {"field": "year", "operator": "is", "value": ["2020"]},
    ]}


def test_continue_watching_filters_movies_and_shows_before_limit():
    movies = [{"movieid": n, "title": "Film", "file": f"/other/{n}.mkv", "lastplayed": "2026-03-01"} for n in range(25)]
    movies.append({"movieid": 26, "title": "Film", "file": "/movies/film.mkv", "lastplayed": "2026-02-01"})
    episodes = [{"episodeid": n, "tvshowid": n, "title": "Episode", "showtitle": "Show", "season": 1,
                 "episode": 1, "file": f"/shows/{n}/episode.mkv", "lastplayed": "2026-01-01"} for n in (1, 2)]
    episodes.append({**episodes[1], "episodeid": 3, "file": "/other/episode.mkv"})

    def call(method, params):
        if method == "VideoLibrary.GetMovies":
            return {"movies": movies}
        if method == "VideoLibrary.GetTVShows":
            return {"tvshows": [{"tvshowid": 2}]}
        if method == "VideoLibrary.GetEpisodes":
            return {"episodes": episodes}
        return {"tvshows": []}

    selections = {"movies": ["/movies"], "cartoons": ["/cartoons"], "shows": ["/shows/2"]}
    entries = continue_watching.collect(call, selections=selections)
    assert [entry["dbid"] for entry in entries] == [26, 2]
    assert [entry["dbid"] for entry in continue_watching.shown(entries, {"movies"}, selections)] == [2]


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
