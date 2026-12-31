"""The pages of the music window that one goes into: the arrow and the name in the header, the cover with its facts and buttons, and the list that goes up under the header."""
import importlib
import itertools
import re
import sys
import xml.etree.ElementTree as ET
from types import ModuleType, SimpleNamespace

import pytest
from builder.template import SCALE
from test_helper_python_3_8 import Properties
from test_kodi_skin_next_episode import window
from test_kodi_skin_queue_edits import LIB, music_area  # noqa: F401 - a fixture
from test_listening_bar_skin import FACT

from builder.assemble import without_expressions

ALBUMS, TRACKS = "plugin://script.lexmedia/albums", "plugin://script.lexmedia/tagtracks"
ROOTS = (ALBUMS, f"{ALBUMS}/", f"{ALBUMS}?group=artists", f"{ALBUMS}?group=albums", f"{ALBUMS}?group=genres", f"{TRACKS}?group=tracks")
ALL_TRACKS = ROOTS[-1]
ARTIST = f"{ALBUMS}?group=albums&artists=3&title=Trio"
ALBUM, GENRE = f"{TRACKS}?group=tracks&albums=7&title=Best", f"{TRACKS}?group=tracks&genres=2&title=Rock"
FOLDER, STATION, EMPTY_STATION = "/music/AC#DC & Co/", "/radio/Night/", "plugin://script.lexmedia/station?name=Night"
HEADER, LIST, SCREEN, BAR = 56, 230, 720, 720 - 66
ROW, ROWS = 72, 10  # Kodi counts ten rows of 72 on a list of 720


class State:
    """What Kodi says about the music window: a page, its list and where the focus is."""

    def __init__(self, root=None, path="", focus="", folders=False, items=10, item=1, position=None, true=(), **props):
        self.path, self.folders, self.items, self.item = path, folders, items, item
        self.position = item - 1 if position is None else position
        self.focus, self.true, self.props = str(focus), {"true", "Window.IsActive(music)", *true}, {name.replace("_", "."): value for name, value in props.items()}
        self.parents = {child: parent for parent in root.iter() for child in parent} if root is not None else {}
        self.root = root

    def said(self, name):
        if held := re.fullmatch(r"Window\(home\)\.Property\(lm\.([\w.]+)\)", name):
            return self.props.get(held[1], "")
        if held := re.fullmatch(r"Container\((?:51|1350)\)\.(CurrentItem|Position|NumItems)", name):
            return str({"CurrentItem": self.item, "Position": self.position, "NumItems": self.items}[held[1]])
        return {"Container.FolderPath": self.path, "Container(51).FolderPath": self.path, "System.CurrentControlID": self.focus}.get(name, name if not name.startswith(("Skin.", "Container", "Player.")) else "")

    def inside(self, group):
        found = [one for one in controls(self.root, self.focus) if one.get("type") != "group"] if self.root is not None else []
        one = control(self.root, self.focus) if self.focus == "9980" else next(iter(found), None)
        while one is not None and one.get("id") != group:
            one = self.parents.get(one)
        return one is not None

    def is_true(self, fact):
        if fact in self.true:
            return True
        if fact == "Container.HasFolders":
            return self.folders
        if found := re.fullmatch(r"(String\.\w+|Integer\.\w+)\((.*)\)", fact):
            asked, values = found[1], re.split(r",(?![^()]*\))", found[2])
            first, second = self.said(values[0]), self.said(values[1]) if len(values) > 1 else ""
            if asked.startswith("Integer"):
                number = (int(first or 0), int(second or 0))
                return {"IsEqual": number[0] == number[1], "IsGreater": number[0] > number[1]}[asked[8:]]
            return {"IsEmpty": not first, "IsEqual": first == second, "StartsWith": first.startswith(second), "Contains": second in first, "EndsWith": first.endswith(second)}[asked[7:]]
        if found := re.fullmatch(r"Control\.HasFocus\((\d+)\)", fact):
            return found[1] == self.focus
        if found := re.fullmatch(r"ControlGroup\((\d+)\)\.HasFocus", fact):
            return self.inside(found[1])
        if found := re.fullmatch(r"Container\((?:51|1350)\)\.Position\((\d+)\)", fact):
            return int(found[1]) == self.position
        return False

    def holds(self, condition):
        text = FACT.sub(lambda fact: str(self.is_true(fact[0])), without_expressions(condition or "true"))
        return eval(text.replace("[", "(").replace("]", ")").replace("!", " not ").replace("+", " and ").replace("|", " or ").strip())  # noqa: S307 - conditions of our own skin


