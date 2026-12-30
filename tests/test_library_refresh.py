"""Refresh in the header of a library looks for new files of that library alone. Kodi has one scan of videos at a time and ends it when asked for another."""
import contextlib
import importlib
import re
import sys
import threading
import xml.etree.ElementTree as ET
from types import ModuleType, SimpleNamespace
from urllib.parse import unquote

import pytest
from builder.areas.shared import CHIP_PLACES, HeaderPlace
from builder.template import SCALE
from fake_kodi_library import FakeKodi
from kodi_walk import Walk
from test_helper_python_3_8 import Properties, areas  # noqa: F401
from test_home_refresh import home, music_area  # noqa: F401
from test_music_tree_skin import FOLDERS as MUSIC_TAB

FILMS, CARTOONS, SHOWS, MIXED = "/films/", "smb://nas/drawn & more/", "/shows/", "/mixed/"
SOURCES = (FILMS, CARTOONS, SHOWS)


def film(number, folder, *tags):
    return {"movieid": number, "file": f"{folder}Film {number}/film.mkv", "tag": [*tags]}


def episode(number, folder):
    return {"episodeid": number, "file": f"{folder}Show/S01E{number:02}.mkv"}


HELD = {"movies": (film(1, FILMS), film(2, FILMS), film(3, CARTOONS, "Cartoons")), "episodes": (episode(1, SHOWS),)}


def in_kodi(command):
    """The folders Kodi goes through at this command, as its CMultiPathDirectory::GetPaths takes them apart; None for all it knows."""
    found = re.fullmatch(r'UpdateLibrary\(video(?:,"(.+)")?\)', command)
    path = found[1]
    if path is None:
        return None
    path = path.replace('\\"', '"').replace("\\\\", "\\")
    return [unquote(part) for part in path[len("multipath://"):].rstrip("/").split("/")] if path.startswith("multipath://") else [path]


@pytest.fixture
def kodi(home, monkeypatch):  # noqa: F811
    """`log` has the folders of each scan and STOPPED for one that was ended by the next; `pressed(name)` is the button of that library. own1 is one of a tag."""
    scans = importlib.import_module(f"{home.area.__package__}.video_scan")
    state = SimpleNamespace(home=home, log=[], props=Properties(), chosen={}, library=FakeKodi(sources=SOURCES, **HELD), begins=True, turning=[],
                            pressed=scans.scan, libraries=scans.libraries.add("movies", "tags", ["Cartoons"], scans.libraries.sound({"hidden": ["music"]})), own=scans.libraries)
    started = home.listener.start

    def hear(arguments):
        if arguments[0] != "refresh":
            started(arguments)

    @contextlib.contextmanager
    def heard_later():
        """What the service is told meanwhile reaches the queue at the end."""
        waiting = []
        with monkeypatch.context() as patch:
            patch.setattr(home.listener, "start", waiting.append)
            yield
        for arguments in waiting:
            hear(arguments)

    def builtin(command, wait=False):
        assert not wait, "Kodi holds the lock of Python until such a command is done"
        if "video" in home.scans:
            home.scans.remove("video")
            state.log.append("STOPPED")
        elif state.begins:
            state.log.append(in_kodi(command))
            home.scans.append("video")
            home.listener.onScanStarted("video")

    def call(method, params):
        state.turning.append(state.props.get("lm.scan", ""))
        return state.library.call(method, params)

    monkeypatch.setattr(home.area.kodi, "home", lambda: state.props)
    monkeypatch.setattr(home.area.kodi, "call", call)
    monkeypatch.setattr(home.area.xbmc, "executebuiltin", builtin)
    monkeypatch.setattr(scans.library_list, "now", lambda: (state.libraries, state.chosen))
    monkeypatch.setattr(home.listener, "start", hear)
    state.heard_later = heard_later
    return state


def ends(kodi):
    """The scan that runs comes to its end."""
    kodi.home.listener.onScanFinished(kodi.home.scans.pop(0))


def somebody_begins(kodi):
    kodi.home.scans.append("video")
    kodi.home.listener.onScanStarted("video")


# the folders

