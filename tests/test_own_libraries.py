"""Which library a title is in is Kodi's answer to the rule of the library, on Home, in the search, among the folders, for a scan and on the page of a show. Without own
libraries every title is where it was when the helper told it from the path and the tag."""
import json
import re
from pathlib import Path
from random import Random
from urllib.parse import unquote

import pytest
from fake_kodi_library import FakeKodi, holds, libraries_are, shown
from test_libraries import CHOICES, some_libraries, titles, usual, with_own

from lexmedia import category_paths, continue_watching, libraries, library

BEGUN, NEW = {"position": 60, "total": 600}, {"position": 0, "total": 600}
INCLUDES = Path(__file__).resolve().parents[1] / "kodi-skin/src/areas/library/includes.xml"


def film(number, folder="/films/", *tags, title="", **more):
    return {"movieid": number, "title": title or f"Film {number}", "file": f"{folder}{number}.mkv", "tag": [*tags], "cast": [], "art": {}, "genre": [], "year": 2000, "resume": BEGUN,
            "lastplayed": f"2026-01-01 {number:05}", **more}


def show(number, folder="/shows/", *tags, title="", **more):
    return {"tvshowid": number, "title": title or f"Show {number}", "file": f"{folder}{number}/", "tag": [*tags], "cast": [], "art": {}, "genre": [], "year": 2000, "lastplayed": f"2026-01-02 {number:05}", **more}


def episode(number, of, folder="/shows/", season=1, **more):
    return {"episodeid": of * 100 + number, "tvshowid": of, "title": f"Episode {number}", "showtitle": f"Show {of}", "season": season, "episode": number, "file": f"{folder}{of}/{season}x{number}.mkv",
            "art": {}, "playcount": 0, "resume": NEW, "lastplayed": "", "runtime": 600, **more}


def in_library(kodi, name, state, folders=None):
    return {one.get("movieid", one.get("tvshowid")) for one in library.items(kodi.call, name, [], state, folders or {})}


# --- without own libraries


def told_apart(film, folders):
    """Whether Movies hold a film, told without Kodi."""
    path = category_paths.normalized_path(category_paths.first_file(film["file"]))
    roots = [category_paths.normalized_path(root) for root in category_paths.roots(folders.get("movies", []))]
    return not roots or any(path == root or path.startswith(root + "/") for root in roots)


def test_without_own_libraries_movies_have_every_film_or_those_in_their_folders():
    random, seen = Random(49), {"movies": 0, "": 0}
    for turn, folders in enumerate(CHOICES * 3):
        films = [film(number, one["path"], *one["tags"]) for number, one in enumerate(titles(random))]
        hidden = ["movies"] if random.random() < .3 else []
        state, kodi = {**usual(), "hidden": hidden}, FakeKodi(films)
        found = {one["movieid"]: one["lexmedia_library"] for one in library.placed(kodi.call, "movies", ["title"], state, folders)}
        for one in films:
            due = "movies" if told_apart(one, folders) and not hidden else ""
            seen[due] += 1
            assert found.get(one["movieid"], "") == due, (one, folders, hidden)
        kept = {row["dbid"] for row in continue_watching.collect(kodi.call, state, folders)}
        assert len(kept) == min(len(found), continue_watching.LIMIT) and kept <= {*found}
    assert min(seen.values()) > 500, seen


def test_a_title_of_a_hidden_library_takes_no_place_in_continue_watching():
    films = [*(film(number, "/films/", "Kids") for number in range(100, 130)), film(1)]
    assert [row["dbid"] for row in continue_watching.collect(FakeKodi(films).call, libraries.set_hidden("own1", with_own(("movies", "tags", ["Kids"])), True), {})] == [1]


# --- continue watching


def test_continue_watching_has_what_a_visible_library_holds_and_a_hidden_one_does_not():
    random, some = Random(7), {"kept": 0, "gone": 0}
    for _ in range(300):
        _, state = some_libraries(random)
        for name in libraries.in_order(state):
            if random.random() < .3:
                state = libraries.set_hidden(name, state, True)
        folders = random.choice(CHOICES)
        films = [film(number, one["path"], *one["tags"], genre=one["genres"]) for number, one in enumerate(titles(random)[:12])]
        found = {row["dbid"] for row in continue_watching.collect(FakeKodi(films).call, state, folders)}
        wanted = {one["movieid"] for one in films
                  if any(holds(libraries.rules(name, state, folders), {"path": category_paths.file_folder(one["file"]), "tags": one["tag"], "genres": one["genre"]}) for name in libraries.visible_of("movies", state))}
        assert found == wanted
        some["kept"] += len(found)
        some["gone"] += len(films) - len(found)
    assert min(some.values()) > 300, some


