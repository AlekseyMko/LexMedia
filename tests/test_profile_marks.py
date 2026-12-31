"""Kodi keeps the properties of the Home window when another profile is loaded. So whoever writes a new one decides here whether it goes then:
profile_marks forgets it, or it is in one of the two lists below."""
import ast
import re
from fnmatch import fnmatchcase
from pathlib import Path
from types import SimpleNamespace

import pytest
from home_properties import written_by, written_in

HELPER = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib/lexmedia"
LIBRARIES = ("movies", "shows", *(f"own{number}" for number in range(1, 9)))
ROWS_OF_HOME = tuple(map(str, range(102, 110)))
# what a name with a changing part stands for
FAMILIES = {**{f"{kind}.*": LIBRARIES for kind in ("chosen", "where", "filters")}, "held.*": (*LIBRARIES, *ROWS_OF_HOME, "any"), "pages.*": (*LIBRARIES, "home", "search"), "left.*": ("music", "radio"),
            "page.q*": ("1", "2", "3", "4"), "two.*": ("rail", "wide")}

OF_NO_PROFILE = (
    # what plays, its queue in Kodi and the sleep timer
    "chapter", "chapter.name", "chapter.path", "film.away", "film.path", "film.runs", "film.seen", "fit", "near_end.path", "next_ahead.path", "parking", "starting",
    "prompt", "prompt.*", "queue.at", "queue.counted", "queue.edits", "queue.followed", "queue.last", "queue.open", "queue.place", "queue.tail", "sleep.minutes", "sleep.token", "sleep.until",
    # where the focus is or was, what is open, and which way leads back
    "albums.seen", "at", "bar.in", "before.bar", "from", "hold", "home.anew", "home.kinds", "home.moved", "home.opened", "home.pick", "home.row", "home.way", "library.menu", "lettered", "library.anew", "lyrics", "lyrics.open",
    "manager.list", "menu", "menu.at", "menu.button", "menu.from", "menu.last", "menu.last.in", "menu.late", "menu.left", "menu.stays", "music.files", "music.focus", "music.leaves", "music.tab.chosen", "music.turned", "now.layout", "np.queue", "panel", "panel.back", "panel.row",
    "result.at", "return", "row", "search.focus", "settings.*", "kodi.at.*", "kodi.category", "sheet", "sheet.settling",
    # what the service or a call is doing now
    "asking", "fixing", "folder.browse", "folder.picker", "kodi.started", "listening", "music.scan.next", "q.building", "q.renamed", "q.stale", "q.typed", "ready", "scan", "sign", "signals", "turning",
    # times and flags that make a list or a picture be asked for
    "asked.*", "baked", "baked.albums", "folder.stamp",
)
WRITTEN_BEFORE_IT_IS_SHOWN = (
    # at every start of the service
    "folders.radio", "folders.stations", "libs.full",
    # before the number of their row, which profile_marks forgets, see test_home_of_another_profile
    "albums.*.*", "continue.*.*",
    # as the page, the sheet or the dialog opens
    "art.*", "tagchip.*.*", "tagrow.*.*", "tags.*", "ed.*", "cast.*.*", "file.text", "file.title", "form.*", "ticks", "ticks.last", "held", "number", "pick.*", "pl.*", "rate.*", "panel.*.*", "section.*", "sections.*", "sheet.*.*", "sheet.station", "sheet.title",
    "menu.album", "menu.artist", "menu.cover", "menu.file", "menu.folder", "menu.kind", "menu.row", "menu.song", "menu.title", "letter.*",
    "next.*.count", "next.episode", "next.fanart", "next.file", "next.info", "next.label", "next.open", "next.play", "next.plot", "next.ready", "next.season", "next.show.ident", "next.show.name",
    "next.still", "next.title",
    "p.cast", "p.count", "p.critics", "p.empty", "p.fact*", "p.failed", "p.fanart", "p.file", "p.info", "p.key", "p.kind", "p.loaded", "p.loading", "p.name", "p.part", "p.picture",
    "p.play", "p.plot", "p.plot.*", "p.poster", "p.retry", "p.role", "p.row", "p.score", "p.set", "p.set.name", "p.shows", "p.similar", "p.sound", "p.started", "p.titles", "p.trailer",
    "p.under", "p.watched", "p.words",
    # they count only beside a name that profile_marks forgets: season, last, station.open, radio.station, page.path
    "season.scope", "last.*", "station.name","radio.blur", "page.asked",
    # the settings of Kodi and of the profile, read as their page opens; what the page before said can stand there for a moment
    "absent.*", "clock.*", "kodi.[*].[*]", "kodi.level", "synced",
)