@pytest.mark.parametrize("name, folders", [("movies", [FILMS, CARTOONS]), ("own1", [FILMS, CARTOONS]), ("shows", [SHOWS])])
def test_a_library_is_looked_for_in_the_sources_of_its_kind(kodi, name, folders):
    """Only the tag of a film tells a cartoon, and that comes with the scan."""
    kodi.pressed(name)
    assert kodi.log == [folders]


def test_a_source_of_two_libraries_belongs_to_both(kodi):
    kodi.library = FakeKodi(sources=(FILMS, MIXED, SHOWS), movies=(film(1, FILMS), film(2, MIXED)), episodes=(episode(1, SHOWS), episode(2, MIXED)))
    kodi.pressed("movies")
    ends(kodi)
    kodi.pressed("shows")
    assert kodi.log == [[FILMS, MIXED], [MIXED, SHOWS]]


@pytest.mark.parametrize("name, folders", [("movies", [FILMS, CARTOONS, "/new films/"]), ("shows", [SHOWS, "/new films/"])])
def test_a_source_nothing_was_found_in_yet_is_looked_through_for_every_library(kodi, name, folders):
    kodi.library.sources = (*SOURCES, "/new films/")
    kodi.pressed(name)
    assert kodi.log == [folders]


def test_a_source_of_several_folders_is_looked_through_folder_by_folder(kodi):
    kodi.library.sources = ("multipath://%2ffilms%2f/smb%3a%2f%2fnas%2fdrawn%20%26%20more%2f/", SHOWS)
    kodi.pressed("movies")
    assert kodi.log == [[FILMS, CARTOONS]]


@pytest.mark.parametrize("chosen", [["/films/new/"], ["/films/new/", "smb://nas/a, b/", "/100% + \"more\"/"], ["C:\\Films\\"], ["\\\\server\\films\\", "D:\\"]])
def test_the_chosen_folders_are_looked_through_and_no_other(kodi, chosen):
    kodi.chosen = {"movies": chosen, "shows": ["/elsewhere/"]}
    kodi.pressed("movies")
    assert kodi.log == [chosen]


def test_the_folders_of_another_library_of_films_do_not_count(kodi):
    kodi.libraries = kodi.own.add("movies", "folders", [CARTOONS], kodi.own.sound({}))
    kodi.pressed("movies")
    assert kodi.log == [[FILMS]]


@pytest.mark.parametrize("by, values", [("tags", ["Cartoons"]), ("genres", ["Animation"])])
@pytest.mark.parametrize("kind, chosen, folders", [("movies", [FILMS], [FILMS, CARTOONS, "/new films/"]), ("shows", [SHOWS], [SHOWS, "/new films/"])])
def test_a_library_of_a_tag_or_a_genre_is_looked_for_beyond_the_folders_of_movies_or_shows(kodi, by, values, kind, chosen, folders):
    """What has the tag may lie in any source, also in one that belongs to another library of folders."""
    kodi.library.sources = (*SOURCES, "/new films/")
    kodi.chosen = {kind: chosen}
    kodi.libraries = kodi.own.add(kind, "folders", [CARTOONS if kind == "movies" else SHOWS], kodi.own.add(kind, by, values, kodi.own.sound({})))
    kodi.pressed("own1")
    ends(kodi)
    kodi.pressed("own2")
    ends(kodi)
    kodi.pressed(kind)
    assert kodi.log == [folders, [CARTOONS if kind == "movies" else SHOWS], chosen], "those of folders look through theirs alone"


@pytest.mark.parametrize("sources, held", [((), {}), ((SHOWS,), {"episodes": HELD["episodes"]}), ((SHOWS, "/downloads/"), {"episodes": HELD["episodes"]})],
                         ids=["nothing at all", "none of this kind", "none of this kind and a source of nothing"])
def test_the_first_film_is_looked_for_everywhere(kodi, sources, held):
    kodi.library = FakeKodi(sources=sources, **held)
    kodi.pressed("movies")
    assert kodi.log == [None]


def test_a_show_on_two_disks_is_looked_for_on_both(kodi):
    """Kodi tells one folder of such a show, so its episodes are asked for."""
    show = {"tvshowid": 1, "file": f"{SHOWS}Show/"}
    kodi.library = FakeKodi(sources=(SHOWS, MIXED, FILMS), movies=(film(1, FILMS), film(2, MIXED)), shows=(show,), episodes=(episode(1, SHOWS), episode(2, MIXED)))
    kodi.pressed("shows")
    assert kodi.log == [[SHOWS, MIXED]]