ANIME = with_own(("shows", "tags", ["Anime"]))
SHOWS = [show(1), show(2, "/shows/", "Anime")]
EPISODES = [episode(number, of, playcount=int(number == 1)) for of in (1, 2) for number in (1, 2, 3)]


@pytest.mark.parametrize("half_way", [False, True])
@pytest.mark.parametrize("hidden, left", [((), {1, 2}), (("own1",), {1}), (("shows",), {2}), (("shows", "own1"), set())])
def test_only_shows_of_visible_libraries_offer_an_episode(hidden, left, half_way):
    kodi = FakeKodi(shows=SHOWS, episodes=[{**one, "resume": BEGUN if half_way and one["episode"] == 2 else NEW} for one in EPISODES])
    rows = continue_watching.collect(kodi.call, {**ANIME, "hidden": [*hidden]}, {})
    assert {row["dbid"] for row in rows} == {of * 100 + 2 for of in left}
    assert left or not [method for method, _ in kodi.asked if method != "VideoLibrary.GetMovies"], "nobody is asked about shows when none can be seen"


@pytest.mark.parametrize("state", [with_own(), with_own(("movies", "tags", ["Kids"])), libraries.set_hidden("movies", with_own(("movies", "tags", ["Kids"])), True)], ids=["alone", "beside", "only"])
def test_a_film_that_was_not_begun_is_not_offered(state):
    kodi = FakeKodi([film(1, "/films/", "Kids"), {**film(2, "/films/", "Kids"), "resume": NEW}], shows=SHOWS, episodes=EPISODES)
    assert [row["dbid"] for row in continue_watching.collect(kodi.call, state, {}) if row["dbtype"] == "movie"] == [1]
    assert "VideoLibrary.GetTVShows" not in [method for method, _ in kodi.asked], "every show can be seen"


def test_continue_watching_asks_once_which_shows_can_be_seen():
    kodi = FakeKodi(shows=SHOWS, episodes=EPISODES)
    many = with_own(*(("shows", "tags", [f"tag {number}"]) for number in range(7)), ("shows", "tags", ["Anime"]))
    continue_watching.collect(kodi.call, {**many, "hidden": ["own3"]}, {"shows": ["/shows/"]})
    assert [method for method, _ in kodi.asked].count("VideoLibrary.GetTVShows") == 2, "those that can be seen, and those that the folders of Shows leave whole"


def test_an_episode_outside_the_folders_of_shows_is_offered_only_by_an_own_library():
    episodes = [episode(1, of, playcount=1) for of in (1, 2)] + [episode(2, of, "/elsewhere/") for of in (1, 2)] + [episode(3, 1)]
    kodi = FakeKodi(shows=SHOWS, episodes=episodes)
    assert {row["dbid"] for row in continue_watching.collect(kodi.call, ANIME, {"shows": ["/shows/"]})} == {103, 202}


def test_home_is_told_how_many_titles_each_library_holds_and_nothing_of_one_that_is_gone(area, monkeypatch):
    home = area.module.area_home
    area.library.video = {"Movie": [film(1), film(2, "/films/", "Kids"), film(3, "/films/", "Kids")], "TVShow": SHOWS, "Episode": []}
    monkeypatch.setattr(home.xbmc, "getInfoLabel", lambda _: "", raising=False)
    libraries_are(monkeypatch, home, state=with_own(("movies", "tags", ["Kids"]), ("shows", "tags", ["Anime"])))
    home.tell_titles()
    told = {name: area.props.get(f"held.{name}", "").partition("-")[0] for name in library.LIBRARIES}
    assert {name: total for name, total in told.items() if total} == {"movies": "1", "own1": "2", "shows": "1", "own2": "1"}
    libraries_are(monkeypatch, home)
    home.tell_titles()
    assert area.props["held.own1"] == "" and area.props["held.movies"].startswith("3-")


# --- the search


