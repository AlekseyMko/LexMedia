"""Kodi keeps the properties of the Home window when another profile is loaded. So whoever writes a new one decides here whether it goes then:
profile_marks forgets it, or it is in one of the two lists below."""
import ast
import re
from fnmatch import fnmatchcase
from pathlib import Path
from types import SimpleNamespace

import pytest

HELPER = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib/lexmedia"
LIBRARIES = ("movies", "cartoons", "shows")
# what a name with a changing part stands for
FAMILIES = {**{f"{kind}.*": LIBRARIES for kind in ("chosen", "where", "filters", "held")}, "pages.*": (*LIBRARIES, "home", "search"), "left.*": ("music", "radio"),
            "page.q*": ("1", "2", "3", "4"), "now.from*": ("", ".folder", ".song"), "two.*": ("rail", "wide"), "folders.*": ("movies", "cartoons", "series", "music", "radio")}
WRAPPERS = {"*", "*.*.*", "*.written", "p.*", "next.*", "ed.*", "clock.*", "prompt*"}  # inside the functions that write what they are given; those who call them are looked at
PUTS = {"area_library": "", "area_edit": "ed.", "prompt": "prompt", "next_episode": "next."}  # what the `put` of a module writes before the name
TELLS = {"area_music": "", "clock_menu": "clock."}
ROWS_AT = {"write_rows": 0, "put_rows": 0, "show_row": 0, "show_sheet": 1}

OF_NO_PROFILE = (
    # what plays, its queue in Kodi and the sleep timer
    "chapter", "chapter.name", "chapter.path", "film.away", "film.path", "film.runs", "film.seen", "fit", "near_end.path", "next_ahead.path", "parking", "starting",
    "prompt", "prompt.*", "queue.at", "queue.last", "queue.open", "queue.place", "queue.tail", "sleep.minutes", "sleep.token", "sleep.until",
    # where the focus is or was, what is open, and which way leads back
    "albums.seen", "at", "bar.in", "before.bar", "from", "hold", "home.moved", "home.opened", "home.pick", "home.row", "home.way", "library.menu", "lettered", "lyrics", "lyrics.open",
    "manager.list", "menu", "menu.button", "menu.from", "menu.last", "menu.last.in", "music.files", "music.tab.chosen", "music.turned", "np.queue", "panel", "panel.back", "panel.row",
    "result.at", "return", "row", "search.focus", "settings.*", "kodi.at.*", "kodi.category", "sheet", "sheet.settling",
    # what the service or a call is doing now
    "asking", "baking", "done.*", "fixing", "folder.browse", "folder.picker", "kodi.started", "listening", "music.scan.next", "q.building", "q.stale", "q.typed", "ready", "scan", "sign", "signals",
    # times and flags that make a list or a picture be asked for
    "asked.*", "baked", "baked.albums", "folder.stamp",
)
WRITTEN_BEFORE_IT_IS_SHOWN = (
    # at every start of the service
    "scope.*", "folders.movies", "folders.cartoons", "folders.series", "folders.music", "folders.radio",
    # as the page, the sheet or the dialog opens
    "art.*", "tagchip.*.*", "tagrow.*.*", "tags.*", "ed.*", "cast.*.*", "file.text", "file.title", "held", "number", "pick.*", "pl.*", "rate.*", "panel.*.*", "sheet.*.*", "sheet.station", "sheet.title",
    "menu.album", "menu.artist", "menu.cover", "menu.file", "menu.folder", "menu.kind", "menu.row", "menu.song", "menu.title", "letter.*",
    "next.*.count", "next.episode", "next.fanart", "next.file", "next.info", "next.label", "next.open", "next.play", "next.ready", "next.season", "next.show.ident", "next.show.name", "next.still",
    "p.cast", "p.count", "p.critics", "p.empty", "p.fact*", "p.failed", "p.fanart", "p.file", "p.info", "p.key", "p.kind", "p.loaded", "p.loading", "p.name", "p.part", "p.picture",
    "p.play", "p.plot", "p.plot.*", "p.poster", "p.retry", "p.role", "p.row", "p.score", "p.set", "p.set.name", "p.shows", "p.similar", "p.sound", "p.started", "p.titles", "p.trailer",
    "p.under", "p.watched", "p.words",
    # they count only beside a name that profile_marks forgets: last, station.open, radio.station, page.path
    "last.*", "station.name", "radio.blur", "page.asked",
    # the settings of Kodi and of the profile, read as their page opens; what the page before said can stand there for a moment
    "absent.*", "clock.*", "kodi.[*].[*]", "kodi.level", "synced",
)


def texts(node, constants):
    """What an expression can say, with * for what changes; nothing when it is no text."""
    if isinstance(node, ast.Constant):
        return {node.value} if isinstance(node.value, str) else set()
    if isinstance(node, ast.JoinedStr):
        said = {""}
        for part in node.values:
            inside = texts(part.value if isinstance(part, ast.FormattedValue) else part, constants) or {"*"}
            said = {before + one for before in said for one in inside}
        return said
    if isinstance(node, ast.IfExp):
        return texts(node.body, constants) | texts(node.orelse, constants)
    if isinstance(node, ast.Name):
        return constants.get(node.id, set())
    return set()