def test_films_left_out_of_every_library_and_music_videos_are_not_new_to_a_source(kodi):
    clip = {"musicvideoid": 1, "file": "/clips/Clip.mkv"}
    kodi.library = FakeKodi(sources=(*SOURCES, "/archive/", "/clips/"), movies=(*HELD["movies"], film(9, "/archive/")), episodes=HELD["episodes"], music_videos=(clip,))
    kodi.chosen = {"movies": [FILMS]}
    kodi.pressed("shows")
    assert kodi.log == [[SHOWS]]


@pytest.mark.parametrize("address", ["plugin://plugin.video.jellyfin/films/1/film.strm", "rar://%2Ffilms%2Fa.rar/film.mkv", "bluray://udf%3a%2f%2f/BDMV/00800.mpls"])
def test_titles_no_folder_leads_to_do_not_widen_the_scan(kodi, address):
    kodi.library = FakeKodi(sources=SOURCES, movies=(*HELD["movies"], {**film(9, FILMS), "file": address}), episodes=HELD["episodes"])
    kodi.pressed("movies")
    assert kodi.log == [[FILMS, CARTOONS]]


def test_titles_outside_every_source_are_not_left_out(kodi):
    """Kodi tells its sources without the name and the password in their addresses."""
    kodi.library = FakeKodi(sources=SOURCES, movies=(*HELD["movies"], film(9, "smb://somebody:secret@nas/films/")), episodes=HELD["episodes"])
    kodi.pressed("movies")
    ends(kodi)
    kodi.pressed("shows")
    assert kodi.log == [None, [SHOWS]]


def test_home_looks_everywhere_and_asks_nothing(kodi):
    kodi.home.area.scan_library()
    assert kodi.log[0] is None and not [method for method, _ in kodi.library.asked if method.startswith(("Video", "Files"))]


# the turns

def test_the_button_turns_before_the_folders_are_known_and_rests_at_the_end(kodi):
    kodi.pressed("shows")
    assert set(kodi.turning) == {"shows"} and kodi.props["lm.scan"] == "shows"
    ends(kodi)
    assert not kodi.props.get("lm.scan")


@pytest.mark.parametrize("first, second", [("movies", "movies"), ("all", "movies"), ("all", "all")])
def test_a_second_press_does_not_stop_the_scan(kodi, first, second):
    kodi.pressed(first)
    kodi.pressed(second)
    assert len(kodi.log) == 1
    ends(kodi)
    assert len(kodi.log) == 1 and not kodi.props.get("lm.scan")


def test_another_library_waits_for_its_turn(kodi):
    kodi.pressed("movies")
    kodi.pressed("shows")
    kodi.pressed("own1")
    kodi.pressed("shows")
    assert kodi.log == [[FILMS, CARTOONS]] and kodi.props["lm.scan"] == "movies,shows,own1"
    ends(kodi)
    assert kodi.log == [[FILMS, CARTOONS], [SHOWS]] and kodi.props["lm.scan"] == "shows,own1"
    ends(kodi)
    ends(kodi)
    assert kodi.log == [[FILMS, CARTOONS], [SHOWS], [FILMS, CARTOONS]] and not kodi.props.get("lm.scan")


def test_refresh_on_home_comes_after_the_scan_of_one_library(kodi):
    kodi.pressed("movies")
    kodi.home.area.scan_library()
    assert kodi.log[0] == [FILMS, CARTOONS] and None not in kodi.log
    ends(kodi)
    assert kodi.log[-1] is None and kodi.props["lm.scan"] == "all"


def test_a_library_waits_for_the_end_of_a_scan_of_somebody_else(kodi):
    """That one may go through one folder only."""
    somebody_begins(kodi)
    kodi.pressed("movies")
    assert not kodi.log and kodi.props["lm.scan"] == "movies"
    ends(kodi)
    assert kodi.log == [[FILMS, CARTOONS]]