@pytest.fixture(scope="module")
def nav(skin_built):
    return window(skin_built, "MyMusicNav.xml")


@pytest.fixture(scope="module")
def includes(skin_built):
    return ET.parse(skin_built / "xml/Includes_LexMedia_Music.xml").getroot()


@pytest.fixture(scope="module")
def timers(skin_built):
    return {timer.findtext("name"): timer for timer in ET.parse(skin_built / "xml/Timers.xml").findall("timer")}


def said(includes, name, state):
    """What a variable says in this state."""
    return next(value.text or "" for value in includes.findall(f"variable[@name='{name}']/value") if state.holds(value.get("condition")))


def chain(root, one):
    parents = {child: parent for parent in root.iter() for child in parent}
    while one is not None and one.tag == "control":
        yield one
        one = parents.get(one)


def shown(root, one, state):
    return all(state.holds(part.findtext("visible")) for part in chain(root, one))


def slid(one, state):
    return [float(slide.get("end").split(",")[1]) / SCALE for slide in one.findall("animation") if slide.get("effect") == "slide" and state.holds(slide.get("condition"))]


def place(root, one, state):
    """Where a control is drawn: left and top, with the groups it stands in and their slides."""
    x = y = 0
    for part in chain(root, one):
        x, y = x + float(part.findtext("left") or 0) / SCALE, y + float(part.findtext("top") or 0) / SCALE + sum(slid(part, state))
    return round(x, 1), round(y, 1)


def controls(root, number):
    return [one for one in root.iter("control") if one.get("id") == str(number)]


def control(root, number):
    """The only one with this number. The grid of cards is there once for each of the five sizes, of which Kodi loads one, and Files have an arrow of their own."""
    files = next((set(group.iter("control")) for group in controls(root, 5220)), ()) if str(number) == "9980" else ()
    found = [one for one in controls(root, number) if one not in files]
    assert len(found) == (5 if str(number) == "50" else 1), number
    return found[0]


def ways(one, tag, state):
    return [way.text for way in one.findall(tag) if way.text != "noop" and state.holds(way.get("condition"))]


def above(includes, one, state):
    """Where Up leads."""
    way = ways(one, "onup", state)[0]
    variable = re.fullmatch(r"SetFocus\(\$VAR\[(\w+)\]\)", way)
    return said(includes, variable[1], state) if variable else way


PAGES = {"artist": dict(path=ARTIST), "folder": dict(path=FOLDER, folders=True), "album": dict(path=ALBUM, page_artist="Trio"), "genre": dict(path=GENRE),
         "songs": dict(path=FOLDER), "station": dict(path=STATION, station_open=STATION), "empty station": dict(path=EMPTY_STATION)}
WITH_SONGS = ("album", "genre", "songs", "station")


# the header

def heads(root):
    return {"chips": next(one for one in root.iter("control") if one.get("id") == "519"), "name": control(root, 9980)}


@pytest.mark.parametrize("name", PAGES)
def test_a_page_has_the_arrow_and_the_name_and_a_tab_its_chips(nav, name):
    state = State(nav, **PAGES[name])
    assert {head: shown(nav, one, state) for head, one in heads(nav).items()} == {"chips": False, "name": True}


@pytest.mark.parametrize("path", ROOTS)
def test_a_tab_has_only_its_chips(nav, path):
    state = State(nav, path)
    assert {head: shown(nav, one, state) for head, one in heads(nav).items()} == {"chips": True, "name": False}


@pytest.mark.parametrize("path, arrow", [("sources://music/", False), (FOLDER, True)])
def test_files_have_neither_but_a_header_of_their_own(nav, path, arrow):
    state = State(nav, path, folders=True, music_files="1")
    assert not any(shown(nav, one, state) for one in heads(nav).values())
    assert [shown(nav, one, state) for one in controls(nav, 5291)].count(True) == 1
    assert [shown(nav, one, state) for one in controls(nav, 9980)].count(True) == arrow


