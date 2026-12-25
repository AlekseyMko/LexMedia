"""The name of a page stands in its header from the first picture on, and after Back: the click hands it over and the pile of pages keeps it."""
import json

import pytest
from test_page_asked_last import FILM, SHOW, pages  # noqa: F401 - the fixture

ODD = 'Mother, "May" I (Not) [Ask]? $5 | 7\\'


@pytest.fixture
def written(pages, monkeypatch):  # noqa: F811
    """Every value the name on the page has had, with what was on its way to Kodi at that moment."""
    seen, put = [], pages.module.put

    def noted(name, value):
        put(name, value)
        if name == "p.name":
            seen.append((value, tuple(pages.area.builtins)))

    monkeypatch.setattr(pages.module, "put", noted)
    return seen


def pile(pages):  # noqa: F811
    return json.loads(pages.area.props["pages"] or "[]")


@pytest.mark.parametrize("name", ["Paper Harbor", ODD])
def test_the_name_of_the_click_is_there_before_the_window(pages, written, name):  # noqa: F811
    film, go_on = pages.starts("VideoLibrary.GetMovieDetails", "movie", 1, name=name)
    assert written[0] == (name, ()), "before ActivateWindow"
    assert pages.area.props["p.name"] == name and pile(pages)[-1]["name"] == name
    go_on.set()
    film.join(5)


def test_the_name_never_goes_while_the_page_is_read(pages, written):  # noqa: F811
    """A page is emptied twice: before its window opens and before Kodi's answer is written."""
    pages.module.open_page("movie", 1, name=FILM["title"])
    assert len(written) >= 3 and {name for name, _ in written} == {FILM["title"]}


def test_a_name_that_kodi_corrects_is_kept(pages, written):  # noqa: F811
    pages.module.open_page("movie", 1, name="Paper Harbour")
    assert pages.area.props["p.name"] == FILM["title"] and pile(pages) == [{"kind": "movie", "id": 1, "name": FILM["title"]}]
    written.clear()
    pages.module.describe_again()
    assert {name for name, _ in written} == {FILM["title"]}


def test_after_back_the_page_below_has_its_name_at_once(pages, written):  # noqa: F811
    pages.module.open_page("movie", 1)
    pages.module.open_page("tvshow", 7, name=SHOW["title"])
    written.clear()
    pages.module.back()
    assert {name for name, _ in written} == {FILM["title"]}, "also of a page that was opened without one"


def test_the_name_is_no_part_of_which_page_it_is(pages):  # noqa: F811
    pages.module.open_page("movie", 1, name="Paper Harbour")
    before, done = dict(pages.area.props), list(pages.area.builtins)
    pages.module.open_page("movie", 1, name="Another word for it")
    pages.module.open_page("movie", 1)
    assert (pages.area.props, pages.area.builtins) == (before, done)


def test_a_season_asked_for_on_its_own_page_keeps_the_name(pages, written):  # noqa: F811
    pages.module.open_page("tvshow", 7, name=SHOW["title"])
    written.clear()
    pages.module.open_page("tvshow", 7, season=1)
    assert {name for name, _ in written} == {SHOW["title"]} and len(pile(pages)) == 1


def test_a_page_that_failed_says_what_it_was_opened_with(pages, monkeypatch):  # noqa: F811
    monkeypatch.setattr(pages.module.kodi, "ask", lambda method, params: ({}, ""))
    pages.module.open_page("movie", 1, name=ODD)
    assert pages.area.props["p.failed"] and pages.area.props["p.name"] == ODD and pile(pages)[-1]["name"] == ODD


def test_a_person_needs_no_name(pages, written):  # noqa: F811
    pages.module.open_page("person", "Neo, the One")
    assert {name for name, _ in written} == {"Neo, the One"}


def test_a_page_restored_from_the_menu_has_its_name_at_once(pages, written):  # noqa: F811
    pages.module.open_page("movie", 1, name=FILM["title"])
    written.clear()
    pages.open = False
    pages.module.page_restore("movies")
    assert {name for name, _ in written} == {FILM["title"]}


def test_a_page_that_was_left_corrects_nothing(pages):  # noqa: F811
    """Its answer comes after another page was opened over it."""
    film, go_on = pages.starts("VideoLibrary.GetMovieDetails", "movie", 1, name="Paper Harbour")
    pages.module.open_page("tvshow", 7, name=SHOW["title"])
    go_on.set()
    film.join(5)
    assert [page["name"] for page in pile(pages)] == ["Paper Harbour", SHOW["title"]]


def test_the_pile_is_corrected_only_while_nobody_else_changes_it(pages, monkeypatch):  # noqa: F811
    held, keep = [], pages.module.keep_name
    monkeypatch.setattr(pages.module, "keep_name", lambda: held.append(pages.module.PAGE_LOCK.locked()) or keep())
    pages.module.open_page("movie", 1, name="Paper Harbour")
    assert held == [True] and pile(pages)[-1]["name"] == FILM["title"]


