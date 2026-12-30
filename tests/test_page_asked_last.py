"""Pages of titles are read in threads of their own. What stands on the page and the focus belong to the one that was asked for last."""
import xml.etree.ElementTree as ET
from threading import Event, Thread

import pytest

PAGE = "Window.IsActive(1141)"
FILM = {"title": "Paper Harbor", "file": "/films/Paper Harbor.mkv", "resume": {"position": 0}, "runtime": 60, "plot": "", "year": 2001}
SHOW = {"title": "Glass Orchard", "plot": "", "episode": 1, "watchedepisodes": 0, "year": 2002}
EPISODE = {"episodeid": 9, "title": "One", "season": 1, "episode": 1, "file": "/shows/Glass Orchard/1.mkv", "playcount": 0, "resume": {"position": 0}, "runtime": 60, "tvshowid": 7}


class Pages:
    """The helper with a library that answers when the test lets it."""

    def __init__(self, area):
        self.area, self.module, self.late, self.asked, self.open, self.control, self.looks = area, area.module, {}, {}, False, "", None

    def holds(self, method):
        """The next question of this kind waits for the test."""
        self.late[method], self.asked[method] = Event(), Event()
        return self.late[method]

    def answer(self, method):
        if method in self.late:
            gate = self.late.pop(method)
            self.asked[method].set()
            assert gate.wait(5)

    def ask(self, method, params):
        self.answer(method)
        return {"VideoLibrary.GetMovieDetails": {"moviedetails": FILM}, "VideoLibrary.GetTVShowDetails": {"tvshowdetails": SHOW}}.get(method, {}), ""

    def call(self, method, params):
        self.answer(method)
        return {"VideoLibrary.GetSeasons": {"seasons": [{"season": 1, "seasonid": 1, "title": "", "episode": 1, "watchedepisodes": 0}]},
                "VideoLibrary.GetEpisodes": {"episodes": [EPISODE], "limits": {"total": 1}}}.get(method, {})

    def condition(self, text):
        if text == PAGE and self.looks is not None:
            self.open, self.looks = self.looks > 0, self.looks - 1
        return self.open if text == PAGE else text.startswith("Integer.IsGreater(Container(")

    def builtin(self, text, *_):
        self.area.builtins.append(text)
        self.open |= text == "ActivateWindow(1141)"

    def starts(self, method, kind, ident, **more):
        """A page whose reading stands still at this question: (thread, what lets it go on)."""
        gate = self.holds(method)
        thread = Thread(target=self.module.open_page, args=(kind, ident), kwargs=more)
        thread.start()
        assert self.asked[method].wait(5)
        return thread, gate

    def focused(self):
        return [text for text in self.area.builtins if text.startswith("SetFocus")]


@pytest.fixture
def pages(area, monkeypatch):
    found = Pages(area)
    monkeypatch.setattr(area.module.kodi, "ask", found.ask)
    monkeypatch.setattr(area.module.kodi, "call", found.call)
    monkeypatch.setattr(area.module.xbmc, "getCondVisibility", found.condition)
    monkeypatch.setattr(area.module.xbmc, "executebuiltin", found.builtin)
    monkeypatch.setattr(area.module.xbmc, "getLocalizedString", str, raising=False)
    monkeypatch.setattr(area.module.xbmc, "getInfoLabel", lambda name: found.control if name == "System.CurrentControlID" else "", raising=False)
    monkeypatch.setattr(area.module.wrap, "faces", lambda: dict.fromkeys(("Regular", "Bold"), area.module.wrap.Face({})))
    monkeypatch.setattr(area.module, "place",lambda key: str(area.props.get(key, "")))
    return found


@pytest.mark.parametrize("method", ["VideoLibrary.GetTVShowDetails", "VideoLibrary.GetSeasons", "VideoLibrary.GetTVShows"])
def test_a_film_opened_right_after_a_show_has_its_page_for_itself(pages, method):
    show, go_on = pages.starts(method, "tvshow", 7)
    pages.module.open_page("movie", 1)
    before = dict(pages.area.props)
    assert (before["p.kind"], before["p.name"], before["p.file"]) == ("movie", FILM["title"], FILM["file"])
    go_on.set()
    show.join(5)
    assert pages.area.props == before
    assert pages.focused() == ["SetFocus(802)"]


def test_a_title_asked_for_again_gets_the_focus_once(pages):
    first, go_on = pages.starts("VideoLibrary.GetMovieDetails", "movie", 1)
    pages.open = False
    pages.module.open_page("movie", 1)
    go_on.set()
    first.join(5)
    assert pages.focused() == ["SetFocus(802)"] and pages.area.props["p.file"] == FILM["file"]


def test_a_page_covered_by_another_window_while_it_loads_is_ready_for_the_way_back_and_takes_no_focus(pages):
    film, go_on = pages.starts("VideoLibrary.GetMovieDetails", "movie", 1)
    pages.open = False
    pages.area.props["row"] = "103"
    go_on.set()
    film.join(5)
    assert pages.area.props["p.file"] == FILM["file"]
    assert not pages.focused() and pages.area.props["row"] == "103", "the row belongs to the screen that has the focus now"