def test_the_header_stands_still_and_over_the_page(nav):
    state = State(nav, ALBUM, items=500, item=300, position=9)
    assert place(nav, control(nav, 9980), state) == (88, 8)
    files = next(group for group in nav.iter("control") if group.find("control[@id='52']") is not None)
    of_files = {inside for one in list(files)[:list(files).index(control(nav, 5220)) + 1] for inside in one.iter("control")}
    order = [one.get("id") for one in nav.iter("control") if one not in of_files]
    assert min(at for at, number in enumerate(order) if number in ("5291", "9980")) > max(order.index(number) for number in ("50", "51", "601", "5320", "76"))
    numbers = [number for number in order if number and number != "0" and not number.startswith("9")]  # those of the side menu are there once for each order of the libraries
    assert {number for number in numbers if numbers.count(number) > 1} == {"50", "5290", "5291", "5292", "5295"}, "the two headers never show together"
    for state in (State(nav, ALBUM), State(nav, ALL_TRACKS)):
        assert [shown(nav, one, state) for one in controls(nav, 5291)].count(True) == 1, "nothing under the header gets a click"


def test_the_arrow_goes_the_way_of_the_back_key(nav):
    arrow = control(nav, 9980)
    for page in PAGES.values():
        state = State(nav, **page)
        assert ways(arrow, "onclick", state) == ["NotifyAll(script.lexmedia,music_back)"]
        assert (ways(arrow, "onleft", state), ways(arrow, "onup", state)) == (["9000"], [])


@pytest.mark.parametrize("path, opened, action", [(ARTIST, "", "Back"), (FOLDER, "", "ParentDir"), (ALBUM, "", "Back"), (STATION, STATION, "Back")])
def test_an_artist_opened_from_the_search_goes_back_there(music_area, monkeypatch, path, opened, action):  # noqa: F811
    """Kodi's ParentDir leaves the first folder of a window for the root of the music sources; its Back leaves the window."""
    area, player = music_area
    done = []
    monkeypatch.setattr(area, "label", {"Container.FolderPath": path, "System.CurrentControlID": "9980"}.get)
    monkeypatch.setattr(area.kodi, "home", lambda: SimpleNamespace(getProperty=lambda name: opened if name == "lm.station.open" else ""))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda _: False)
    monkeypatch.setattr(area.xbmc, "executebuiltin", done.append)
    area.music_back()
    assert done == [f"Action({action})"]


@pytest.mark.parametrize("name, below", [("artist", "50"), ("folder", "50"), ("album", "601"), ("genre", "601"), ("songs", "601"), ("station", "604"), ("empty station", "604")])
def test_the_ways_between_the_arrow_and_the_page(nav, includes, name, below):
    state = State(nav, **PAGES[name])
    assert ways(control(nav, 9980), "ondown", state) == ["SetFocus($VAR[LM_MusicPageBelow])"]
    assert said(includes, "LM_MusicPageBelow", state) == below
    target = control(nav, below)
    assert shown(nav, target, state) and above(includes, target, state) == "9980"


def test_play_and_shuffle_of_a_folder_are_buttons_of_the_header(nav):
    folder, artist = State(nav, **PAGES["folder"]), State(nav, **PAGES["artist"])
    for number, click in ((618, "music_play|ordered"), (619, "music_play|shuffled")):
        button = control(nav, number)
        assert ways(button, "onclick", folder) == [f"NotifyAll(script.lexmedia,{click})"]
        assert float(button.findtext("width")) / SCALE == 40
        assert shown(nav, button, folder) and not shown(nav, button, artist) and not shown(nav, button, State(nav, ALBUM))
    assert (ways(control(nav, 9980), "onright", folder), ways(control(nav, 618), "onleft", folder), ways(control(nav, 619), "onleft", folder)) == (["618"], ["9980"], ["618"])
    assert not controls(nav, 617)


# the name

LABELS = {"$INFO[Window(home).Property(lm.page.title)]": "page", "$INFO[Container.PluginCategory]": "category", "$INFO[Container.FolderName]": "folder", "$INFO[Window(home).Property(lm.station.name)]": "station"}


@pytest.mark.parametrize("name, source", [("artist", "category"), ("folder", "folder"), ("album", "category"), ("genre", "category"), ("songs", "folder"), ("station", "station"),
                                          ("empty station", "category")])
def test_the_name_comes_with_the_list(nav, includes, name, source):
    """Kodi has the name of a folder and what the list says of itself in the moment it has the list. For a list of the helper the folder's name is that of the add-on."""
    label, = (one for one in controls(nav, 5210)[0].iter("control") if one.findtext("font") == "lm_page_name")
    assert label.findtext("label") == "$VAR[LM_MusicPageName]" and label.find("scroll") is None
    for written in ({}, {"page_title": "The page before"}):
        assert LABELS[said(includes, "LM_MusicPageName", State(nav, **PAGES[name], **written))] == source


