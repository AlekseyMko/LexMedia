"""Refresh in the header of a library looks for new files of that library alone. Kodi has one scan of videos at a time and ends it when asked for another."""
import importlib
import re
from types import SimpleNamespace
from urllib.parse import unquote

import pytest
from fake_kodi_library import FakeKodi
from kodi_walk import Walk
from test_helper_python_3_8 import Properties, areas  # noqa: F401
from test_home_refresh import home, music_area  # noqa: F401
from test_music_tree_skin import FOLDERS as MUSIC_TAB

FILMS, CARTOONS, SHOWS, MIXED = "/films/", "smb://nas/drawn & more/", "/shows/", "/mixed/"
SOURCES = (FILMS, CARTOONS, SHOWS)


def film(number, folder, tag="Drama"):
    return {"movieid": number, "file": f"{folder}Film {number}/film.mkv", "tag": [tag]}


def show(number, folder):
    return {"tvshowid": number, "file": f"{folder}Show {number}/"}


HELD = {"movies": (film(1, FILMS), film(2, FILMS), film(3, CARTOONS, "Cartoons")), "shows": (show(1, SHOWS),)}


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
    """`log` has the folders of each scan and STOPPED for one that was ended by the next; `pressed(name)` is the button of that library."""
    scans = importlib.import_module(f"{home.area.__package__}.video_scan")
    state = SimpleNamespace(home=home, scans=scans, log=[], props=Properties(), chosen={}, library=FakeKodi(sources=SOURCES, **HELD), begins=True, turning=[],
                            pressed=scans.scan, module=scans)
    home.flags.add("Skin.HasSetting(hide_music)")
    started = home.listener.start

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
    monkeypatch.setattr(scans.library_folders, "load", lambda: state.chosen)
    monkeypatch.setattr(home.listener, "start", lambda arguments: None if arguments[0] == "refresh" else started(arguments))
    return state


def ends(kodi):
    """The scan that runs comes to its end."""
    kodi.home.listener.onScanFinished(kodi.home.scans.pop(0))


# the folders

@pytest.mark.parametrize("name, folders", [("movies", [FILMS]), ("cartoons", [CARTOONS]), ("shows", [SHOWS])])
def test_a_library_is_looked_for_in_the_sources_that_hold_it(kodi, name, folders):
    kodi.pressed(name)
    assert kodi.log == [folders]


def test_a_source_of_two_libraries_belongs_to_both(kodi):
    kodi.library = FakeKodi(sources=(FILMS, MIXED, SHOWS), movies=(film(1, FILMS), film(2, MIXED)), shows=(show(1, SHOWS), show(2, MIXED)))
    kodi.pressed("movies")
    ends(kodi)
    kodi.pressed("shows")
    assert kodi.log == [[FILMS, MIXED], [MIXED, SHOWS]]


@pytest.mark.parametrize("name, folders", [("movies", [FILMS, "/new films/"]), ("shows", [SHOWS, "/new films/"])])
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


def test_the_folders_chosen_for_another_library_do_not_count(kodi):
    kodi.chosen = {"cartoons": [CARTOONS]}
    kodi.pressed("movies")
    assert kodi.log == [[FILMS]]


@pytest.mark.parametrize("held", [{}, {"shows": HELD["shows"]}], ids=["nothing at all", "none of this library"])
def test_an_empty_library_is_looked_for_everywhere(kodi, held):
    kodi.library = FakeKodi(sources=(SHOWS,) if held else (), **held)
    kodi.pressed("movies")
    assert kodi.log == [None]


def test_titles_outside_every_source_are_not_left_out(kodi):
    kodi.library = FakeKodi(sources=SOURCES, movies=(*HELD["movies"], film(9, "/no longer a source/")), shows=HELD["shows"])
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
    kodi.pressed("cartoons")
    kodi.pressed("shows")
    assert kodi.log == [[FILMS]] and kodi.props["lm.scan"] == "movies,shows,cartoons"
    ends(kodi)
    assert kodi.log == [[FILMS], [SHOWS]] and kodi.props["lm.scan"] == "shows,cartoons"
    ends(kodi)
    ends(kodi)
    assert kodi.log == [[FILMS], [SHOWS], [CARTOONS]] and not kodi.props.get("lm.scan")


def test_refresh_on_home_comes_after_the_scan_of_one_library(kodi):
    kodi.pressed("movies")
    kodi.home.area.scan_library()
    assert kodi.log[0] == [FILMS] and None not in kodi.log
    ends(kodi)
    assert kodi.log[-1] is None and kodi.props["lm.scan"] == "all"


def test_a_scan_that_somebody_else_began_is_left_alone(kodi):
    kodi.home.scans.append("video")
    kodi.pressed("movies")
    assert not kodi.log and not kodi.props.get("lm.scan")
    ends(kodi)
    kodi.pressed("movies")
    assert kodi.log == [[FILMS]]