def test_refresh_on_home_adds_nothing_to_a_scan_of_somebody_else(kodi):
    somebody_begins(kodi)
    kodi.home.area.scan_library()
    ends(kodi)
    assert not kodi.log and not kodi.props.get("lm.scan")


def test_a_scan_that_cleans_at_its_end_is_one_scan(kodi):
    """Kodi can be told to do so (cleanonupdate). It tells of the end of the clean first."""
    kodi.pressed("movies")
    kodi.pressed("shows")
    for _ in range(2):
        with kodi.heard_later():
            kodi.home.listener.onCleanFinished("video")
            ends(kodi)
    assert kodi.log == [[FILMS, CARTOONS], [SHOWS]] and not kodi.props.get("lm.scan")


def test_a_scan_that_does_not_begin_gives_the_button_back(kodi):
    kodi.pressed("shows")
    ends(kodi)
    kodi.begins = False
    kodi.pressed("movies")
    kodi.home.listener.onScanStarted("music")
    assert kodi.log == [[SHOWS]] and not kodi.props.get("lm.scan")
    kodi.begins = True
    kodi.pressed("movies")
    assert kodi.log == [[SHOWS], [FILMS, CARTOONS]]


def test_a_scan_that_waits_in_kodi_keeps_its_place(kodi, monkeypatch):
    """Kodi does one thing with its library at a time, and it may be busy with one film for a while."""
    monkeypatch.setattr(kodi.home.area.xbmc, "executebuiltin", lambda command: (kodi.log.append(in_kodi(command)), kodi.home.scans.append("video")))
    kodi.pressed("movies")
    kodi.pressed("shows")
    assert kodi.props["lm.scan"] == "movies,shows" and len(kodi.log) == 1
    kodi.home.listener.onScanStarted("video")
    ends(kodi)
    assert kodi.log == [[FILMS, CARTOONS], [SHOWS]] and kodi.props["lm.scan"] == "shows"


def test_a_failure_gives_the_button_back(kodi, monkeypatch):
    def fails(method, params):
        raise UnicodeEncodeError("utf-8", "\udce9", 0, 1, "a name that is no text")
    with monkeypatch.context() as patch:
        patch.setattr(kodi.home.area.kodi, "call", fails)
        with pytest.raises(UnicodeEncodeError):
            kodi.pressed("movies")
    kodi.pressed("shows")
    assert kodi.log == [[SHOWS]]


def test_an_end_that_is_heard_while_the_next_scan_is_begun_waits(kodi, monkeypatch):
    """Commands run in threads of their own, and nothing but the lock keeps the queue in order."""
    kodi.pressed("movies")
    kodi.pressed("shows")
    kodi.pressed("own1")
    begins, others = kodi.home.area.xbmc.executebuiltin, []

    def builtin(command):
        begins(command)
        if not others:
            others.append(threading.Thread(target=ends, args=(kodi,)))
            others[0].start()
            others[0].join(.2)
            assert others[0].is_alive() and kodi.props["lm.scan"] == "shows,own1"

    monkeypatch.setattr(kodi.home.area.xbmc, "executebuiltin", builtin)
    ends(kodi)
    others[0].join()
    assert kodi.log == [[FILMS, CARTOONS], [SHOWS], [FILMS, CARTOONS]] and kodi.props["lm.scan"] == "own1"


def test_the_next_scan_waits_until_kodi_is_done_with_the_one_before(kodi, monkeypatch):
    """Kodi tells of the end while the scan still counts as running."""
    kodi.pressed("movies")
    kodi.pressed("shows")

    def wait_for(ready, steps=60):
        if not ready():
            kodi.home.scans.clear()
        return ready()

    monkeypatch.setattr(kodi.home.area.kodi, "wait_for", wait_for)
    kodi.home.listener.onScanFinished("video")
    assert kodi.log == [[FILMS, CARTOONS], [SHOWS]]


def test_the_next_scan_begins_while_kodi_draws_nothing(kodi, monkeypatch):
    """Its conditions stay what they were in the last picture, as on a TV that is switched off meanwhile."""
    kodi.pressed("movies")
    kodi.pressed("shows")
    seen = kodi.home.area.xbmc.getCondVisibility
    monkeypatch.setattr(kodi.home.area.xbmc, "getCondVisibility", lambda condition: condition == "Library.IsScanningVideo" or seen(condition))
    ends(kodi)
    assert kodi.log == [[FILMS, CARTOONS], [SHOWS]]