def test_a_folder_with_a_plus_or_a_percent_sign_gets_its_own_name_once_it_is_read(nav, includes):
    """Kodi takes what it calls the name of a folder for an address: "Florence + The Machine" loses its plus."""
    songs = PAGES["songs"]
    read = {"page_title": "Florence + The Machine", "page_path": songs["path"]}
    assert LABELS[said(includes, "LM_MusicPageName", State(nav, **songs, **read))] == "page"
    assert LABELS[said(includes, "LM_MusicPageName", State(nav, **songs, **read | {"page_path": "/music/Before/"}))] == "folder"


@pytest.mark.parametrize("read", [{}, {"page_title": "music", "page_path": "sources://music/"}])
def test_the_list_of_the_music_sources_is_named_by_kodi(nav, includes, read):
    """The arrow of a folder that was opened directly can lead there. The name of its address is "music"."""
    assert said(includes, "LM_MusicPageName", State(nav, "sources://music/", folders=True, **read)) == "$LOCALIZE[2]"


def test_a_list_of_another_add_on_has_a_name(nav, includes):
    other = State(nav, "plugin://plugin.audio.other/new")
    assert LABELS[said(includes, "LM_MusicPageName", other)] == "folder", "it tells no category here"


@pytest.mark.parametrize("path", [ARTIST, ALBUM, GENRE, EMPTY_STATION, f"{ALBUMS}?group=albums&genres=4", f"{TRACKS}?group=tracks&artists=4"])
def test_no_list_of_the_helper_shows_the_name_of_the_add_on(nav, includes, path):
    assert "FolderName" not in said(includes, "LM_MusicPageName", State(nav, path))


TITLES = ["Trio", "Rock & Roll", 'The "Best" of', "AC#DC", "A, B (C) [D] $INFO[x]", "Ночь"]


@pytest.fixture
def helper(monkeypatch):
    """main.directory with what it tells Kodi, and with empty lists in place of the areas."""
    told = []
    plugin = SimpleNamespace(setPluginCategory=lambda handle, name: told.append(("name", handle, name)), addDirectoryItems=lambda handle, items, size: told.append(("items", handle, size)) or True,
                             endOfDirectory=lambda handle, **how: told.append(("end", handle)))
    package = ModuleType("directory_fixture")
    package.__path__ = [str(LIB)]
    monkeypatch.setitem(sys.modules, package.__name__, package)
    for area in ("edit", "home", "library", "livetv", "music", "player", "settings", "shared"):
        fake = ModuleType(area)
        fake.PAGES, fake.COMMANDS = {name: lambda options: [] for name in ("albums", "tagtracks", "station")}, {}
        monkeypatch.setitem(sys.modules, f"{package.__name__}.area_{area}", fake)
    monkeypatch.setitem(sys.modules, "xbmc", ModuleType("xbmc"))
    monkeypatch.setitem(sys.modules, "xbmcplugin", plugin)
    monkeypatch.setitem(sys.modules, "xbmcgui", SimpleNamespace(Window=lambda _: Properties()))
    monkeypatch.setitem(sys.modules, "xbmcvfs", SimpleNamespace(translatePath=lambda path: "/nowhere"))
    yield importlib.import_module(f"{package.__name__}.main"), told
    sys.modules.pop(f"{package.__name__}.main")


@pytest.mark.parametrize("title", TITLES)
def test_a_list_of_the_helper_says_its_name_before_its_end(helper, title):
    from lexmedia import music, tag_music
    main, told = helper
    for address in (tag_music.address("albums", artists=3, title=title), tag_music.address("tracks", albums=7, title=title), music.station_page(title, {})):
        told.clear()
        base, _, query = address.partition("?")
        main.directory(base, 5, f"?{query}")
        assert told == [("name", 5, title), ("items", 5, 0), ("end", 5)]


def test_a_tab_says_no_name(helper):
    main, told = helper
    main.directory(ALBUMS, 5, "?group=artists")
    assert not [one for one in told if one[0] == "name"]


