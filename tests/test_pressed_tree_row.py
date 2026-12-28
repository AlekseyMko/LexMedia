"""A press in a folder tree is about the row that is seen: Kodi has the new rows at once and draws them up to a second later. Every press goes the whole way, from
the action in the built skin or its keymap over what Kodi fills in to the command of the helper."""
import json
import re
import sys
import threading
import time
import xml.etree.ElementTree as ET
from types import ModuleType, SimpleNamespace

import pytest
from drawn_tree import label_of_a_row
from kodi_walk import decided, drawn
from test_kodi_skin_calls import split_by_kodi

SHOWS = {"A show": "/a/", "B show": "/b/", "C show": "/c/"}
OPEN = ["A show", "A 1", "A 2", "B show", "C show"]
WINDOWS = {"tree": ("Custom_1140_LexMediaLibrary.xml", "window1140"), "mtree": ("MyMusicNav.xml", "Music")}
FILLED = re.compile(r"\$(?:ESC)?INFO\[([^]]*)\]")
HOME = re.compile(r"Window\(home\)\.Property\(lm\.([\w.]+)\)")


class Kodi:
    """at: the selected row, first: the uppermost one that is seen, screen: the rows as they are drawn. meanwhile: what happens while the first
    press waits, one after the other. met: the folders that were opened, played or got their menu, shuffled: whether those that were played were, led: where the
    helper has put the focus. skin: its settings, now: the seconds the helper reads."""

    def __init__(self, area, built, library, run, heard):
        self.props, self.run, self.heard, self.now = area.props, run, heard, 1000.0
        self.skin = {"library": library, "library_tab": "folders", "tab_movies": "folders", "tab_shows": "folders", "folder_tree": "1", "music_tree": "1"}
        self.active = "Music" if library == "music" else "1140"
        self.name = "mtree" if library == "music" else "tree"
        file, section = WINDOWS[self.name]
        from builder import assemble
        self.window, self.keys = drawn(built, file), ET.fromstring(assemble.keymap()).find(section)
        self.items = max((one.findall("content/item") for one in self.window.iterfind(".//control[@id='55']")), key=len)
        self.at, self.first, self.screen, self.focus = 0, 0, {}, "55"
        self.meanwhile, self.met, self.shuffled, self.led, self.threads, self.errors, self.first_press = [], [], [], [], [], [], None

    def draw(self, props=None):
        props = self.props if props is None else props
        self.screen = {}
        for number, item in enumerate(self.items):
            texts = {"name": item.findtext("label"), **{one.get("name"): one.text for one in item.findall("property")}}
            self.screen.update({f"row.{number}.{field}": props.get(HOME.search(text)[1], "") for field, text in texts.items()})

    def names(self):
        return [name for number in range(len(self.items)) if (name := self.screen.get(f"row.{number}.name"))]

    def written(self):
        return [self.props[f"{self.name}.{at}.name"] for at in range(int(self.props[f"{self.name}.count"]))]

    def label(self, label):
        if (answer := label_of_a_row(label, "row", self.screen, self.at, self.first)) is not None:
            return answer
        if home := HOME.fullmatch(label):
            return self.props.get(home[1], "")
        return {"Container(55).CurrentItem": str(self.at + 1), "Container(55).Position": str(self.at - self.first), "System.CurrentControlID": self.focus,
                "Container(55).NumItems": str(len(self.names()))}.get(label, "")

    def fact(self, fact):
        what, _, inside = fact.partition("(")
        inside = inside[:-1]
        if what == "String.IsEmpty":
            return not self.label(inside)
        if what in ("String.IsEqual", "Integer.IsEqual"):
            label, _, value = inside.rpartition(",")
            return self.label(label) == value
        if what == "Skin.HasSetting" and inside.endswith("_tree"):
            return inside in self.skin
        return fact in ("true", f"Control.HasFocus({self.focus})", f"Window.IsActive({self.active})")

    def holds(self, condition):
        return decided(condition, self.fact)

    def builtin(self, command, *_):
        name, _, inside = command[:-1].partition("(")
        values = inside.split(",")
        if name == "SetFocus" and values[0] == "55":
            self.focus, self.at = "55", int(values[1])
            self.led.append(self.at)
        if name == "Control.Move":
            self.at += int(values[1])
        if name == "SetProperty":
            self.props[values[0][3:]] = values[1]
        if name == "ClearProperty":
            self.props.pop(values[0][3:], None)
        if name == "Skin.SetString":
            self.skin[values[0]] = values[1]

    def wait(self, _=0):
        if self.meanwhile and threading.current_thread() is self.first_press:
            self.meanwhile.pop(0)()
        time.sleep(.001)
        return False

    def start(self, arguments):
        def guarded():
            try:
                self.run(arguments)
            except Exception as error:  # noqa: BLE001 - the listener writes it to the log
                self.errors.append(error)
        thread, first = threading.Thread(target=guarded, daemon=True), threading.current_thread() is threading.main_thread()
        self.threads.append(thread)
        if first:
            self.first_press = thread
        thread.start()
        thread.join(5 if first else .05)

    def does(self, text):
        sender, message = split_by_kodi(text)
        self.start(self.heard(sender, "Other." + message))

    def asked_by(self, one):
        """What a click on it asks for, with what Kodi fills in at the press."""
        return [FILLED.sub(lambda found: self.label(found[1]), action.text) for action in one.findall("onclick")
                if action.text.startswith("NotifyAll(") and self.holds(action.get("condition"))]

    def clicks(self, one):
        for text in self.asked_by(one):
            self.does(text)

    def press(self, way, at):
        if way in ("play", "shuffle"):
            self.focus = str((5600 if way == "play" else 5610) + at - self.first)
            self.clicks(next(one for one in self.window.iter("control") if one.get("id") == self.focus))
            return
        self.at, self.focus = at, "55"
        if way == "ok":
            self.clicks(self.items[at])
        else:
            self.does(self.keys.findtext({"key": "keyboard/menu", "right click": "mouse/rightclick"}[way]))  # Kodi fills nothing in here

    def ended(self):
        for thread in self.threads:
            thread.join(5)
        assert not self.errors and not any(thread.is_alive() for thread in self.threads)