@pytest.fixture
def searching(area, monkeypatch):
    def over(state, folders=None, movies=(), shows=(), episodes=()):
        area.library.video = {"Movie": [*movies], "TVShow": [*shows], "Episode": [*episodes]}
        libraries_are(monkeypatch, area.module, folders, state)
        area.library.asked.clear()
        assert area.module.show_results("cat")
        rows = [{field: area.props.get(f"r.{at}.{field}", "") for field in ("kind", "name", "where")} for at in range(area.module.search.ROWS)]
        return {(row["kind"], row["name"]): row["where"] for row in rows if row["kind"] in ("movie", "tvshow", "episode")}
    return over


def test_a_line_of_the_search_names_the_first_library_that_holds_the_title(searching):
    state = with_own(("movies", "tags", ["Kids"]), ("movies", "folders", ["/films/new/"]), ("shows", "tags", ["Anime"]))
    state = libraries.rename("own1", state, "Für Kinder")
    films = [film(1, title="Cat 1"), film(2, "/films/", "Kids", title="Cat 2"), film(3, "/films/new/", title="Cat 3"), film(4, "/films/new/", "Kids", title="Cat 4")]
    shows = [show(1, title="Cat show 1"), show(2, "/shows/", "Anime", title="Cat show 2")]
    episodes = [{**episode(1, of), "title": f"Cat episode {of}"} for of in (1, 2)]
    found = searching(state, movies=films, shows=shows, episodes=episodes)
    assert found == {("movie", "Cat 1"): "Movies", ("movie", "Cat 2"): "Für Kinder", ("movie", "Cat 3"): "new", ("movie", "Cat 4"): "Für Kinder",
                     ("tvshow", "Cat show 1"): "TV shows", ("tvshow", "Cat show 2"): "Anime", ("episode", "Cat episode 1"): "TV shows", ("episode", "Cat episode 2"): "Anime"}
    turned = libraries.move("own2", state, -1)
    assert libraries.of_kind("movies", turned) == ["movies", "own2", "own1"] and searching(turned, movies=films)["movie", "Cat 4"] == "new"


def test_a_hidden_library_wins_in_the_search_as_everywhere(searching):
    state = libraries.set_hidden("own1", with_own(("movies", "tags", ["Adult"]), ("movies", "tags", ["Comedies"]), ("shows", "tags", ["Adult"])), True)
    state = libraries.set_hidden("own3", state, True)
    films = [film(1, "/films/", "Adult", "Comedies", title="Cat both"), film(2, "/films/", "Comedies", title="Cat comedy"), film(3, "/films/", "Adult", title="Cat adult")]
    shows = [show(1, "/shows/", "Adult", title="Cat show")]
    cast = [{"name": "Cat Actress", "thumbnail": ""}]
    found = searching(state, movies=[{**one, "cast": cast} for one in films], shows=shows, episodes=[{**episode(1, 1), "title": "Cat episode"}])
    assert found == {("movie", "Cat comedy"): "Comedies"}


def test_people_come_only_from_titles_that_can_be_seen(searching, area):
    state = libraries.set_hidden("own1", with_own(("movies", "tags", ["Adult"])), True)
    searching(state, movies=[film(1, "/films/", "Adult", title="Cat", cast=[{"name": "Cat Hidden", "thumbnail": ""}]), film(2, title="Mill", cast=[{"name": "Cat Seen", "thumbnail": ""}])])
    assert shown(area, "person") == ["Cat Seen"]


def test_the_results_go_with_the_list_and_the_names_are_asked_again(searching, area):
    films = [film(1, "/films/", "Kids", title="Cat 1")]
    own = with_own(("movies", "tags", ["Kids"]))
    assert searching(own, movies=films) == {("movie", "Cat 1"): "Kids"} and area.module.up_to_date("cat")
    for state, where in ((libraries.rename("own1", own, "Mine"), {("movie", "Cat 1"): "Mine"}), (libraries.set_hidden("own1", own, True), {}), (libraries.delete("own1", own), {("movie", "Cat 1"): "Movies"})):
        before = area.module.search_key("cat")
        assert searching(state, movies=films) == where and area.module.search_key("cat") != before


