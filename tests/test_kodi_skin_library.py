"""The logic of the library, the pages of the titles, the item menu and the search of the Kodi skin."""
import json
import sys
from pathlib import Path
from urllib.parse import unquote

import pytest

SKIN = Path(__file__).parents[1] / "kodi-skin"
sys.path[:0] = [str(SKIN), str(SKIN / "script/resources/lib")]

from lexmedia import filter_rows, library, menu, search, titles, wrap  # noqa: E402


@pytest.fixture(scope="module")
def built():
    from builder.areas import library as built
    return built


@pytest.fixture(scope="module")
def faces():
    from builder.assemble import widths
    return {name: wrap.Face(table) for name, table in widths().items()}


def test_filters_become_rules_kodi_understands():
    chosen = {"unwatched": "yes", "genre": ["драма", "боевик"], "year": ["1999"], "tag": []}
    assert library.rules(chosen) == [
        {"field": "playcount", "operator": "is", "value": ["0"]},
        {"field": "genre", "operator": "is", "value": ["драма", "боевик"]},
        {"field": "year", "operator": "is", "value": ["1999"]}]
    assert library.count(chosen) == 3


def test_a_fragment_continues_the_list_of_rules_and_survives_an_address():
    part = library.fragment({"genre": ["Боевик & Приключения"]})
    assert "&" not in part
    assert json.loads('[{"first":1}' + unquote(part) + "]")[1]["value"] == ["Боевик & Приключения"]
    assert library.fragment({}) == ""


def test_yes_or_no_steps_round_and_values_toggle():
    chosen = {}
    seen = []
    for _ in range(3):
        chosen = library.stepped(chosen, "unwatched", 1)
        seen.append(chosen["unwatched"])
    assert seen == ["yes", "no", ""]
    assert library.stepped({}, "unwatched", -1)["unwatched"] == "no"
    assert library.toggled({"genre": ["a"]}, "genre", "a") == {"genre": []}
    assert library.toggled({"genre": ["a"]}, "genre", "b") == {"genre": ["a", "b"]}


def test_films_are_partitioned_by_tag_shows_are_not():
    assert library.question("movies", ["title"])[1]["filter"] == {"field": "tag", "operator": "isnot", "value": "Cartoons"}
    assert library.question("cartoons", ["title"])[1]["filter"] == {"field": "tag", "operator": "is", "value": "Cartoons"}
    assert library.question("shows", ["title"]) == ("VideoLibrary.GetTVShows", {"properties": ["title"]}, "tvshows")


def test_addresses_hold_whole_names():
    address = library.person_address('Ким "Ли" & Со')
    assert address.startswith("videodb://movies/titles/?xsp=") and "&" not in address
    asked = json.loads(unquote(address.split("xsp=")[1]))
    assert asked["type"] == "movies" and [rule["field"] for rule in asked["rules"]["or"]] == ["actor", "director"]
    assert asked["rules"]["or"][0]["value"] == ['Ким "Ли" & Со']


def test_genre_tiles_take_pictures_of_their_own_while_there_are_any():
    found = [{"genre": ["драма", "ужасы"], "art": {"fanart": "one"}}, {"genre": ["ужасы"], "art": {"fanart": "two"}}, {"genre": ["вестерн"], "art": {}}]
    tiles = {tile["label"]: tile["picture"] for tile in library.genre_tiles(found)}
    assert tiles == {"вестерн": "", "драма": "one", "ужасы": "two"}
    assert library.accent("драма") == library.accent("драма") != library.accent("ужасы")


def test_filter_page_rows():
    say, offered = filter_rows.texts("en"), {"genre": ["a", "b"], "year": [], "mpaa": ["Rated R"], "tag": [str(n) for n in range(20)]}
    assert [row["key"] for row in filter_rows.root({}, offered, say)] == ["unwatched", "genre", "mpaa", "tag"]
    assert filter_rows.root({"genre": ["a"]}, offered, say)[0]["kind"] == "clear"
    assert [row["value"] for row in filter_rows.root({"genre": ["a"]}, offered, say) if row["key"] == "genre"] == ["1 selected"]
    assert [row["checked"] for row in filter_rows.values("genre", {"genre": ["b"]}, offered, say)] == [False, False, False, True]
    assert filter_rows.values("mpaa", {}, offered, say)[2]["label"] == "R"
    assert filter_rows.values("tag", {}, offered, say)[2]["kind"] == "search"
    assert len(filter_rows.values("tag", {}, offered, say, "19")) == 4


def test_presses_in_the_filter_panel():
    row = filter_rows.row
    assert filter_rows.pressed({"genre": ["a"]}, "", row("clear", "", kind="clear")) == {}
    assert filter_rows.pressed({"genre": ["a"], "year": ["1"]}, "genre", row("", "", kind="all")) == {"year": ["1"]}
    assert filter_rows.pressed({}, "genre", row("a", "", kind="value")) == {"genre": ["a"]}