def test_nobody_elses_scan_is_stopped_for_the_next_library(kodi):
    """It has begun before the service comes to the next one, which then waits for its end."""
    kodi.pressed("movies")
    kodi.pressed("shows")
    with kodi.heard_later():
        ends(kodi)
        somebody_begins(kodi)
    assert kodi.log == [[FILMS, CARTOONS]] and kodi.props["lm.scan"] == "shows"
    ends(kodi)
    assert kodi.log == [[FILMS, CARTOONS], [SHOWS]]


@pytest.mark.parametrize("work", ["scan", "clean"])
def test_what_somebody_begins_while_the_folders_are_asked_for_is_left_alone(kodi, monkeypatch, work):
    call = kodi.home.area.kodi.call

    def meanwhile(method, params):
        if not kodi.home.scans:
            kodi.home.scans.append("video")
        return call(method, params)

    with monkeypatch.context() as patch:
        patch.setattr(kodi.home.area.kodi, "call", meanwhile)
        kodi.pressed("movies")
    assert not kodi.log and kodi.props["lm.scan"] == "movies"
    if work == "scan":
        kodi.home.listener.onScanStarted("video")
        ends(kodi)
    else:
        kodi.home.listener.onCleanFinished(kodi.home.scans.pop())
    assert kodi.log == [[FILMS, CARTOONS]], "after the work of somebody else"
    ends(kodi)
    assert not kodi.props.get("lm.scan")


def test_the_end_of_another_scan_that_is_heard_late_takes_nobodys_turn(kodi):
    somebody_begins(kodi)
    kodi.home.scans.clear()
    kodi.pressed("movies")
    kodi.pressed("shows")
    kodi.home.listener.onScanFinished("video")
    assert kodi.log == [[FILMS, CARTOONS]] and kodi.props["lm.scan"] == "movies,shows"


def test_the_turns_go_on_while_another_skin_is_on(kodi):
    kodi.pressed("movies")
    kodi.pressed("shows")
    kodi.home.skin = "skin.estuary"
    ends(kodi)
    ends(kodi)
    assert kodi.log == [[FILMS, CARTOONS], [SHOWS]] and not kodi.props.get("lm.scan")


@pytest.mark.parametrize("shown, asked", [("", "movies"), ("own1", "own1"), ("shows", "shows")])
def test_the_button_of_a_library_asks_for_the_one_that_is_shown(areas, monkeypatch, shown, asked):  # noqa: F811
    scans = []
    monkeypatch.setattr(areas.library.video_scan, "scan", scans.append)
    monkeypatch.setattr(areas.library, "skin_string", lambda name: shown)
    areas.library.COMMANDS["library_refresh"]("")
    assert scans == [asked]


# the button

HOME, VIDEO, VIDEO_FOLDER, MUSIC, DOTS = "116", "317", "316", "518", "752"
SCANS_VIDEO, SCANS_MUSIC = "Library.IsScanningVideo", "Library.IsScanningMusic"
FOLDER = {"Skin.String(library_tab)": "folders", "lm.folder.at": "/films/", "lm.folder.name": "Films"}


def turning(skin_built, number, waiting, *facts, **properties):
    """Whether the button turns; it is one picture in any case, and the button takes the focus all the time."""
    file, here = {MUSIC: ("MyMusicNav.xml", (*MUSIC_TAB, "Window.IsActive(music)")),
                  HOME: ("Home.xml", ("Window.IsActive(home)",))}.get(number, ("Custom_1140_LexMediaLibrary.xml", ("Window.IsActive(1140)",)))
    names = [f"String.Contains(Window(home).Property(lm.scan),{name})" for name in waiting.split(",") if name]
    found = set()
    for at in ("", number):
        walk = Walk(skin_built, file, {"lm.scan": waiting, **properties}, (*here, *names, *facts))
        button = walk.one(number)
        assert walk.can_focus(button)
        walk.at = at
        drawn = [image.findtext("texture") for image in walk.parents[button].iter("control") if image.get("type") == "image" and walk.shown(image)]
        picture, = [name for name in drawn if name.endswith(("spinner.png", "icons/Refresh.png"))]
        found.add(picture.endswith("spinner.png"))
    turns, = found
    return turns