@pytest.mark.parametrize("own, questions", [(0, 2), (8, 12)])
def test_the_search_asks_little_of_a_large_library(area, monkeypatch, own, questions):
    """5000 films and 500 shows. Each library is asked for numbers alone, once while the search is open."""
    films = [film(number, "/films/some folder with a name/", *(["tag 1"] if number % 10 == 0 else []), title=f"Cat {number}", cast=[{"name": f"Actor {number % 900}", "thumbnail": ""}] * 5) for number in range(5000)]
    state = with_own(*(("movies" if number % 2 else "shows", "tags", [f"tag {number}"]) for number in range(own)))
    area.library.video = {"Movie": films, "TVShow": [show(number, title=f"Cat {number}") for number in range(500)], "Episode": []}
    answers, call = [], area.module.kodi.call

    def counted(method, params):
        answer = call(method, params)
        if method in ("VideoLibrary.GetMovies", "VideoLibrary.GetTVShows"):
            answers.append((bool(params["properties"]), len(json.dumps(answer))))
        return answer
    monkeypatch.setattr(area.module.kodi, "call", counted)
    libraries_are(monkeypatch, area.module, state=state, hidden={"hide_music", "hide_radio"})
    area.module.found_for("cat")
    area.module.found_for("ca")
    names, numbers = (sum(size for has_fields, size in answers if has_fields is wanted) for wanted in (True, False))
    assert len(answers) == questions and numbers < names / 5, (len(answers), names, numbers)


# --- a scan


def scanned(area, monkeypatch, state, name, folders=None, **held):
    from lexmedia import video_scan
    kodi = FakeKodi(sources=("/films/", "/kids/", "/shows/"), **held)
    monkeypatch.setattr(video_scan.kodi, "call", kodi.call)
    libraries_are(monkeypatch, video_scan, folders, state)
    return video_scan.folders(name)


def test_a_library_of_folders_is_scanned_in_them_and_one_of_tags_wherever_its_kind_is(area, monkeypatch):
    state = with_own(("movies", "folders", ["/kids/", "smb://nas/more/"]), ("movies", "tags", ["Comedies"]), ("shows", "tags", ["Anime"]))
    held = {"movies": (film(1), film(2, "/kids/")), "episodes": (episode(1, 1),)}
    look = lambda name, folders=None: scanned(area, monkeypatch, state, name, folders, **held)
    assert look("own1") == ["/kids/", "smb://nas/more/"]
    assert look("movies") == ["/films/"], "the folders of the first one are looked through for that one"
    assert look("own2") == look("own2", {"movies": ["/films/new/"]}) == ["/films/", "/kids/"], "a film with the tag can lie among those too"
    assert look("own3") == look("shows") == ["/shows/"]
    assert look("own3", {"shows": ["/shows/new/"]}) == ["/shows/"]


def test_a_library_that_is_deleted_while_it_waits_for_its_scan_holds_nobody_up(area, monkeypatch):
    assert scanned(area, monkeypatch, usual(), "own1") == [] == scanned(area, monkeypatch, usual(), "all")


# --- the folders, play in order, shuffle, genres


@pytest.fixture
def opened(area, monkeypatch):
    """The page of a library over these titles. `played` are the files of the last playlist."""
    area.played = []
    monkeypatch.setattr(area.module, "start_playlist", lambda files, *_, **__: area.played.append(files))
    monkeypatch.setattr(area.module, "nothing_to_play", lambda: area.played.append(None))

    def over(state, name, folders=None, movies=(), shows=(), episodes=()):
        area.library.video = {"Movie": [*movies], "TVShow": [*shows], "Episode": [*episodes]}
        libraries_are(monkeypatch, area.module, folders, state)
        monkeypatch.setattr(area.module, "current_library", lambda: name)

        def call(method, params):
            if method == "Files.GetSources":
                return {"sources": [{"file": source, "label": source.strip("/")} for source in ("/films/", "/shows/", "/elsewhere/")]}
            return area.library.call(method, {field: value for field, value in params.items() if field != "sort"})
        monkeypatch.setattr(area.module.kodi, "call", call)
        return area.module
    return over


TWO_FOLDERS = [*(episode(number, 2) for number in (3, 1)), episode(2, 2, "/elsewhere/")]