@pytest.mark.parametrize("act", ["open", "restore", "reopen"])
def test_the_name_of_a_station_is_there_before_its_folder_opens(music_area, monkeypatch, act):  # noqa: F811
    area, _ = music_area
    done = []
    name = 'Rock & "Roll"'
    monkeypatch.setattr(area, "tell", lambda **values: done.append(values))
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda call, *_: done.append(call))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda _: False)
    monkeypatch.setattr(area, "station_page", lambda name: STATION)
    monkeypatch.setattr(area, "station_overrides", lambda: {name: STATION})
    monkeypatch.setattr(area, "station_roots", tuple)
    monkeypatch.setattr(area.kodi, "home", lambda: SimpleNamespace(getProperty=lambda _: STATION, setProperty=lambda *_: None))
    {"open": lambda: area.open_station(name), "restore": lambda: area.restore("radio"), "reopen": lambda: area.reopen_station(name)}[act]()
    named = next(at for at, one in enumerate(done) if isinstance(one, dict) and one.get("station_name") == name)
    opened = next(at for at, one in enumerate(done) if isinstance(one, str) and "Window(Music," in one)
    marked = next(at for at, one in enumerate(done) if isinstance(one, dict) and one.get("station_open") == STATION)
    assert named <= marked < opened


# the focus after the arrow

def focus_after(timers, includes, name, state):
    """Where a timer puts the focus once its start holds, None when it does not."""
    timer = timers[name]
    if not state.holds(timer.findtext("start")):
        return None
    done = [action.text for action in timer.findall("onstart") if action.text.startswith("SetFocus") and state.holds(action.get("condition"))]
    target = re.fullmatch(r"SetFocus\((.+)\)", done[-1])[1]
    if variable := re.fullmatch(r"\$VAR\[(\w+)\]", target):
        target = said(includes, variable[1], state)
    return target


@pytest.mark.parametrize("facts, target", [
    (dict(path=ROOTS[2]), "50"), (dict(path=ROOTS[3]), "50"), (dict(path=ROOTS[4]), "50"), (dict(path=ALBUMS), "50"), (dict(path=f"{ALBUMS}/"), "50"), (dict(path=ALL_TRACKS), "51"),
    (dict(path=ALBUMS, plist_count="4", true=("String.IsEqual(Skin.String(music_tab),playlists)",)), "76"),
    (dict(path="sources://music/", folders=True, music_files="1"), "52")])
@pytest.mark.parametrize("focus", ["9980", "618", "619"])
def test_the_focus_of_a_header_that_has_gone_goes_to_the_list(nav, includes, timers, facts, target, focus):
    more = facts.get("true", ()) + (("Control.IsVisible(52)",) if target == "52" else ())
    state = State(nav, focus=focus, **{**facts, "true": more})
    assert not shown(nav, control(nav, 9980), state)
    assert focus_after(timers, includes, "lm_music_focus", state) == target
    assert shown(nav, control(nav, target), state)
    stop = timers["lm_music_focus"].findtext("stop")
    assert not state.holds(stop)
    state.focus = target
    assert state.holds(stop), "it can start again for the next page"


@pytest.mark.parametrize("name", PAGES)
def test_the_arrow_keeps_the_focus_while_it_is_there(nav, includes, timers, name):
    assert focus_after(timers, includes, "lm_music_focus", State(nav, focus="9980", **PAGES[name])) is None


def test_a_page_opened_from_the_search_does_not_ask_for_a_chip_nobody_can_see(nav, includes, timers):
    """An artist from the search is the first list of the window."""
    state = State(nav, ARTIST)
    assert focus_after(timers, includes, "lm_albums", state) == "50" and shown(nav, control(nav, 50), state)
    assert focus_after(timers, includes, "lm_albums", State(nav, ROOTS[2])) == "512"


# the cover and what stands beside it

BLOCK = {  # kind: (facts, {what: its top}), every group with its middle at 139, that of the cover
    "genre": (PAGES["genre"], {"facts": 98, "601": 132}),
    "songs": (PAGES["songs"], {"facts": 98, "601": 132}),
    "album": (PAGES["album"], {"artist": 85, "facts": 111, "601": 145}),
    "station": (PAGES["station"], {"facts": 64, "text": 90, "604": 166}),
    "all tracks": (dict(path=ALL_TRACKS), {"title": 81, "facts": 115, "601": 149})}
FIELDS = {"$INFO[Window(home).Property(lm.page.artist)]": "artist", "$INFO[Window(home).Property(lm.page.facts)]": "facts", "$INFO[Window(home).Property(lm.page.text)]": "text", "$LOCALIZE[31259]": "title"}