@pytest.mark.parametrize("number, held", [(VIDEO, {}), (VIDEO_FOLDER, FOLDER)])
@pytest.mark.parametrize("shown", ["", "movies", "own1", "shows"])
def test_the_button_turns_while_its_library_waits_or_is_scanned(skin_built, number, held, shown):
    state = {**held, "Skin.String(library)": shown}
    mine = shown or "movies"
    other = next(name for name in ("movies", "own1", "shows") if name != mine)
    turns = lambda waiting, *facts: turning(skin_built, number, waiting, *facts, **state)
    assert not turns("")
    assert turns(mine) and turns(mine, SCANS_VIDEO) and turns(f"{other},{mine}", SCANS_VIDEO)
    assert not turns(other, SCANS_VIDEO), "the others can be asked for meanwhile"
    assert turns("all", SCANS_VIDEO) and turns(f"{other},all", SCANS_VIDEO)
    assert turns("", SCANS_VIDEO), "a scan that somebody else began goes through everything"
    assert not turns("", SCANS_MUSIC)


def test_the_button_of_music_turns_until_the_last_chosen_folder_is_scanned(skin_built):
    assert turning(skin_built, MUSIC, "", SCANS_MUSIC) and turning(skin_built, MUSIC, "", **{"lm.music.scan.next": "key:1"})
    assert not turning(skin_built, MUSIC, "movies", SCANS_VIDEO)


@pytest.mark.parametrize("libraries", [{}, {f"Skin.String({CHIP_PLACES[0][1]})": "movies", f"Skin.String({CHIP_PLACES[1][1]})": "music"}])
def test_the_button_of_home_turns_while_films_or_music_are_scanned_or_music_waits(skin_built, libraries):
    turns = lambda *facts, **properties: turning(skin_built, HOME, "", *facts, **libraries, **properties)
    assert turns(SCANS_VIDEO) and turns(SCANS_MUSIC) and turns(SCANS_VIDEO, SCANS_MUSIC)
    assert turns(**{"lm.music.scan.next": "key:1"}), "between two chosen folders of music no scan runs"
    assert not turns()


def test_the_dots_of_a_library_lead_to_its_folders_alone(skin_built):
    walk = Walk(skin_built, "Custom_1142_LexMediaSheet.xml", {"lm.sheet": "more"})
    walk.run([(way.get("condition"), way.text) for way in walk.root.findall("onload")])
    assert walk.at == DOTS and not walk.refused
    assert walk.key("ondown").at == walk.key("onup").at == DOTS
    rows = [one for one in walk.root.find(".//control[@id='750']").iter("control") if one.get("type") == "button"]
    assert [one.get("id") for one in rows] == [DOTS]
    assert "UpdateLibrary" not in "".join(way.text or "" for way in walk.root.iter("onclick"))


def test_a_helper_that_starts_anew_waits_for_no_scan_of_before(areas, monkeypatch):  # noqa: F811
    monkeypatch.setitem(sys.modules, "xbmcplugin", ModuleType("xbmcplugin"))
    listener = importlib.import_module("lexmedia.listener")
    props = Properties({"lm.scan": "movies,shows"})
    monkeypatch.setattr(listener.kodi, "home", lambda: props)
    heard = []
    monkeypatch.setattr(listener, "Listener", lambda: heard.append("listens"))
    monkeypatch.setattr(listener.area_music, "scan_of_before", lambda: heard.append("asks"))
    listener.attend(None, lambda: True)
    assert not props.get("lm.scan") and heard == ["listens", "asks"], "else the end of a scan could come between the two"


def test_the_progress_of_kodi_leaves_the_buttons_of_the_header_free(skin_built):
    """The panel comes with every scan of videos, so over the header it would hide the button that turns."""
    panel = ET.parse(skin_built / "xml/DialogExtendedProgressBar.xml").getroot().find("controls/control")
    left, top, width = (float(panel.findtext(side)) / SCALE for side in ("left", "top", "width"))
    assert (top, left + width) == (HeaderPlace().under, HeaderPlace().right)