def test_an_own_library_of_shows_has_folders_play_in_order_shuffle_and_genres_like_shows(opened, area):
    shows = [show(1, genre=["Crime"]), show(2, "/shows/", "Anime", genre=["Drama"])]
    module = opened(ANIME, "own1", {"shows": ["/shows/"]}, shows=shows, episodes=[episode(1, 1), *TWO_FOLDERS])
    files = [f"{folder}2/1x{number}.mkv" for number, folder in ((1, "/shows/"), (2, "/elsewhere/"), (3, "/shows/"))]
    assert sorted(module.source_paths("own1")) == sorted(files) and module.source_paths("shows") == ["/shows/1/1x1.mkv"]
    held = module.held_folders("own1")
    assert [(tile.kind, tile.name) for tile in held.tiles(held.node("/elsewhere/", ""))] == [("tvshow", "Show 2")]
    module.play_files("own1", files[::-1], False)
    module.shuffle("library")
    assert area.played[0] == files and sorted(area.played[1]) == sorted(files)
    module.genres()
    assert area.props["genre.library"] == "own1" and area.props["genre.0.name"] == "Drama" and not area.props.get("genre.1.name")


def test_an_own_library_of_films_has_only_its_films(opened, area):
    state = with_own(("movies", "tags", ["Kids"]), ("movies", "tags", ["Fun"]))
    films = [film(1), film(2, "/films/", "Kids", genre=["Family"]), film(10, "/films/", "Kids", "Fun")]
    module = opened(state, "own1", movies=films)
    assert module.source_paths("own1") == ["/films/2.mkv", "/films/10.mkv"] and module.source_paths("movies") == ["/films/1.mkv"] and module.source_paths("own2") == ["/films/10.mkv"]
    module.play_files("own1", ["/films/10.mkv", "/films/2.mkv"], False)
    module.shuffle("library")
    assert area.played == [["/films/2.mkv", "/films/10.mkv"]] * 2


def test_a_library_that_is_gone_has_nothing_and_not_everything(opened, area):
    module = opened(usual(), "own1", movies=[film(1)], shows=[show(1)], episodes=[episode(1, 1)])
    assert module.source_paths("own1") == [] == module.held_folders("own1").files(module.held_folders("own1").first)
    module.shuffle("library")
    module.genres()
    assert area.played == [[]] and not area.props.get("genre.0.name")
    assert not [method for method, _ in area.asked if method.startswith("VideoLibrary.")]


@pytest.mark.parametrize("hidden, opens", [((), "movies"), (("movies",), "own1"), (("movies", "own1"), "movies")])
def test_an_address_of_kodi_opens_the_first_visible_library_of_its_kind(opened, area, hidden, opens):
    state = {**with_own(("movies", "tags", ["Kids"])), "hidden": [*hidden]}
    module = opened(state, "movies")
    module.instead("videodb://movies/titles/")
    module.instead("videodb://tvshows/titles/")
    assert [one for one in area.builtins if one.startswith("Skin.")] == [f"Skin.SetString(library,{opens})", "Skin.SetString(library,shows)"]


# --- the page of a show


CHOSEN = {"shows": ["/shows/"]}


@pytest.fixture
def page(opened, area, monkeypatch):
    """The page of a show, and what its list asks Kodi for."""
    variable = re.search(r'<variable name="LM_EpisodesPath">\s*<value condition="([^"]+)">([^<]+)</value>\s*<value[^>]*>([^<]+)</value>', INCLUDES.read_text(encoding="utf-8"))

    def filled(text):
        return re.sub(r"\$INFO\[Window\(home\)\.Property\(lm\.([\w.]+)\)\]", lambda found: str(area.props.get(found[1], "")), text)

    def over(number, state, folders=None, shows=SHOWS, episodes=EPISODES):
        module = opened(state, "shows", folders, shows=shows, episodes=episodes)
        monkeypatch.setattr(module.kodi, "ask", lambda method, params: (module.kodi.call(method, params), ""))
        monkeypatch.setattr(module, "describe_similar", lambda *_: None)
        monkeypatch.setattr(module, "stack", lambda: [{"kind": "tvshow", "id": number}])
        monkeypatch.setattr(module.xbmc, "getLocalizedString", str, raising=False)
        area.props.clear()
        module.describe({"kind": "tvshow", "id": number}, module.put)
        assert "lm.season.scope" in variable[1] and "lm.scope" not in variable[0]
        area.address = filled(variable[2] if area.props["season.scope"] else variable[3])
        return module

    def listed():
        """The episodes that Kodi finds under the address."""
        place, _, rules = area.address.partition("?xsp=")
        show_id, season = re.fullmatch(r"videodb://tvshows/titles/(\d+)/(\d+)/", place).groups()
        rule = json.loads(unquote(rules))["rules"] if rules else {}
        return [one["episodeid"] for one in area.library.call("VideoLibrary.GetEpisodes", {"tvshowid": int(show_id), "season": int(season), "filter": rule, "properties": []})["episodes"]]
    area.opened, area.listed = over, listed
    return area