def block(nav, state):
    """{what: (left, top)} of the lines beside the cover that show, and of the first button as it is drawn."""
    found = {}
    for one in control(nav, 5200).iter("control"):
        what = FIELDS.get(one.findtext("label") or "")
        if what and shown(nav, one, state):
            assert what not in found, "shown once"
            found[what] = place(nav, one, state)
    for number, inset in (("601", 8), ("604", 0)):
        button = control(nav, number)
        if shown(nav, button, state):
            height = float(button.findtext("height")) / SCALE
            assert height - 2 * inset == 48
            starts = place(nav, next(part for part in chain(nav, button) if part.get("type") in ("grouplist", "group")), state)
            found[number] = (starts[0] + inset, starts[1] + inset)
    return found


@pytest.mark.parametrize("kind", BLOCK)
def test_the_cover_has_its_facts_and_buttons_beside_it(nav, kind):
    facts, tops = BLOCK[kind]
    found = block(nav, State(nav, **facts))
    assert found == {what: (262, top) for what, top in tops.items()}
    assert min(tops.values()) + max(tops.values()) + 48 == 2 * 139, "in the middle of the cover, from 64 to 214"


@pytest.mark.parametrize("kind", BLOCK)
def test_the_cover_is_150_high_and_ends_above_the_list(nav, kind):
    state = State(nav, **BLOCK[kind][0])
    pictures = [one for one in control(nav, 5200).iter("control") if one.get("type") == "image" and float(one.findtext("width") or 0) / SCALE == 150 and shown(nav, one, state)]
    assert len(pictures) == 2, "the box and one picture"
    assert {(place(nav, one, state), float(one.findtext("height")) / SCALE) for one in pictures} == {((88, 64), 150)}
    icon, = (one for one in control(nav, 5200).iter("control") if one.findtext("texture") == "$VAR[LM_HeadPlaceholder]")
    assert place(nav, icon, state) == (133, 109)
    assert place(nav, control(nav, 51), state)[1] == LIST == 64 + 150 + 16


def test_the_name_is_not_repeated_beside_the_cover(nav):
    assert "lm.page.title" not in ET.tostring(nav, encoding="unicode")


def test_the_mask_of_the_cover_has_its_size(skin_built):
    import struct
    size = (skin_built / "media/lexmedia/xml/mask_head.png").read_bytes()[16:24]
    assert struct.unpack(">II", size) == (150 * SCALE, 150 * SCALE)


@pytest.mark.parametrize("name", ["album", "genre", "songs"])
def test_the_buttons_beside_the_cover_are_one_row(nav, includes, name):
    state = State(nav, **PAGES[name])
    clicks = {"601": "music_play", "602": "music_play|shuffled", "603": "music_menu|page"}
    for number, click in clicks.items():
        button = control(nav, number)
        assert shown(nav, button, state) and ways(button, "onclick", state) == [f"NotifyAll(script.lexmedia,{click})"]
        assert (above(includes, button, state), ways(button, "ondown", state)) == ("9980", ["51"])
    assert [ways(control(nav, number), "onleft", state)[-1] for number in clicks] == ["9000", "601", "602"]
    assert [ways(control(nav, number), "onright", state) for number in clicks] == [["602"], ["603"], []]
    assert control(nav, 601).findtext("label") == "$LOCALIZE[31403]"
    for number in ("602", "603"):
        group = next(part for part in chain(nav, control(nav, number)) if part.get("id") == f"{number}0")
        assert group is not None, "Kodi leads Right from Play to the next child of the row, so it needs a number"


def test_the_buttons_of_a_station_stand_beside_its_cover(nav):
    state = State(nav, **PAGES["station"], page_songs="1", true=("$EXP[lm_lang_en]",))
    for number in ("6080", "6050"):
        assert ways(control(nav, number), "onup", state) == ["9980"]
    assert not shown(nav, control(nav, 601), state)


def test_an_empty_station_says_so_below_its_cover(nav):
    text = control(nav, 5390)
    assert place(nav, text, State(nav, EMPTY_STATION))[1] >= LIST


# all tracks

def test_all_tracks_have_no_arrow_and_only_play_beside_the_title(nav, includes):
    state = State(nav, ALL_TRACKS)
    assert {number: shown(nav, control(nav, number), state) for number in (9980, 601, 602, 603)} == {9980: False, 601: True, 602: False, 603: False}
    assert above(includes, control(nav, 601), state) == "512"