@pytest.mark.parametrize(("looks", "row"), [(1, "103"), (2, "title")])
def test_a_page_covered_while_its_focus_is_looked_for_leaves_the_other_window_alone(pages, looks, row):
    """looks: how often the helper still finds the page on the screen."""
    film, go_on = pages.starts("VideoLibrary.GetMovieDetails", "movie", 1)
    pages.area.props["row"], pages.looks = "103", looks
    go_on.set()
    film.join(5)
    assert not film.is_alive() and not pages.open
    assert not pages.focused() and pages.area.props["row"] == row


def test_a_page_asked_for_in_the_middle_of_a_word_comes_after_that_word(pages, monkeypatch):
    put, second = pages.module.put, []

    def interrupted(name, value):
        if (name, value) == ("p.name", SHOW["title"]) and not second:
            second.append(Thread(target=pages.module.open_page, args=("movie", 1)))
            second[0].start()
            second[0].join(0.5)
        put(name, value)

    monkeypatch.setattr(pages.module, "put", interrupted)
    pages.module.open_page("tvshow", 7)
    second[0].join(5)
    assert (pages.area.props["p.kind"], pages.area.props["p.name"]) == ("movie", FILM["title"])


@pytest.mark.parametrize(("again", "given"), [("describe_again", ""), ("page_restore", "movies")])
def test_a_page_shown_again_while_it_loads_is_written_once(pages, again, given):
    film, go_on = pages.starts("VideoLibrary.GetMovieDetails", "movie", 1)
    getattr(pages.module, again)(given)
    before = dict(pages.area.props)
    assert before["p.file"] == FILM["file"] and pages.focused() == ["SetFocus(802)"]
    go_on.set()
    film.join(5)
    assert pages.focused() == ["SetFocus(802)"] and pages.area.props == before


def test_nothing_of_a_page_comes_after_the_step_out_of_it(pages):
    """Kodi calls the page active until it has faded out. A focus that comes after that takes the one of Home away, so the helper makes the step itself while a page loads."""
    film, go_on = pages.starts("VideoLibrary.GetMovieDetails", "movie", 1)
    assert pages.area.props["p.loading"] == "1"
    pages.module.back()
    pages.module.back()
    left = dict(pages.area.props)
    go_on.set()
    film.join(5)
    assert pages.area.builtins == ["ActivateWindow(1141)", "Action(Back)"], "a second press must not step back in the window below"
    assert pages.area.props == left and (left["return"], left["p.loading"], left["pages"]) == ("1", "", "")


def test_a_page_that_is_ready_is_left_without_the_helper(skin_built, pages):
    """Kodi forgets that the page loads after it has given the focus, in the order the helper has sent both."""
    pages.module.open_page("movie", 1)
    assert pages.area.builtins[-2:] == ["SetFocus(802)", "ClearProperty(lm.p.loading,home)"]
    step = ET.parse(skin_built / "xml/Custom_1141_LexMediaPage.xml").getroot().find(".//control[@id='9990']")
    ways = {way.text: way.get("condition") for way in step.findall("onfocus")}
    assert "![$EXP[lm_page_helper_back]]" in ways["Action(Back)"]
    assert ways["NotifyAll(script.lexmedia,back)"] == ways["Action(Back)"].replace("![$EXP[lm_page_helper_back]]", "[$EXP[lm_page_helper_back]]")


def test_the_page_below_that_back_has_asked_for_wins_over_the_one_that_still_loads(pages):
    pages.module.open_page("movie", 1)
    show, go_on = pages.starts("VideoLibrary.GetSeasons", "tvshow", 7)
    pages.module.back()
    go_on.set()
    show.join(5)
    assert (pages.area.props["p.kind"], pages.area.props["p.file"], pages.area.props["p.under"]) == ("movie", FILM["file"], "")
    assert [page["kind"] for page in pages.module.stack()] == ["movie"]
    assert not [text for text in pages.focused() if "860" in text]


@pytest.mark.parametrize("step", ["9990", "9991"])
def test_a_mark_set_while_back_is_on_its_way_takes_no_second_step(pages, monkeypatch, step):
    """The focus is on the step of the page then. Given back to it, the page below would be left too."""
    monkeypatch.setattr(pages.module.area_home, "refresh", lambda _: None)
    pages.control = "805"
    pages.module.open_page("movie", 1)
    pages.module.open_page("tvshow", 7)
    pages.control = step
    pages.module.back()
    pages.area.builtins.clear()
    pages.module.changed()
    assert pages.focused() == ["SetFocus(805)"]
    pages.control = "803"
    pages.module.changed()
    assert pages.focused()[1:] == ["SetFocus(803)"], "from the page itself it stays where it is"


@pytest.mark.parametrize("set_id, asked", [(0, []), (3, ["movies"])])
def test_only_a_film_of_a_collection_asks_who_may_stand_beside_it(pages, monkeypatch, set_id, asked):
    seen = []
    monkeypatch.setattr(pages.module, "seen_rules", lambda kind: seen.append(kind))
    film = {**FILM, "setid": set_id, "set": "Harbors" if set_id else ""}
    monkeypatch.setattr(pages.module.kodi, "ask", lambda method, params: ({"moviedetails": film}, ""))
    pages.module.open_page("movie", 1)
    assert pages.area.props["p.file"] == FILM["file"] and seen == asked