def test_text_is_cut_to_lines_that_fit(faces):
    text = "Мэтт Хейген - молодой актёр из Готэма, который сумел пройти путь от трудного детства до стремительного успеха " * 4
    lines, missing = wrap.cut(faces["Regular"], text, 14, 720, 3, 1.032)
    assert missing and len(lines) == 3 and lines[-1].endswith("…")
    assert all(faces["Regular"].width(line, 14, 1.032) <= 720 for line in lines)
    assert wrap.cut(faces["Regular"], "Коротко.", 14, 720, 3) == (["Коротко."], False)
    assert wrap.cut(faces["Regular"], "", 14, 720, 3) == ([], False)


def test_facts_of_a_film():
    film = {"movieid": 1, "year": 2026, "mpaa": "Rated R", "runtime": 6480, "genre": ["a", "b", "c", "d"], "studio": ["DC"], "director": ["X", "Y"],
            "ratings": {"imdb": {"rating": 7.66}, "tomatometerallcritics": {"rating": 77}}}
    assert titles.info_line(film, titles.texts("ru")) == "2026 · R · 1 ч 48 мин · a · b · c"
    assert titles.scores(film) == ("7.7", "77%")
    assert titles.facts(film, titles.texts("en")) == [("Studio", "DC"), ("Directors", "X, Y"), ("Rating", "R")]
    assert titles.facts({}, titles.texts("en")) == []
    assert titles.length(7200, titles.texts("en")) == "2 h"


def test_streams():
    say = titles.texts("en")
    details = {"video": [{"codec": "hevc", "width": 3840, "height": 1600, "hdrtype": "dolbyvision"}], "audio": [{"codec": "ac3", "channels": 6, "language": "rus"}]}
    assert titles.picture_line(details) == ["4K", "HEVC", "Dolby Vision"]
    assert titles.sound_line(details, str.upper, str.upper, lambda count: f"{count}ch") == "RUS · AC3 · 6ch"
    assert titles.picture_line({}) == [] and titles.sound_line({}, str, str, str) == ""
    assert say["off"] == "Off"


def test_similar_titles_share_a_genre_and_the_collection_leads():
    one = {"id": 1, "title": "One", "genre": ["драма", "боевик"], "year": 2000, "set": "S"}
    others = [one, {"id": 2, "title": "Far", "genre": ["семейный"], "year": 2000}, {"id": 3, "title": "Near", "genre": ["драма", "боевик"], "year": 2001},
              {"id": 4, "title": "Next", "genre": ["драма", "боевик"], "year": 2003, "set": "S"}]
    assert [item["id"] for item in titles.similar(one, others, "id")] == [4, 3]


def episode(season, number, playcount=0, position=0, lastplayed=""):
    return {"season": season, "episode": number, "playcount": playcount, "resume": {"position": position}, "lastplayed": lastplayed}


@pytest.mark.parametrize("episodes, wanted", [
    ([episode(1, 1), episode(1, 2)], (1, 1)),
    ([episode(0, 1), episode(1, 1)], (1, 1)),
    ([episode(1, 1, 1), episode(1, 2)], (1, 2)),
    ([episode(1, 1), episode(1, 2, 1), episode(2, 1)], (2, 1)),
    ([episode(1, 1, 1), episode(1, 2, 0, 60, "2"), episode(1, 3, 0, 60, "1")], (1, 2)),
    ([episode(1, 1, 1), episode(1, 2, 1)], (1, 1)),
    ([episode(1, 1, 1), episode(1, 2, 1, 60, "2"), episode(1, 3)], (1, 3))])
def test_the_episode_to_open_on(episodes, wanted):
    found = titles.next_episode(episodes)
    assert (found["season"], found["episode"]) == wanted


def test_a_show_without_episodes_has_no_next_one():
    assert titles.next_episode([]) is None


def test_state_of_a_season():
    assert titles.season_state({"episode": 10, "watchedepisodes": 10}) == "watched"
    assert titles.season_state({"episode": 10, "watchedepisodes": 3}) == "30"
    assert titles.season_state({"episode": 10, "watchedepisodes": 0}) == titles.season_state({}) == ""


def test_pages_pile_up_and_remember_the_focus():
    pile = titles.pushed([], titles.page_of("movie", "7"), [50, 3])
    assert pile == [{"kind": "movie", "id": 7}]
    pile = titles.pushed(pile, titles.page_of("person", "Киану Ривз"), [880, 2])
    assert pile == [{"kind": "movie", "id": 7, "focus": [880, 2]}, {"kind": "person", "id": "Киану Ривз"}]
    assert titles.page_of("season", "7") is None and titles.page_of("movie", "") is None