def test_the_menu_of_all_tracks_has_what_its_two_menus_had():
    from lexmedia import music
    for language in ("en", "ru"):
        say = music.texts(language)
        item = {row["choice"]: (row["label"], row["glyph"]) for row in music.sheet("track", say)[1]}
        rows = music.sheet("more", say, manage="Manage", tracks=True)[1]
        assert [row["choice"] for row in rows] == ["queue:next", "queue:end", "run:NotifyAll(script.lexmedia,manage_libraries)"]
        assert {row["choice"]: (row["label"], row["glyph"]) for row in rows[:2]} == {choice: item[choice] for choice in ("queue:next", "queue:end")}


@pytest.mark.parametrize("path, both", [(ALL_TRACKS, True), (ALBUMS, False), (ROOTS[2], False)])
def test_the_dots_of_the_header_offer_the_queue_only_over_tracks(music_area, monkeypatch, path, both):  # noqa: F811
    area, player = music_area
    opened, told = [], {}
    monkeypatch.setattr(area, "label", lambda name: path if name == "Container.FolderPath" else "")
    monkeypatch.setattr(area, "tell", lambda **values: told.update(values))
    monkeypatch.setattr(area.kodi, "show_sheet", lambda *a, **k: opened.append(a), raising=False)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda _: False)
    monkeypatch.setattr(area, "page_songs", lambda: pytest.fail("a large library takes seconds, the menu must not wait for it"))
    area.open_sheet("more")
    (_, _, rows), = opened
    assert ("queue:next" in [row["choice"] for row in rows]) is both
    assert (told.get("menu_kind") == "page") is both


def test_the_libraries_of_the_header_come_from_the_list(music_area, monkeypatch):  # noqa: F811
    from lexmedia import libraries
    area, _ = music_area
    state = libraries.from_settings("4213", ())
    for given in (("shows", "tags", ["Anime"]), ("movies", "tags", ["Kids"])):
        state = libraries.add(*given, state)
    state, opened = libraries.set_hidden("own2", libraries.rename("own1", state, "1984"), True), []
    monkeypatch.setattr(area.library_list, "now", lambda: (state, {}))
    monkeypatch.setattr(area, "label", lambda _: "")
    monkeypatch.setattr(area.kodi, "show_sheet", lambda *a, **k: opened.append(a), raising=False)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda _: False)
    area.open_sheet("library")
    (_, _, rows), = opened
    assert [(row["label"], row["glyph"]) for row in rows] == [("Radio", "Radio"), ("TV shows", "Tv"), ("1984", "Tv"), ("Movies", "Movie"), ("Music", "MusicNote")]


def test_the_songs_of_all_tracks_are_read_once_one_of_the_two_is_chosen(music_area, monkeypatch):  # noqa: F811
    area, player = music_area
    put, whole = [], [{"file": "a.mp3", "songid": 1}, {"file": "b.mp3", "songid": 2}]
    monkeypatch.setattr(area, "label", lambda name: ALL_TRACKS if name == "Container.FolderPath" else "")
    monkeypatch.setattr(area.kodi, "home", lambda: SimpleNamespace(getProperty=lambda name: {"lm.menu.kind": "page"}.get(name, ""), setProperty=lambda *_: None))
    monkeypatch.setattr(area.kodi, "show_sheet", lambda *_, **__: None, raising=False)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda _: False)
    monkeypatch.setattr(area, "page_songs", lambda: whole)
    monkeypatch.setattr(area, "enqueue", lambda songs, following: put.append((songs, following)))
    area.open_sheet("more")
    area.queue_choice("next")
    area.queue_choice("end")
    assert put == [(whole, True), (whole, False)]


# the list goes up under the header

def list_top(nav, state):
    return place(nav, control(nav, 51), state)[1]


SUMS = [  # (song, its place on the screen of the list, bar, the slides that hold, where its row ends)
    (1, 0, False, [], 230 + 72), (1, 0, True, [], 230 + 72),
    (5, 4, False, [], 230 + 5 * 72), (5, 4, True, [], 230 + 5 * 72),  # 590 of 654
    (6, 5, False, [56 - 230], 56 + 6 * 72), (6, 5, True, [56 - 230], 56 + 6 * 72),
    (8, 7, False, [56 - 230], 56 + 8 * 72), (8, 7, True, [56 - 230], 56 + 8 * 72),  # 632 of 654
    (9, 8, False, [56 - 230], 56 + 9 * 72),  # 704 of 720: nine rows fit
    (9, 8, True, [56 - 230, -72], 56 + 8 * 72),  # 704 would be under the bar, one row up is 632
    (10, 9, False, [56 - 230, -72], 56 + 9 * 72),  # the list has ten rows, 776 of 720: one row up
    (10, 9, True, [56 - 230, -72, -72], 56 + 8 * 72)]  # and one more for the bar