# who hands it over

@pytest.fixture
def opened(area, monkeypatch):
    found = []
    monkeypatch.setattr(area.module, "open_page", lambda kind, ident, *_, name="", **__: found.append((kind, str(ident), name)))
    monkeypatch.setattr(area.module, "details", lambda kind, ident: {"tvshowid": 3, "season": 1})
    monkeypatch.setattr(area.module, "once", lambda act: act())
    return found


def test_a_card_hands_its_name_over(area, opened, monkeypatch):
    area.module.COMMANDS["ok"]("movie", "1", "open", ODD)
    area.module.COMMANDS["ok"]("season", "5", "open", "Cat show")
    monkeypatch.setattr(area.module, "skin_string", lambda name: "details")
    area.module.COMMANDS["ok"]("episode", "4", "play", "Cat show")
    assert opened == [("movie", "1", ODD), ("tvshow", "3", "Cat show"), ("episode", "4", "Cat show")]


def test_a_result_of_the_search_hands_its_name_over(area, opened, monkeypatch):
    module = area.module
    monkeypatch.setattr(module, "skin_string", lambda name: "details")
    monkeypatch.setattr(module.kodi, "write_rows", lambda name, rows, fields: area.props.update({f"r.{at}.{field}": row[field] for at, row in enumerate(rows) for field in fields}))
    monkeypatch.setattr(module, "usable_names", lambda key: b"")
    module.show_results("cat")
    rows = {area.props[f"r.{at}.kind"]: at for at in range(48) if area.props.get(f"r.{at}.kind")}
    for kind in ("movie", "tvshow", "episode", "person"):
        module.result(str(rows[kind]))
    assert {kind: name for kind, _, name in opened} == {"movie": area.props[f"r.{rows['movie']}.name"], "tvshow": "Cat show", "episode": "Cat show", "person": area.props[f"r.{rows['person']}.name"]}


@pytest.mark.parametrize("item, name", [({"type": "movie", "id": 1, "title": "Cat movie"}, "Cat movie"),
                                        ({"type": "episode", "id": 4, "title": "Cat episode", "showtitle": "Cat show"}, "Cat show")])
def test_a_row_of_the_folders_hands_its_name_over(area, opened, monkeypatch, item, name):
    monkeypatch.setattr(area.module, "tree_state", lambda _: {"rows": [{"item": item, "folder": False}]})
    area.module.open_row(0)
    assert opened == [(item["type"], str(item["id"]), name)]


def test_the_show_in_the_menu_of_an_episode_hands_its_name_over(area, opened):
    area.module.act("series", {"tvshowid": 3, "showtitle": "Cat show"}, "episode", 4)
    assert opened == [("tvshow", "3", "Cat show")]


# from a row of Kodi to the helper

def test_every_card_that_opens_a_page_sends_the_name(skin_out):
    import re
    asked = {call for file in skin_out.rglob("*.xml") for call in re.findall(r"NotifyAll\(script\.lexmedia,ok[^<\"]*", file.read_text())}
    asked |= {call for file in skin_out.rglob("DialogVideoInfo.xml") for call in re.findall(r"NotifyAll\(script\.lexmedia,info[^<\"]*", file.read_text())}
    assert len([call for call in asked if ",info" in call]) == 1 and len(asked) > 1
    for call in asked:
        assert call.endswith(("\ufdd0$ESCVAR[LM_PageName])", "\ufdd0$ESCINFO[ListItem.Label])")), call


@pytest.mark.parametrize("name", [ODD, "", "a, b", 'say "hello"', "[c] (d)", "$INFO[x]"])
def test_the_name_arrives_as_it_was(name):
    from builder import calls
    from test_kodi_skin_calls import arrives
    call = calls.written("LexMedia(ok,$INFO[ListItem.DBTYPE],$INFO[ListItem.DBID],open,$VAR[LM_PageName])").replace("$ESCVAR", "$ESCINFO")
    assert arrives(call, "movie", "12", name) == ["ok", "movie", "12", "open", name]


def test_the_name_of_an_episode_or_a_season_is_that_of_the_show(skin_built):
    import xml.etree.ElementTree as ET
    from test_listening_bar_skin import holds
    variable = ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml").find("variable[@name='LM_PageName']")

    def said(*true):
        return next(value.text for value in variable if holds(value.get("condition") or "true", "true", *true))
    assert said("String.IsEqual(ListItem.DBTYPE,episode)") == said("String.IsEqual(ListItem.DBTYPE,season)") == "$INFO[ListItem.TVShowTitle]"
    assert said("String.IsEqual(ListItem.DBTYPE,movie)") == "$INFO[ListItem.Title]"
    assert said("String.IsEqual(ListItem.DBTYPE,set)", "String.IsEmpty(ListItem.Title)") == "$INFO[ListItem.Label]"