@pytest.fixture(scope="module")
def written(skin_built):
    names, rows = {name for file in (skin_built / "xml").glob("*.xml") for name in written_in(file.read_text(encoding="utf-8"))}, set()
    for file in HELPER.glob("*.py"):
        if file.stem != "profile_marks":
            more = written_by(file.stem, file.read_text(encoding="utf-8"))
            names, rows = names | more[0], rows | more[1]
    names = {name for name in names if not (".*." in name and name.partition(".")[0] in rows)}
    for family, members in FAMILIES.items():
        if family in names:
            names = names - {family} | {family.replace("*", member) for member in members}
    return SimpleNamespace(names=names, rows=rows)


@pytest.fixture(scope="module")
def marks():
    """Read as they are written: to import them would need Kodi. The chips of the seasons go by their names, all of them."""
    space = {"library": SimpleNamespace(LIBRARIES=LIBRARIES), "home_places": SimpleNamespace(ROW_NUMBERS=ROWS_OF_HOME)}
    for node in ast.parse((HELPER / "profile_marks.py").read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign):
            exec(compile(ast.Module([node], []), "profile_marks", "exec"), space)
    names, chips = set(space["NAMES"]), {f"season.{at}.name" for at in range(space["SEASONS"])}
    return SimpleNamespace(names=names - chips, rows={*space["ROWS"], *(["season"] if chips <= names else [])}, season=space["SEASON"])


def decided(name):
    return any(fnmatchcase(name, one) for one in (*OF_NO_PROFILE, *WRITTEN_BEFORE_IT_IS_SHOWN))


def test_every_property_goes_with_its_profile_or_is_known_to_stay(written, marks):
    assert sorted(name for name in written.names - marks.names if not decided(name)) == [], "does it hold something of one profile? Then into profile_marks, else into a list here"
    assert sorted(f"{name}.*" for name in written.rows - marks.rows if not decided(f"{name}.*.*")) == []


def test_the_lists_name_nothing_twice_and_nothing_that_is_gone(written, marks):
    """A name of profile_marks that a list here covers as well could leave profile_marks unseen."""
    assert sorted(name for name in marks.names if decided(name)) == [] and sorted(name for name in marks.rows if decided(f"{name}.*.*")) == []
    assert sorted(marks.names - written.names) == [] and sorted(marks.rows - written.rows) == []
    everything = {*written.names, *(f"{name}.*.*" for name in written.rows)}
    assert [one for one in (*OF_NO_PROFILE, *WRITTEN_BEFORE_IT_IS_SHOWN) if not any(fnmatchcase(name, one) for name in everything)] == []


def test_a_season_chip_shows_by_its_name_alone_which_is_written_last(skin_built, marks):
    """So only the names of the chips go with their profile: nothing else of a chip is seen without one, or before all of it is written."""
    from test_kodi_skin_next_episode import window
    page, seen = window(skin_built, "Custom_1141_LexMediaPage.xml"), 0
    said = (skin_built / "xml/Includes_LexMedia_Library.xml").read_text(encoding="utf-8")
    inks = {name: set(re.findall(r"lm\.season\.(\d+)\.", body)) for name, body in re.findall(r'<variable name="(\w+)">(.*?)</variable>', said, re.S)}

    def look(node, shown):
        nonlocal seen
        shown = shown | {one.text for one in node.findall("visible") if one.text}
        for one in (node.text or "", *node.attrib.values()):
            chips = set(re.findall(r"lm\.season\.(\d+)\.(?!name)", one)) | {chip for name in re.findall(r"\$VAR\[(\w+)\]", one) for chip in inks.get(name, ())}
            for chip in chips:
                seen += 1
                assert any(condition.startswith(f"!String.IsEmpty(Window(home).Property(lm.season.{chip}.name))") and "|" not in condition for condition in shown), (node.tag, one)
        for child in node:
            look(child, shown)

    look(page, frozenset())
    assert seen > 30 and marks.season[-1] == "name"