@pytest.mark.parametrize("name", [*WITH_SONGS, "all tracks"])
@pytest.mark.parametrize("song, position, bar, slides, ends", SUMS)
def test_the_sums_of_the_list_under_the_header(nav, name, song, position, bar, slides, ends):
    page = BLOCK["all tracks"][0] if name == "all tracks" else PAGES[name]
    state = State(nav, focus="51", items=500, item=song, position=position, true=("Player.HasAudio",) if bar else (), **page)
    group = next(part for part in chain(nav, control(nav, 51)) if part.get("type") == "group")
    assert sorted(slid(group, state)) == sorted(slides)
    assert list_top(nav, state) + (position + 1) * ROW == LIST + sum(slides) + (position + 1) * ROW == ends


@pytest.mark.parametrize("parent", [False, True])
@pytest.mark.parametrize("bar", [False, True])
@pytest.mark.parametrize("count", [3, 9, 10, 500])
def test_the_song_with_the_focus_is_whole_between_the_header_and_the_bar(nav, count, bar, parent):
    """Wherever the list has been scrolled to. With Kodi's ".." every song stands one row lower."""
    rows = count + parent
    for song in {1, 5, 6, 8, 9, 10, count - 1, count} & set(range(1, count + 1)):
        index = song - 1 + parent
        for first in range(max(0, index - ROWS + 1), min(index, max(0, rows - ROWS)) + 1):
            for page in (PAGES["album"], PAGES["songs"], BLOCK["all tracks"][0]):
                state = State(nav, focus="51", items=count, item=song, position=index - first, true=("Player.HasAudio",) if bar else (), **page)
                top = list_top(nav, state) + (index - first) * ROW
                assert top >= HEADER and top + ROW <= (BAR if bar else SCREEN), (song, first, top)


def test_the_list_has_ten_rows(nav):
    rows = control(nav, 51)
    assert float(rows.findtext("height")) / SCALE == ROWS * ROW == float(rows.find("itemlayout").get("height")) / SCALE * ROWS


@pytest.mark.parametrize("focus, up", [("51", False), ("601", True), ("602", True), ("9980", True), ("9001", False), ("8000", False)])
def test_the_page_comes_down_again_for_its_cover_and_for_the_arrow(nav, focus, up):
    state = State(nav, ALBUM, focus=focus, items=500, item=20, position=9)
    assert (list_top(nav, state) == LIST) is up


def test_the_chips_of_all_tracks_bring_its_cover_back(nav):
    for focus in ("512", "514", "518", "515"):
        assert list_top(nav, State(nav, ALL_TRACKS, focus=focus, items=500, item=20, position=9)) == LIST


def test_the_pointer_over_the_arrow_moves_nothing(nav):
    assert list_top(nav, State(nav, ALBUM, focus="9980", items=500, item=20, position=3, true=("Window.IsVisible(99)",))) == HEADER


def test_the_pages_keep_their_place_while_play_begins(nav):
    assert list_top(nav, State(nav, ALBUM, focus="51", items=500, item=20, position=9, starting="1")) == LIST


@pytest.mark.parametrize("name", PAGES)
def test_a_solid_strip_covers_what_goes_under_the_header(nav, name):
    state = State(nav, **PAGES[name])
    strip, = (one for one in control(nav, 5000).findall("control[@type='image']") if one.findtext("texture") == "lexmedia/white.png")
    assert strip.find("texture").get("colordiffuse") == "$VAR[LM_Profile_background]"
    assert [float(strip.findtext(side) or 0) / SCALE for side in ("left", "top", "width", "height")] == [72, 0, 1208, HEADER]
    assert shown(nav, strip, state) is (name not in ("artist", "folder"))
    order = [*nav.iter("control")]
    assert order.index(control(nav, 51)) < order.index(strip) < order.index(control(nav, 9980))


def test_the_buttons_over_the_rows_stand_where_the_rows_are(nav):
    state = State(nav, ALBUM, focus="51", items=500, item=20, position=9)
    for down in (state, State(nav, ALBUM)):
        for k, base in itertools.product(range(ROWS), (5311, 5331, 5341)):
            assert place(nav, control(nav, base + k), down)[1] == list_top(nav, down) + 12 + k * ROW