def test_a_scan_that_does_not_begin_gives_the_button_back(kodi):
    kodi.begins = False
    kodi.pressed("movies")
    assert not kodi.log and not kodi.props.get("lm.scan")
    kodi.begins = True
    kodi.pressed("movies")
    assert kodi.log == [[FILMS]]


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
    assert kodi.log == [[FILMS], [SHOWS]]


def test_nobody_elses_scan_is_stopped_for_the_next_library(kodi):
    kodi.pressed("movies")
    kodi.pressed("shows")
    kodi.home.scans.append("video")
    ends(kodi)
    assert kodi.log == [[FILMS]] and not kodi.props.get("lm.scan"), "the button is free again"


def test_the_turns_go_on_while_another_skin_is_on(kodi):
    kodi.pressed("movies")
    kodi.pressed("shows")
    kodi.home.skin = "skin.estuary"
    ends(kodi)
    ends(kodi)
    assert kodi.log == [[FILMS], [SHOWS]] and not kodi.props.get("lm.scan")


@pytest.mark.parametrize("shown, asked", [("", "movies"), ("cartoons", "cartoons"), ("shows", "shows")])
def test_the_button_of_a_library_asks_for_the_one_that_is_shown(areas, monkeypatch, shown, asked):  # noqa: F811
    scans = []
    monkeypatch.setattr(areas.library.video_scan, "scan", scans.append)
    monkeypatch.setattr(areas.library, "skin_string", lambda name: shown)
    areas.library.COMMANDS["library_refresh"]("")
    assert scans == [asked]


# the button

VIDEO, VIDEO_FOLDER, MUSIC, DOTS = "317", "316", "518", "752"
SCANS_VIDEO, SCANS_MUSIC = "Library.IsScanningVideo", "Library.IsScanningMusic"
FOLDER = {"Skin.String(library_tab)": "folders", "lm.folder.at": "/films/", "lm.folder.name": "Films"}


def turning(skin_built, number, waiting, *facts, **properties):
    """Whether the button turns, and whether it still takes the focus."""
    file, here = ("MyMusicNav.xml", (*MUSIC_TAB, "Window.IsActive(music)")) if number == MUSIC else ("Custom_1140_LexMediaLibrary.xml", ("Window.IsActive(1140)",))
    names = [f"String.Contains(Window(home).Property(lm.scan),{name})" for name in waiting.split(",") if name]
    walk = Walk(skin_built, file, {"lm.scan": waiting, **properties}, (*here, *names, *facts))
    button = walk.one(number)
    assert walk.shown(button) and walk.can_focus(button), "it is there all the time, also for the focus"
    around = walk.parents[button]
    spinners = [walk.shown(walk.parents[image]) for image in around.iter("control") if image.findtext("texture") == "lexmedia/spinner.png"]
    icons = [image for image in around.iter("control") if (image.findtext("texture") or "").endswith("icons/Refresh.png")]
    assert spinners and icons and any(map(walk.shown, icons)) is not any(spinners)
    return any(spinners)


@pytest.mark.parametrize("number, held", [(VIDEO, {}), (VIDEO_FOLDER, FOLDER)])
@pytest.mark.parametrize("shown", ["", "movies", "cartoons", "shows"])
def test_the_button_turns_while_its_library_waits_or_is_scanned(skin_built, number, held, shown):
    state = {**held, "Skin.String(library)": shown}
    mine = shown or "movies"
    other = next(name for name in ("movies", "cartoons", "shows") if name != mine)
    turns = lambda waiting, *facts: turning(skin_built, number, waiting, *facts, **state)
    assert not turns("")
    assert turns(mine) and turns(mine, SCANS_VIDEO) and turns(f"{other},{mine}", SCANS_VIDEO)
    assert not turns(other, SCANS_VIDEO), "the others can be asked for meanwhile"
    assert turns("all", SCANS_VIDEO) and turns(f"{other},all", SCANS_VIDEO)
    assert turns("", SCANS_VIDEO), "a scan that somebody else began goes through everything"
    assert not turns("", SCANS_MUSIC)


def test_the_button_of_music_turns_while_music_is_scanned(skin_built):
    assert turning(skin_built, MUSIC, "", SCANS_MUSIC)
    assert not turning(skin_built, MUSIC, "movies", SCANS_VIDEO)


def test_the_dots_of_a_library_lead_to_its_folders_alone(skin_built):
    walk = Walk(skin_built, "Custom_1142_LexMediaSheet.xml", {"lm.sheet": "more"})
    walk.run([(way.get("condition"), way.text) for way in walk.root.findall("onload")])
    assert walk.at == DOTS and not walk.refused
    assert walk.key("ondown").at == walk.key("onup").at == DOTS
    rows = [one for one in walk.root.find(".//control[@id='750']").iter("control") if one.get("type") == "button"]
    assert [one.get("id") for one in rows] == [DOTS]
    assert "UpdateLibrary" not in "".join(way.text or "" for way in walk.root.iter("onclick"))


def test_the_button_of_music_scans_the_chosen_folders(areas, monkeypatch):  # noqa: F811
    assert areas.music.COMMANDS["music_refresh"] is areas.music.refresh