def entry(name, path):
    return {"label": name, "file": path, "filetype": "directory", "cover": ""}


@pytest.fixture
def opened(area, skin_built, monkeypatch):
    """The tree of a library with these folders, each with two folders in it."""
    for name in ("xbmcaddon", "xbmcplugin"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    area.module.xbmcgui.WindowXMLDialog = object
    from lexmedia import calls, main
    module, music, kodis = area.module, area.music, []

    def opened(library, folders=None):
        shown = folders or SHOWS
        kodi = Kodi(area, skin_built, library, main.run, calls.arguments)
        kodis.append(kodi)

        def inside(path):
            return [entry(f"{path[1].upper()} {number}", f"{path}{number}/") for number in (1, 2)]

        def played(path, shuffled):
            kodi.met.append(path)
            kodi.shuffled.append(shuffled)
        toggled = module.tree.toggled
        monkeypatch.setattr(module.tree, "toggled", lambda expanded, path: kodi.met.append(path) or toggled(expanded, path))
        for name, stand_in in {"getInfoLabel": kodi.label, "getCondVisibility": kodi.holds, "executebuiltin": kodi.builtin,
                               "Monitor": lambda: SimpleNamespace(waitForAbort=kodi.wait, abortRequested=lambda: False)}.items():
            monkeypatch.setattr(module.xbmc, name, stand_in, raising=False)
        monkeypatch.setattr(module, "once", lambda act: act())
        monkeypatch.setattr(module, "skin_string", lambda name: kodi.skin.get(name, ""))
        monkeypatch.setattr(module, "flag", kodi.skin.__contains__)
        monkeypatch.setattr(module.time, "monotonic", lambda: kodi.now)
        monkeypatch.setattr(module, "source_paths", lambda name: [])
        monkeypatch.setattr(module, "video_sources", lambda indexed: [entry(*one) for one in shown.items()])
        monkeypatch.setattr(module, "scoped_folder", lambda entries, indexed: entries)
        monkeypatch.setattr(module, "read_folder", inside)
        monkeypatch.setattr(module, "play_folder", played)
        monkeypatch.setattr(module, "ask_how_to_play", lambda name, play: play(False))
        monkeypatch.setattr(music, "music_names", SimpleNamespace(stamp=lambda *_: b"1"))
        monkeypatch.setattr(music, "tree_folder", inside)
        monkeypatch.setattr(music, "show_pictures", lambda monitor: None)
        monkeypatch.setattr(music, "play_whole_folder", lambda name, path, how: played(path, how == "shuffled"))
        monkeypatch.setattr(music, "track_menu", lambda button, kind, path, name, **_: kodi.met.append(path))
        area.props["mtree.first"] = json.dumps([[name, path, "", ""] for name, path in shown.items()])
        main.run(["music_tree" if library == "music" else "tree"])
        kodi.draw()
        return kodi
    yield opened
    for kodi in kodis:
        kodi.ended()


LIBRARIES = pytest.mark.parametrize("library", ["movies", "shows", "music"])
WAYS = pytest.mark.parametrize("way", ["ok", "play", "shuffle", "key", "right click"])


@LIBRARIES
@WAYS
def test_a_press_before_kodi_draws_the_new_rows_is_about_the_old_one(opened, library, way):
    kodi = opened(library)
    kodi.press("ok", 0)
    assert kodi.written() == OPEN and kodi.names() == [*SHOWS]
    kodi.press(way, 1)
    assert kodi.met == ["/a/", "/b/"]


@LIBRARIES
@WAYS
def test_a_press_after_it_is_about_the_new_one_at_once(opened, library, way):
    kodi = opened(library)
    kodi.press("ok", 0)
    kodi.draw()
    kodi.press(way, 1)
    assert kodi.met == ["/a/", "/a/1/"]


@LIBRARIES
def test_the_buttons_of_a_row_are_about_the_row_beside_them_in_a_list_that_has_moved(opened, library):
    kodi = opened(library, {f"Show {number}": f"/{number}/" for number in range(40)})
    kodi.first, kodi.at = 20, 23
    kodi.press("play", 21)
    kodi.press("shuffle", 25)
    assert kodi.met == ["/21/", "/25/"] and kodi.shuffled == [False, True]


@LIBRARIES
@WAYS
@pytest.mark.parametrize("stamp", ["", "123.0"])
def test_a_row_without_a_stamp_that_the_helper_knows_does_nothing(opened, library, way, stamp):
    kodi = opened(library)
    kodi.screen.update({name: stamp for name in kodi.screen if name.endswith(".stamp")})
    kodi.press(way, 0)
    assert not kodi.met


@pytest.fixture
def starts_anew(area, monkeypatch):
    """The helper forgets all it knew and starts as the listener starts it."""
    from lexmedia import area_shared
    empty = {"expanded": set(), "children": {}, "loading": set(), "rows": [], "page": 1, "key": None, "stale": set(), "asked": set(), "pictures": {}}

    def forgets():
        monkeypatch.setattr(area.module, "WRITINGS", {name: [] for name in area.module.WRITINGS})
        monkeypatch.setattr(area.module, "TREES", {})
        monkeypatch.setattr(area.music, "TREE_STATE", empty)
    monkeypatch.setattr(area_shared.area_settings, "theme_at_start", lambda: None)
    monkeypatch.setattr(area_shared.area_music, "resume_session", lambda: None)
    monkeypatch.setattr(area_shared.area_livetv, "start", lambda: None)
    return forgets


@LIBRARIES
def test_a_helper_that_starts_anew_never_takes_its_rows_for_those_of_the_one_before(opened, starts_anew, area, monkeypatch, library):
    monkeypatch.setattr(area.module.time, "time", lambda: 1000.0)
    kodi = opened(library)
    starts_anew()
    kodi.press("play", 1)
    kodi.run(["start"])
    kodi.press("play", 1)
    assert not kodi.met
    kodi.draw()
    kodi.press("play", 1)
    assert kodi.met == ["/b/"]


def test_a_helper_that_starts_anew_reads_no_library_that_is_not_on_screen(opened, starts_anew, area, monkeypatch):
    kodi = opened("movies")
    kodi.active = "home"
    starts_anew()
    monkeypatch.setattr(area.module, "source_paths", lambda name: pytest.fail("a library is read"))
    kodi.run(["start"])


@pytest.fixture
def slow(area, monkeypatch):
    """Opens the series, which are read while `during` happens; answers with the libraries that were read."""
    def slow(kodi, during=lambda: None):
        reads = []
        monkeypatch.setattr(area.module, "source_paths", lambda name: (reads.append(name), during()) and [])
        monkeypatch.setattr(area.module, "video_sources", lambda indexed: [entry("Series", "/series/")])
        kodi.run(["opened", "shows"])
        return reads
    return slow


@WAYS
def test_the_rows_of_another_library_that_are_still_drawn_do_nothing(opened, slow, way):
    kodi = opened("movies")

    def pressed():
        kodi.press(way, 0)
        assert not kodi.met and kodi.written() == [*SHOWS]
    assert slow(kodi, pressed) == ["shows"]
    kodi.draw()
    kodi.press(way, 0)
    assert kodi.met == ["/series/"]


@WAYS
def test_a_library_that_was_left_while_it_was_read_waits_until_it_is_opened_again(opened, slow, way):
    kodi = opened("movies")
    reads = slow(kodi, lambda: kodi.run(["opened", "movies"]))
    kodi.draw()
    kodi.press(way, 1)
    assert kodi.names() == [*SHOWS] and kodi.met == ["/b/"]
    kodi.run(["opened", "shows"])
    kodi.draw()
    assert kodi.names() == ["Series"] and reads == ["shows"]


@pytest.fixture
def reading(opened, area, monkeypatch):
    """The tree of the films, where a pressed folder is read until `answers` is called."""
    kodi, answer, inside = opened("movies"), threading.Event(), area.module.read_folder
    monkeypatch.setattr(area.module, "read_folder", lambda path: answer.wait(10) and inside(path))
    press = threading.Thread(target=kodi.press, args=("ok", 0))
    press.start()
    press.join()
    assert kodi.props["tree.0.loading"]

    def answers():
        answer.set()
        kodi.ended()
    kodi.answers = answers
    return kodi


@WAYS
def test_a_folder_that_was_read_after_its_library_was_left_is_open_when_that_comes_back(reading, slow, way):
    slow(reading)
    reading.answers()
    reading.draw()
    assert reading.names() == ["Series"] and not reading.led
    reading.met.clear()
    reading.press(way, 0)
    assert reading.met == ["/series/"]
    reading.run(["opened", "movies"])
    assert reading.written() == OPEN and not reading.props["tree.0.loading"]


def test_a_folder_that_was_read_while_another_library_was_opened_and_left_is_open(reading, slow):
    slow(reading,lambda: (reading.answers(), reading.run(["opened", "movies"])))
    assert reading.written() == OPEN and not reading.props["tree.0.loading"]


@WAYS
def test_the_library_that_comes_back_as_another_begins_to_be_written_is_written_after_it(opened, slow, area, monkeypatch, way):
    kodi, back = opened("movies"), []

    def skin_string(name):
        said = kodi.skin.get(name, "")
        if name == "library" and said == "shows" and area.module.TREE_WRITING.locked() and not back:
            back.append(threading.Thread(target=kodi.run, args=(["opened", "movies"],)))
            back[0].start()
            back[0].join(.1)
        return said
    monkeypatch.setattr(area.module, "skin_string", skin_string)
    slow(kodi)
    back[0].join(5)
    kodi.draw()
    kodi.press(way, 1)
    assert kodi.names() == [*SHOWS] and kodi.met == ["/b/"]


def test_a_writing_under_way_is_not_begun_again(opened, slow, area, monkeypatch):
    kodi, write_rows, writings, again = opened("movies"), area.module.kodi.write_rows, [], []

    def writes(*rows):
        writings.append(rows)
        if not again:
            again.append(threading.Thread(target=kodi.run, args=(["tab_sync"],)))
            again[0].start()
            again[0].join(.1)
        write_rows(*rows)
    monkeypatch.setattr(area.module.kodi, "write_rows", writes)
    slow(kodi)
    again[0].join(5)
    assert len(writings) == 1


@LIBRARIES
@pytest.mark.parametrize("waited", [0, 60])
def test_the_rows_on_screen_answer_through_many_writings_and_after_a_long_rest(opened, area, library, waited):
    """A refresh of music writes anew for each of the open folders."""
    folders = {f"Show {number}": f"/{number}/" for number in range(20)}
    kodi = opened(library, folders)
    kodi.first, kodi.at, kodi.now = 15, 17,kodi.now + waited
    if library == "music":
        area.music.TREE_STATE.update(expanded={*folders.values()}, key=None)
        kodi.run(["music_tree"])
    else:
        for _ in range(20):
            kodi.run(["tree"])
    kodi.press("play", 19)
    assert kodi.met == ["/19/"] and len(area.module.WRITINGS[kodi.name]) > 20


@LIBRARIES
def test_the_rows_of_long_ago_are_let_go(opened, area, library):
    kodi = opened(library)
    for _ in range(5):
        kodi.now += 60
        kodi.run(["music_tree" if library == "music" else "tree"])
    assert len(area.module.WRITINGS[kodi.name]) == 2


def pages(opened, library, page):
    kodi = opened(library, {f"Show {number}": f"/{number}/" for number in range(1000)})
    for _ in range(1, page):
        kodi.meanwhile = [kodi.draw]
        kodi.press("ok", kodi.names().index("Load more"))
    return kodi


def seen(kodi):
    """The numbers of the first and the last show of the page, and the selected row."""
    shows = [name[len("Show "):] for name in kodi.names() if name.startswith("Show ")]
    return int(shows[0]), int(shows[-1]), kodi.names()[kodi.at]


TURNS = [(1, "Load more", (300, 599, "Show 300")), (2, "Load more", (600, 899, "Show 600")), (3, "Back", (300, 599, "Load more")), (2, "Back", (0, 299, "Load more"))]


@LIBRARIES
@pytest.mark.parametrize("page, step, after", TURNS)
def test_two_presses_on_a_step_before_the_new_page_is_drawn_turn_one_page(opened, library, page, step, after):
    kodi = pages(opened, library, page)
    at = kodi.names().index(step)
    kodi.meanwhile = [lambda: kodi.press("ok", at), kodi.draw]
    kodi.press("ok", at)
    kodi.ended()
    kodi.draw()
    assert seen(kodi) == after


@LIBRARIES
@pytest.mark.parametrize("page, step, after", TURNS)
def test_two_presses_on_a_step_before_the_helper_hears_of_the_first_turn_one_page(opened, library, page, step, after):
    kodi = pages(opened, library, page)
    kodi.at, turned = kodi.names().index(step), len(kodi.led)
    first, second = (kodi.asked_by(kodi.items[kodi.at]) for _ in range(2))
    assert len(first) == len(second) == 1
    kodi.meanwhile = [lambda: kodi.does(second[0]), kodi.draw]
    kodi.does(first[0])
    kodi.ended()
    kodi.draw()
    assert seen(kodi) == after and len(kodi.led) == turned + 1


@LIBRARIES
@pytest.mark.parametrize("page, step, after", TURNS[1:3])
def test_a_second_press_on_a_step_before_the_focus_has_left_it_turns_no_other_page(opened, library, page, step, after):
    """The step of the new page stands where that of the old one did."""
    kodi = pages(opened, library, page)
    at = kodi.names().index(step)
    kodi.meanwhile = [lambda: (kodi.draw(), kodi.press("ok", at))]
    kodi.press("ok", at)
    kodi.ended()
    kodi.draw()
    assert seen(kodi) == after


@LIBRARIES
def test_an_ordinary_row_where_the_step_will_be_answers_while_the_page_turns(opened, library):
    kodi = pages(opened, library, 1)
    kodi.meanwhile = [lambda: kodi.press("ok", 0), kodi.draw]
    kodi.press("ok", 300)
    kodi.ended()
    assert kodi.met == ["/0/"]


@LIBRARIES
def test_a_page_that_kodi_did_not_draw_in_time_can_be_turned_later(opened, library):
    kodi = pages(opened, library, 1)
    kodi.press("ok", 300)
    kodi.draw()
    kodi.meanwhile = [kodi.draw]
    kodi.press("ok", 301)
    assert seen(kodi)[:2] == (600, 899)


@LIBRARIES
def test_a_row_that_kodi_read_while_it_was_written_never_stands_for_another(opened, area, monkeypatch, library):
    kodi, moments = opened(library), []
    window = area.module.kodi.home()

    def put(name, value):
        window.setProperty(name, value)
        moments.append(dict(area.props))
    monkeypatch.setattr(area.module.kodi, "home", lambda: SimpleNamespace(getProperty=window.getProperty, setProperty=put, clearProperty=window.clearProperty))
    kodi.press("ok", 0)
    paths = {**SHOWS, "A 1": "/a/1/", "A 2": "/a/2/"}
    assert len(moments) > 50
    for moment in moments:
        kodi.draw(moment)
        dead = 0
        for at, name in enumerate(kodi.names()):
            kodi.met.clear()
            kodi.press("play", at)
            assert kodi.met in ([], [paths[name]])
            dead += not kodi.met
        assert dead <= 1, "only the row that was being written"
    assert not dead


def test_the_row_is_taken_before_the_guard_against_a_held_key_waits(opened, area, monkeypatch):
    kodi = opened("movies")

    def others_come(act):
        for _ in range(3):
            kodi.now += 60
            area.module.write_tree("movies")
        act()
    monkeypatch.setattr(area.module, "once", others_come)
    kodi.press("ok", 1)
    assert kodi.met == ["/b/"]


@LIBRARIES
def test_rows_of_one_name_are_told_apart(opened, library):
    kodi = opened(library, {"CD 1": "/a/", "CD": "/b/", "CD 2": "/c/"})
    kodi.press("ok", 2)
    kodi.draw()
    kodi.press("play", 3)
    assert kodi.met == ["/c/", "/c/1/"]


@pytest.mark.parametrize("library", ["movies", "shows"])
def test_the_focus_goes_to_the_pressed_folder_where_it_is_now(opened, library):
    kodi = opened(library)
    kodi.press("ok", 0)
    kodi.press("ok", 1)
    assert kodi.written()[kodi.at] == "B show"