def test_counted_titles():
    assert [titles.counted(number, "ru") for number in (1, 4, 11, 22, 104)] == ["1 название", "4 названия", "11 названий", "22 названия", "104 названия"]
    assert titles.counted(1, "en", "item") == "1 item" and titles.counted(3, "en", "item") == "3 items"


def test_search_ranks_and_ignores_case_and_yo():
    found = [{"title": name} for name in ("Старая матрица", "Матрица: Революция", "Матрица", "Гематрия", "Зелёная миля")]
    assert [item["title"] for item in search.best("матри", found, lambda item: (item["title"],))] == ["Матрица: Революция", "Матрица", "Старая матрица", "Гематрия"]
    assert search.best("МАТРИЦА", found, lambda item: (item["title"],))[0]["title"] == "Матрица"
    assert search.best("зеленая", found, lambda item: (item["title"],)) == [{"title": "Зелёная миля"}]
    assert search.best(" ", found, lambda item: (item["title"],)) == []


def test_search_people_come_once_with_a_portrait():
    films = [{"cast": [{"name": "Киану Ривз"}, {"name": "Другой"}]}, {"cast": [{"name": "Киану Ривз", "thumbnail": "p"}]}]
    assert search.people("рив", films) == [{"name": "Киану Ривз", "thumbnail": "p", "films": 2}]


def test_search_groups_and_chips():
    found = {"movies": [1, 2], "people": [3], "songs": []}
    assert search.grouped(found) == [("movies", True, 1), ("movies", False, 2), ("people", True, 3)]
    assert search.grouped(found, "people") == [("people", True, 3)]
    assert search.present(found) == ["movies", "people"]
    assert len(search.grouped({"movies": list(range(99)), "songs": list(range(99))}, "movies")) == search.ROWS


def test_the_skin_draws_as_many_results_as_the_script_gives(built):
    assert built.RESULTS == search.ROWS


@pytest.mark.parametrize("item, kind, place, wanted", [
    ({}, "movie", "", ["play", "watched", "rate", "addto", "file", "edit", "quicktag", "match", "delete"]),
    ({"resume": {"position": 5}, "trailer": "t", "playcount": 1}, "movie", "", ["beginning", "unwatched", "rate", "forget", "trailer", "addto", "file", "edit", "quicktag", "match", "delete"]),
    ({"resume": {"position": 5}}, "movie", "page", ["beginning", "rate", "forget", "addto", "file", "edit", "quicktag", "match", "delete"]),
    ({}, "episode", "", ["play", "watched", "rate", "series", "addto", "file", "edit", "delete"]),
    ({}, "tvshow", "", ["watched", "rate", "shuffle", "addto", "edit", "quicktag", "match"])])
def test_the_menu_shows_what_applies(item, kind, place, wanted):
    assert menu.entries(item, kind, place) == wanted


def test_menu_texts_exist_in_both_languages():
    assert menu.TEXT["en"].keys() == menu.TEXT["ru"].keys()
    assert filter_rows.TEXT["en"].keys() == filter_rows.TEXT["ru"].keys()
    assert search.TEXT["en"].keys() == search.TEXT["ru"].keys() == set(search.KINDS)


def test_marking_takes_the_place_back_to_the_start():
    assert menu.watched_call("movie", 5, True) == ("VideoLibrary.SetMovieDetails", {"movieid": 5, "playcount": 1, "resume": {"position": 0, "total": 0}})
    assert menu.forget_call("episode", 5)[1] == {"episodeid": 5, "resume": {"position": 0, "total": 0}}


def test_file_sizes():
    assert menu.size(913 * 1024 ** 2, "ru") == "913 МиБ" and menu.size(24051816858, "en") == "22.4 GiB" and menu.size(24051816858, "ru") == "22,4 ГиБ"


def test_cards_of_the_grid_have_the_sizes_of_the_original(built):
    assert [round(1.5 * value) for value in built.card(1, True)] == [256, 384] and [round(1.5 * value) for value in built.card(1, False)] == [266, 399]
    assert [round(1.5 * built.step(density, True)) for density in range(1, 6)] == [507, 717, 687, 687, 897]


def test_page_ways_lead_to_the_season_chips_only_when_a_season_is_there(built):
    ways = {name: steps for name, _, steps in built.page_ways()}
    for name in ("Below_title", "Above_similar", "Above_cast", "Above_facts"):
        assert [when for control, when in ways[name] if control == 820] == ["$EXP[lm_has_seasons]"]
    assert [control for control, _ in ways["Above_similar"]] == [875, 880, 860, 820]