@pytest.mark.parametrize("folders", [{}, CHOSEN, {"shows": ["/nothing here/"]}])
@pytest.mark.parametrize("state", [ANIME, {**ANIME, "hidden": ["own1"]}, with_own(("shows", "folders", ["/shows/2/"]))])
def test_the_page_of_a_show_in_an_own_library_has_all_its_episodes(page, state, folders):
    module = page.opened(2, state, folders, episodes=[*TWO_FOLDERS, episode(1, 1)])
    assert page.listed() == [203, 201, 202] and page.props["season"] == "1" and page.props["p.file"] == "/shows/2/1x1.mkv" and not page.props["p.empty"]
    assert "?" not in page.address
    assert module.files_in(module.page_files()) == module.season_files({"tvshowid": 2, "season": 1}, 0) == ["/shows/2/1x3.mkv", "/shows/2/1x1.mkv", "/elsewhere/2/1x2.mkv"]
    assert len(module.show_files(2)) == 3


def test_a_show_in_the_built_in_shows_is_cut_down_to_its_chosen_folders_as_ever(page):
    episodes = [episode(1, 1, playcount=1), episode(2, 1, "/elsewhere/"), episode(3, 1), episode(1, 1, "/elsewhere/", season=2), episode(1, 2)]
    for state in (usual(), ANIME):
        module = page.opened(1, state, CHOSEN, episodes=episodes)
        assert page.listed() == [101, 103] and page.props["p.file"] == "/shows/1/1x3.mkv"
        assert unquote(page.address.partition("?xsp=")[2]) == '{"rules":{"and":[{"field":"path","operator":"startswith","value":["/shows/"]}]},"type":"episodes"}'
        assert module.show_files(1) == ["/shows/1/1x1.mkv", "/shows/1/1x3.mkv"]


@pytest.mark.parametrize("state, folders", [(ANIME, {}), (ANIME, {"movies": ["/films/"]}), (usual(), {}), (usual(), CHOSEN)])
def test_the_page_asks_nothing_more_unless_folders_and_own_libraries_of_shows_meet(page, state, folders):
    page.opened(1, state, folders)
    page.library.asked.clear()
    page.module.show_files(1)
    assert [method for method, _ in page.library.asked] == ["VideoLibrary.GetEpisodes"]


@pytest.mark.parametrize("state, number, marked", [(ANIME, 2, {201, 202, 203}), (ANIME, 1, {101}), (usual(), 2, {201, 203})])
@pytest.mark.parametrize("kind", ["tvshow", "season"])
def test_marks_reach_the_episodes_that_the_page_has(page, monkeypatch, kind, state, number, marked):
    module = page.opened(number, state, CHOSEN, episodes=[*TWO_FOLDERS, episode(1, 1), episode(2, 1, "/elsewhere/")])
    monkeypatch.setattr(module, "changed", lambda: None)
    monkeypatch.setattr(module, "playlist_notice", lambda *_: None)
    monkeypatch.setattr(module, "details", lambda kind, ident: {"tvshowid": number, "season": 1})
    seen, call = set(), module.kodi.call
    monkeypatch.setattr(module.kodi, "call", lambda method, params: seen.add(params["episodeid"]) if method == "VideoLibrary.SetEpisodeDetails" else call(method, params))
    module.mark(kind, number, True)
    assert seen == marked


# --- a library that is hidden meanwhile


def test_the_page_of_a_film_stays_when_its_library_is_hidden_and_the_rows_of_home_leave_it_out(opened, area, monkeypatch):
    state = libraries.set_hidden("own1", with_own(("movies", "tags", ["Kids"])), True)
    module = opened(state, "movies", movies=[film(1, "/films/", "Kids", mpaa="", ratings={}, plot="", studio=[], trailer="", director=[], set="", setid=0, runtime=60, playcount=0, streamdetails={})])
    monkeypatch.setattr(module.kodi, "ask", lambda method, params: (module.kodi.call(method, params), ""))
    module.describe({"kind": "movie", "id": 1}, module.put)
    assert area.props["p.name"] == "Film 1" and not area.props["p.failed"] and area.props["p.file"] == "/films/1.mkv"
    assert continue_watching.collect(module.kodi.call, state, {}) == []