def written_by(module, source):
    """(names, names of lists of rows) without the lm. in front."""
    tree, names, rows = ast.parse(source), set(), set()
    constants = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Constant):
            constants[node.targets[0].id] = texts(node.value, {})
    parts = {id(part) for node in ast.walk(tree) if isinstance(node, ast.JoinedStr) for part in node.values}
    for node in ast.walk(tree):
        for text in texts(node, constants) if isinstance(node, (ast.Constant, ast.JoinedStr)) and id(node) not in parts else ():
            names |= {text[3:]} if re.fullmatch(r"lm\.\S+", text) else set()
            names |= set(re.findall(r"SetProperty\(lm\.([^,)]+)", text))
        if not isinstance(node, ast.Call):
            continue
        function, owner = node.func, module
        if isinstance(function, ast.Attribute):
            function, owner = function.attr, getattr(function.value, "id", "")
            owner = module if owner == "kodi" else owner
        else:
            function = getattr(function, "id", "")
        if function in ROWS_AT and len(node.args) > ROWS_AT[function]:
            rows |= texts(node.args[ROWS_AT[function]], constants)
            names |= texts(node.args[0], constants) if function == "show_row" else set()
        given = [node.args[0]] if function in ("put", "write") and node.args else []
        given += [after for one, after in zip(node.args, node.args[1:]) if getattr(one, "id", getattr(one, "attr", "")) == "put"]
        if owner in PUTS:
            for one in given:
                found = texts(one, constants)
                assert found or isinstance(one, ast.Name), f"{module}, line {node.lineno}: which name is written?"
                names |= {PUTS[owner] + text for text in found if not text.startswith("lm.")}
        if function == "tell" and owner in TELLS:
            for one in node.keywords:
                keys = {one.arg} if one.arg else {text for key in one.value.keys for text in texts(key, constants)} if isinstance(one.value, ast.Dict) else {"*"}
                names |= {TELLS[owner] + key.replace("_", ".") for key in keys}
    return names, rows


def written_in_the_skin(skin):
    found = set()
    for file in (skin / "xml").glob("*.xml"):
        text = file.read_text(encoding="utf-8")
        for name in re.findall(r"SetProperty\(lm\.((?:\$\w+\[[^\]]*\]|[^,$])+),[^<]*,\s*[hH]ome\)", text):
            found.add(re.sub(r"\$\w+\[[^\]]*\]", "*", name))
    return found


@pytest.fixture(scope="module")
def written(skin_built):
    names, rows = written_in_the_skin(skin_built), set()
    for file in HELPER.glob("*.py"):
        if file.stem != "profile_marks":
            more = written_by(file.stem, file.read_text(encoding="utf-8"))
            names, rows = names | more[0], rows | more[1]
    names = {name for name in names if name not in WRAPPERS and not (".*." in name and name.partition(".")[0] in rows)}
    for family, members in FAMILIES.items():
        if family in names:
            names = names - {family} | {family.replace("*", member) for member in members}
    return SimpleNamespace(names=names, rows=rows)


@pytest.fixture(scope="module")
def marks():
    """Read as they are written: to import them would need Kodi."""
    space = {"library": SimpleNamespace(LIBRARIES=LIBRARIES)}
    for node in ast.parse((HELPER / "profile_marks.py").read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign):
            exec(compile(ast.Module([node], []), "profile_marks", "exec"), space)
    return SimpleNamespace(names=set(space["NAMES"]), rows=set(space["ROWS"]))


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


@pytest.mark.parametrize(("module", "source", "name"), [
    ("area_library", 'put("new", 1)', "new"),
    ("area_library", 'now(on_page, put, "new", 1)', "new"),
    ("area_music", 'area_library.put(f"new.{at}", 1)', "new.*"),
    ("prompt", 'put(".new", 1)', "prompt.new"),
    ("area_music", 'tell(new_name="")', "new.name"),
    ("area_music", 'tell(**{f"new_{one}": ""})', "new.*"),
    ("up_next", 'NEW = "lm.new"\nkodi.home().setProperty(NEW, "1")', "new"),
    ("area_shared", 'xbmc.executebuiltin("SetProperty(lm.new,1,home)")', "new"),
])
def test_every_way_to_write_is_seen(module, source, name):
    assert written_by(module, source)[0] - WRAPPERS == {name}


def test_every_list_of_rows_is_seen():
    assert written_by("area_music", 'kodi.write_rows("a", [], ())\nput_rows("b", [], 1, (), put)\nshow_row("c", [])\nkodi.show_sheet(1, "d", [])')[1] == {"a", "b", "c", "d"}