def test_down_from_the_buttons_leads_to_the_episodes_of_a_show_without_season_chips(built):
    below = next(steps for name, _, steps in built.page_ways() if name == "Below_title")
    assert below[:3] == ((820, "$EXP[lm_has_seasons]"), (860, "$EXP[lm_has_episodes]"), (880, "$EXP[lm_has_cast]"))


def test_every_cyrillic_letter_stands_under_one_latin_one(built):
    letters = "".join(built.CYRILLIC.values())
    assert sorted(letters) == sorted(set("АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЫЭЮЯ"))
    assert json.loads(f"[{built.titles_with('C')}]") == ["C", "Ц", "Ч", "ц", "ч"]


def test_custom_windows_load_from_both_canvases_without_a_clash():
    from builder.assemble import STAND_IN, stand_in
    assert stand_in('<window type="window" id="1140">\n<control id="50">') == f'<window type="window" id="{1140 + STAND_IN}">\n<control id="50">'


def test_music_is_found_by_the_names_of_folders_and_files(tmp_path):
    for name in ("Album of Cats/01. Cat Stevens - Wild World.mp3", "Metal/Motorhead - Ace.mp3", "Metal/Dio - Cat Dance.mp3", "Radio/Station/Cat - Cut.mp3", "Metal/cat.txt"):
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch()
    from lexmedia import music
    albums, songs = search.music_files("cat", f"{tmp_path}/", music.LocalAccess(str(tmp_path), lambda: True))
    assert [album["title"] for album in albums] == ["Album of Cats"]
    assert [(song["artist"], song["title"]) for song in songs] == [("Cat Stevens", "Wild World"), ("Dio", "Cat Dance")]
    assert search.song_of("/fixtures/Music/Jazz/Solo.mp3")["title"] == "Solo"


def test_place_of_the_specials():
    seasons = [{"season": 2}, {"season": 0}, {"season": 1}]
    assert [one["season"] for one in titles.season_order(seasons)] == [0, 1, 2]
    assert [one["season"] for one in titles.season_order(seasons, "last")] == [1, 2, 0]
    aired = titles.first_aired([{"season": 1, "firstaired": "2001"}, {"season": 1, "firstaired": "2000"}, {"season": 0, "firstaired": "2002"}, {"season": 2, "firstaired": "2004"}])
    assert [one["season"] for one in titles.season_order(seasons, "air", aired)] == [1, 0, 2]


def test_filter_pages_of_text_number_date_and_exclude():
    say, offered = filter_rows.texts("en"), {name: ["x"] for name in filter_rows.PAGES}
    root = {one["key"]: one["value"] for one in filter_rows.root({"title": {"op": "startswith", "text": "A"}, "rating": {"from": "6"}, "dateadded": "!90",
                                                                 "genre": ["a"], "exclude": ["genre"]}, offered, say)}
    assert (root["title"], root["rating"], root["dateadded"], root["genre"]) == ("Begins with: A", "At least 6", "Over 90 days ago", "1 excluded")
    assert [one["kind"] for one in filter_rows.page("genre", {}, offered, say)][:2] == ["all", "exclude"]
    assert [one["kind"] for one in filter_rows.page("year", {}, offered, say)][:2] == ["all", "value"]
    assert [one["key"] for one in filter_rows.page("rating", {}, offered, say)] == ["", "from", "to"]
    assert len(filter_rows.page("lastplayed", {}, offered, say)) == 9
    assert [one["key"] for one in filter_rows.page("title", {}, offered, say)][2:] == list(library.MATCHES)
    row = filter_rows.row
    assert filter_rows.pressed({}, "genre", row("", "", kind="exclude")) == {"exclude": ["genre"]}
    assert filter_rows.excluded({"exclude": ["genre"]}, "genre", False) == {"exclude": []}
    assert filter_rows.pressed({}, "rating", row("to", "", kind="number"), "8") == {"rating": {"to": "8"}}
    assert filter_rows.pressed({}, "title", row("text", "", kind="text"), "war") == {"title": {"text": "war"}}
    assert filter_rows.pressed({"title": {"text": "war"}}, "title", row("isnot", "", kind="match")) == {"title": {"text": "war", "op": "isnot"}}
    assert filter_rows.pressed({"lastplayed": "7"}, "lastplayed", row("!30", "", kind="window")) == {"lastplayed": "!30"}
    assert filter_rows.pressed({"genre": ["a"], "exclude": ["genre"]}, "genre", row("", "", kind="all")) == {}
    assert library.cleaned({"title": {"op": "is"}, "rating": {}, "exclude": ["genre"], "tag": ["t"]}) == {"tag": ["t"]}
    assert library.count({"title": {"op": "is"}, "exclude": ["tag"]}) == 0