@pytest.mark.parametrize(("module", "source", "name"), [
    ("area_library", 'put("new", 1)', "new"),
    ("area_library", 'now(on_page, put, "new", 1)', "new"),
    ("area_library", 'def describe(page, put):\n    write("new", 1)', "new"),
    ("area_music", 'area_library.put(f"new.{at}", 1)', "new.*"),
    ("prompt", 'put(".new", 1)', "prompt.new"),
    ("area_music", 'tell(new_name="")', "new.name"),
    ("area_music", 'tell(**{f"new_{one}": ""})', "new.*"),
    ("area_music", 'tell(**{f"new_{one}": "" for one in found})', "new.*"),
    ("up_next", 'NEW = "lm.new"\nkodi.home().setProperty(NEW, "1")', "new"),
    ("library_folders", 'put(f"lm.new.{name}", "")', "new.*"),
    ("area_shared", 'xbmc.executebuiltin("SetProperty(lm.new,1,home)")', "new"),
    ("next_episode", 'def write():\n    texts = {"new": 1}\n    for name, one in texts.items():\n        put(name, one)', "next.new"),
])
def test_every_way_to_write_is_seen(module, source, name):
    assert written_by(module, source)[0] == {name}


@pytest.mark.parametrize(("module", "source"), [
    ("area_library", "put(name, 1)"),
    ("area_library", 'put(f"{name}.new", 1)'),
    ("area_library", "put(name_of(row), 1)"),
    ("area_library", 'put("new" if one else name, 1)'),
    ("area_library", "for name in names():\n    put(name, 1)"),
    ("area_library", 'def new(name):\n    put(name, 1)\nfor name in ("one", "two"):\n    new(name)'),
    ("area_library", "now(put, name, 1)"),
    ("area_library", "write(name, 1)"),
    ("area_settings", "put = kodi.home().setProperty\nput(name, 1)"),
    ("area_settings", 'put("new", 1)'),
    ("area_home", 'kodi.home().setProperty(flag, "1")'),
    ("area_home", 'home.setProperty(f"lm.{name}", "1")'),
    ("area_home", 'def new(name):\n    kodi.home().setProperty(f"lm.{name}", "1")'),
    ("area_home", 'window.setProperty("new", "1")'),
    ("area_music", "tell(**given)"),
    ("area_music", 'tell(**{name: ""})'),
    ("area_music", 'tell(**{name: "" for name in found})'),
    ("area_music", "kodi.write_rows(name, [], ())"),
    ("area_shared", 'xbmc.executebuiltin(f"SetProperty({name},1,home)")'),
])
def test_a_name_that_cannot_be_read_fails(module, source):
    with pytest.raises(AssertionError, match="which name is written"):
        written_by(module, source)


def test_an_entry_of_a_list_is_no_window():
    assert written_by("area_music", 'item.setProperty(name, "1")\nrows[0][1].setProperty(name, "1")') == (set(), set())


def test_every_list_of_rows_is_seen():
    assert written_by("area_music", 'kodi.write_rows("a", [], ())\nput_rows("b", [], 1, (), given)\nshow_row("c", [])\nkodi.show_sheet(1, "d", [])')[1] == {"a", "b", "c", "d"}


def test_the_skin_says_every_name_it_writes():
    assert written_in("<a>SetProperty(lm.new,1,home)</a><a>SetProperty(lm.new.$INFO[x].old,$INFO[a],Home)</a><a>SetProperty(lm.own,1)</a>") == {"new", "new.*.old"}
    assert written_in('<param name="where">lm.new</param><a>SetProperty($PARAM[where],1,home)</a>') == {"new"}
    for text in ("<a>SetProperty($PARAM[new],1,home)</a>", "<a>SetProperty(new,1,home)</a>", '<param name="where">$VAR[new]</param>'):
        with pytest.raises(AssertionError, match="which name is written"):
            written_in(text)
