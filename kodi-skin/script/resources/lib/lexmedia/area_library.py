"""The library, film and show pages, the person, the item menu and the search."""
import contextlib
import functools
import itertools
import json
import ntpath
import os
import random
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlencode

import xbmc
import xbmcgui
import xbmcvfs

from . import area_home, category_paths, continue_watching, folders, home_places, kodi, libraries, library, library_list, menu,music, music_names, panel, playlists, profile_marks, queue, search, tag_music, titles, tree, video_scan, wrap
from .category_paths import file_folder, file_name, first_file, normalized_path
from .profile_files import replace_contents
from .text import from_address, in_address, natural, quoted, raw, without_prefix

PAGE, SEARCH, LIBRARY = 1141, 1107, 1140
DATA = "special://profile/addon_data/script.lexmedia/"
PLOT_WIDTH, SIDE_WIDTH = 720, 720
STRETCH = 1.032
CARD = {"rail": {"1": 170.67, "2": 264, "3": 264, "4": 264, "5": 357.33}, "wide": {"1": 177.33, "2": 274, "3": 274, "4": 274, "5": 370.67}}
CARD_STRETCH = 1.015
SEASONS = profile_marks.SEASONS
WAIT_STEPS, WAIT_STEP_MS = 60, 25
REPEAT_GAP_MS = 120
FIRST_REPEAT_MS = (400, 950)
PAGE_FIELDS = ("fanart", "info", "score", "critics", "plot", "plot.cut", "plot.whole", "plot.count", "picture", "sound", "words", "trailer", "file",
               "watched", "similar", "cast", "facts", "poster", "role", "count", "row", "titles", "shows", "part", "play", "started",
               "failed", "retry", "set", "set.name", "empty", "loaded")
BRIEF = ["title", "year", "genre", "art", "playcount", "resume", "director", "set", "file", "runtime"]
MOVIE = [*BRIEF, "setid", "mpaa", "ratings", "plot", "streamdetails", "studio", "trailer", "cast"]
SHOW = ["title", "year", "genre", "art", "mpaa", "ratings", "plot", "studio", "cast", "playcount", "episode", "watchedepisodes"]
SHOW_BRIEF = ["title", "year", "genre", "art", "playcount", "episode", "watchedepisodes"]
EPISODE = ["title", "season", "episode", "playcount", "resume", "lastplayed", "file", "streamdetails", "tvshowid", "runtime", "showtitle", "firstaired"]
EPISODE_PAGE = [*EPISODE, "plot", "art", "cast", "ratings", "director"]


def place(name):
    return kodi.home().getProperty(f"lm.{name}")


def put(name, value):
    if value:
        kodi.home().setProperty(f"lm.{name}", str(value))
    else:
        kodi.home().clearProperty(f"lm.{name}")


def number(text):
    return int(text) if str(text).isdigit() else 0


def skin_string(name):
    return xbmc.getInfoLabel(f"Skin.String({name})")


def flag(name):
    return xbmc.getCondVisibility(f"Skin.HasSetting({name})")


def current_library():
    name = skin_string("library")
    return name if name in library.LIBRARIES else "movies"


# the library

def chosen_filters(name):
    try:
        return json.loads(place(f"chosen.{name}") or "{}")
    except ValueError:
        return {}


def filters_file():
    return Path(xbmcvfs.translatePath(DATA)) / "filters.json"


def apply_filters(name, chosen):
    put("lettered", "")
    put(f"chosen.{name}", json.dumps(chosen) if library.count(chosen) else "")
    put(f"where.{name}", library.fragment(chosen))
    put(f"filters.{name}", library.count(chosen))
    kept = {**kept_filters(), name: chosen}
    replace_contents(filters_file(), json.dumps({other: found for other, found in kept.items() if library.count(found)}, ensure_ascii=False).encode())


def kept_filters(*names):
    try:
        return library.saved_filters(filters_file().read_text(encoding="utf-8"), names or library.LIBRARIES)
    except (OSError, ValueError):
        return {}


def filters_back(_=""):
    for name, chosen in kept_filters().items():
        put(f"chosen.{name}", json.dumps(chosen) if library.count(chosen) else "")
        put(f"where.{name}", library.fragment(chosen))
        put(f"filters.{name}", library.count(chosen))
    put("filters.loaded", "1")


def skin_set(name, value):
    xbmc.executebuiltin(f"Skin.SetString({name},{value})" if value else f"Skin.Reset({name})", True)


def set_tab(name):
    enter_folder()
    skin_set("library_tab", name)
    skin_set(f"tab_{current_library()}", name)
    put("tab.owner", current_library())


def tab(name=""):
    set_tab(library.tab_for(name))
    fill_tab()


def fill_tab():
    """The tabs whose rows the helper writes."""
    shown = skin_string("library_tab")
    if shown == "playlists":
        playlists_tab()
    elif shown == "folders" and flag("folder_tree"):
        show_tree("keep")


def grouping_to_tab():
    """Folders were a grouping of Browse once, always as a tree."""
    said = kodi.skin_strings([f"grouping_{name}" for name in library.LIBRARIES])
    for name in library.LIBRARIES:
        if said[f"Skin.String(grouping_{name})"] == "folders":
            skin_set(f"grouping_{name}", "")
            skin_set(f"tab_{name}", "folders")
            if name == current_library():
                skin_set("library_tab", "folders")
            xbmc.executebuiltin("Skin.SetBool(folder_tree)", True)


def bring_tab():
    """The tab on screen belongs to the library that was last shown; another library brings its own back."""
    grouping_to_tab()
    name = current_library()
    if not place("tab.owner"):
        skin_set(f"tab_{name}", skin_string("library_tab"))
    elif place("tab.owner") != name:
        enter_folder()
        skin_set("library_tab", library.tab_for(skin_string(f"tab_{name}")))
    put("tab.owner", name)


def tab_sync(_=""):
    bring_tab()
    fill_tab()


def opened(name=""):
    """Another library: its own filters and its own tab come back, a letter belongs to the one that was left. The one shown stays as it is."""
    if name in library.LIBRARIES:
        if name == current_library() and place("tab.owner") == name:
            return
        enter_folder()
        xbmc.executebuiltin(f"Skin.SetString(library,{name})", True)
    elif place("tab.owner") == current_library():
        return
    bring_tab()
    put("lettered", "")
    if place("menu.left") or not place("menu.stays"):
        xbmc.executebuiltin("SetFocus(60,0,absolute)")
        xbmc.executebuiltin("SetFocus(301)")
    fill_tab()


VIDEO_ROOT = "sources://video/"
TREE = 300
STEPS = 2  # "Back" above the rows of a page and "Load more" below them
ROWS_TAKEN = 120
TREE_PROPERTIES = ["title", "art", "playcount", "year", "runtime", "season", "episode", "showtitle"]
TREES, TREE_WRITING = {}, threading.Lock()
WRITINGS = {"tree": [], "mtree": [], "tick": []}  # (when, library, rows) of the last pages written, of which Kodi may still draw one
DRAWN_WITHIN = 3  # seconds
TREE_REVISION = ITEMS_REVISION = SEARCH_REVISION = 0
TILES_CHANGED = threading.Event()


def invalidate_trees(items=True):
    """The video library has changed. `items` tells whether some may be new or gone, so that the search asks for all names again."""
    global TREE_REVISION, ITEMS_REVISION
    TREE_REVISION += 1
    if items:
        ITEMS_REVISION += 1
        search.simplified_once.cache_clear()
    if items or not xbmc.getCondVisibility("Library.IsScanningVideo"):  # a scan tells of every item, and at last of its end
        search_changed()


def search_changed():
    """The rows of the search are drawn anew, the same items with their new marks, and so are the tiles of the folders. Kodi tells of a changed
    watched mark, but too early of the place where a film was left, and not of one taken away."""
    global SEARCH_REVISION
    SEARCH_REVISION += 1
    SEARCH_DETAILS.clear()
    put("q.stale", "1")
    TILES_CHANGED.set()


def stamp_tiles():
    """Asked once a second: every new address of the tiles starts a Python of its own, and one press can change many titles."""
    if TILES_CHANGED.is_set():
        TILES_CHANGED.clear()
        put("folder.stamp", str(time.monotonic()))


def tree_state(name):
    return TREES.setdefault(name, {"expanded": set(), "children": {}, "loading": set(), "rows": [], "page": 1})


def read_folder(path):
    return kodi.call("Files.GetDirectory", {"directory": path, "media": "video", "properties": TREE_PROPERTIES}).get("files", [])


def episode_place(item):
    return item["season"] or 9999, item["episode"]


def kind_of(name):
    return libraries.kind(name, library_list.now()[0])


def source_paths(name):
    state, selections = library_list.now()
    listed = library.episodes if libraries.kind(name, state) == "shows" else library.items
    return files_in(listed(kodi.call, name, ["file"], state, selections))


def files_in(items):
    """Each file once: two episodes may share one."""
    return list(dict.fromkeys(item["file"] for item in items if item["file"]))


def in_order(name, files):
    """The files of a folder of a library in the order it plays in."""
    if kind_of(name) != "shows":
        return sorted(files, key=lambda file: [natural(part) for part in normalized_path(first_file(file)).split("/")])
    inside, places = set(files), {}
    asked = {"properties": ["file", "tvshowid", "showtitle", "season", "episode"]}
    found = [item for item in kodi.call("VideoLibrary.GetEpisodes", asked).get("episodes", []) if item["file"] in inside]
    for item in sorted(found, key=lambda item: (natural(item["showtitle"]), item["tvshowid"], *episode_place(item))):
        places.setdefault(item["file"], len(places))
    return sorted(files, key=lambda file: places.get(file, len(places)))


def root_keys(root):
    return {normalized_path(path) for path in category_paths.roots([root])}


def source_contains(root, path):
    if root and root == path:
        return True
    return any(category_paths.contains(candidate, path) for candidate in category_paths.roots([root]))


def folder_index(paths):
    indexed = set()
    for path in paths:
        raw = normalized_path(path)
        current = normalized_path(first_file(path))
        if raw != current:
            indexed.add(raw)
        while current not in indexed:
            indexed.add(current)
            if "/" not in current:
                break
            current = current.rsplit("/", 1)[0]
    return indexed


def scoped_folder(entries, indexed):
    return [entry for entry in entries if root_keys(entry["file"]) & indexed]


def video_sources(indexed):
    found = kodi.call("Files.GetSources", {"media": "video"}).get("sources", [])
    return scoped_folder([{**entry, "filetype": "directory"} for entry in found], indexed)


def shown(row, say):
    item = row["item"]
    art, kind = item.get("art", {}), item.get("type")
    episode = kind == "episode"
    thumb = art.get("thumb") if episode else art.get("poster") or art.get("thumb")
    second = titles.episode_code(item.get("season"), item.get("episode"), kodi.spoken()) if episode else str(item.get("year") or "") if kind == "movie" else ""
    return {**tree.shown(row), "thumb": thumb, "wide": "1" if episode else "", "second": second,
            "facts": titles.length(item.get("runtime") or 0, say), "watched": "1" if item.get("playcount") else ""}


def between_steps(rows, page, more):
    """The rows of a page between "Back" and "Load more", as the lists of Music have them. `turn` is the page a step leads to."""
    say = music.texts(kodi.spoken())
    before = [{"name": say["back"], "turn": page - 1}] if page > 1 else []
    return [*before, *rows, *([{"name": say["load_more"], "turn": page + 1}] if more else [])]


def focus_after_step(control, rows, onward):
    """ "Load more" goes on with the first new row, "Back" returns to "Load more", and a list that has become shorter to a row it still has. Kodi takes
    the new rows within a second."""
    if not rows:
        return
    last = len(rows) - 1
    row, step = (min(1, last), 0) if onward else (last, last)
    mark, turn = f"Container({control}).ListItemAbsolute({step}).Property(turn)", rows[step].get("turn")
    taken = f"String.IsEqual({mark},{turn})" if turn else f"String.IsEmpty({mark})"
    if wait_for(taken, ROWS_TAKEN) and xbmc.getCondVisibility(f"Control.HasFocus({control})"):
        xbmc.executebuiltin(f"SetFocus({control},{row},absolute)")


def write_page(name, owner, state, rows, shown, turn):
    """A page of a tree. Kodi draws it up to a second later, so every row has a stamp of its own, which a press sends along: it means the row that is seen.
    No stamp is a part of another one."""
    rows, page, more = tag_music.paged(rows, turn or state["page"], TREE)
    writing = uuid.uuid4().hex
    rows = [{"depth": "0", **row, "at": at, "stamp": f"{writing}.{at}."} for at, row in enumerate(between_steps(rows, page, more))]
    state.update(page=page, rows=rows)
    now, kept = time.monotonic(), WRITINGS[name]
    old = sum(now - when > DRAWN_WITHIN for when, *_ in kept)
    WRITINGS[name] = [*kept[max(0, old - 1):], (now, owner, rows)]
    put("turning", "1" if turn else "")
    kodi.write_rows(name, [row if row.get("turn") else {**shown(row), "stamp": row["stamp"]} for row in rows], profile_marks.ROWS[name])
    kodi.home().setProperty(f"lm.{name}.count", str(len(rows)))


def drawn_rows(name, owner):
    """All that Kodi may draw now."""
    return [row for _, library, rows in WRITINGS[name] if library == owner for row in rows]


def pressed_row(name, owner, stamp):
    return next((row for row in drawn_rows(name, owner) if row["stamp"] == stamp), None)


def write_tree(name, turn=0):
    """Writes nothing for a library that has been left. lm.tree.library is emptied before the look at it: one that is opened in between finds itself not written and writes."""
    with TREE_WRITING:
        state = tree_state(name)
        before = state["page"]
        if turn == before:
            return
        put("tree.library", "")
        if name != current_library():
            return
        put("tree.library", name)
        say = titles.texts(kodi.spoken())
        write_page("tree", name, state, tree.rows(VIDEO_ROOT, state["expanded"], state["children"], state["loading"]), lambda row: shown(row, say), turn)
    if turn:
        focus_after_step(55, state["rows"], turn > before)
        xbmc.executebuiltin("ClearProperty(lm.turning,home)")


def show_tree(keep=""):
    name = current_library()
    state = tree_state(name)
    revision = TREE_REVISION
    if keep and state.get("revision") == revision:
        if place("tree.library") != name:
            write_tree(name)
        return
    paths = source_paths(name)
    indexed = folder_index(paths)
    state.update(expanded=set(), children={VIDEO_ROOT: video_sources(indexed)}, loading=set(), media_paths=paths, indexed=indexed, revision=revision, page=1)
    write_tree(name)


def library_view(mode):
    if mode in ("grid", "list"):
        skin_set(f"view_{current_library()}", mode)


def grouping(how="titles"):
    """The skin offers the seasons and the episodes only where there are shows."""
    name = current_library()
    if how in ("seasons", "episodes"):
        xbmc.executebuiltin(f"Skin.SetString(grouping_{name},{how})")
    else:
        xbmc.executebuiltin(f"Skin.Reset(grouping_{name})")


def tree_ok(stamp):
    """The row is taken before `once` waits: the rows may be others by then."""
    name = current_library()
    row = pressed_row("tree", name, stamp)
    once(lambda: row and open_row(name, row))


def open_row(name, row):
    if row.get("turn"):
        write_tree(name, row["turn"])
        return
    state, item = tree_state(name), row["item"]
    if row["folder"]:
        path = row["path"]
        state["expanded"] = tree.toggled(state["expanded"], path)
        if path in state["expanded"] and path not in state["children"]:
            state["loading"].add(path)
            write_tree(name)
            state["children"][path] = scoped_folder(read_folder(path), state["indexed"])
            state["loading"].discard(path)
        write_tree(name)
        if name == current_library():
            xbmc.executebuiltin(f'SetFocus(55,{tree.nearest(state["rows"], path, row["at"])},absolute)')
    elif item.get("type") in ("movie", "episode") and item.get("id"):
        open_page(item["type"], str(item["id"]), name=page_name(item))
    else:
        xbmc.executebuiltin(f'PlayMedia({quoted(row["path"])})')


def tree_play(action, stamp):
    row = pressed_row("tree", current_library(), stamp)
    if row and row.get("folder"):
        play_folder(row["path"], action == "shuffle")


def play_folder(path, shuffled):
    name = current_library()
    play_files(name, [file for file in tree_state(name)["media_paths"] if source_contains(path, file)], shuffled)


def play_files(name, files, shuffled):
    start_playlist(files if shuffled else in_order(name, files), False, shuffled=shuffled)


def ask_how_to_play(name, play):
    say = menu.texts(kodi.spoken())
    put("menu.title", name)
    picked = xbmcgui.Dialog().contextmenu([say["play"], say["shuffle"]])
    put("menu.title", "")
    if picked >= 0:
        play(picked == 1)


def tree_menu():
    row = pressed_row("tree", current_library(), xbmc.getInfoLabel("Container(55).ListItem.Property(stamp)"))
    if not row or row.get("turn"):
        return
    item = row["item"]
    if row["folder"]:
        ask_how_to_play(row["name"], lambda shuffled: play_folder(row["path"], shuffled))
    elif item.get("type") in ("movie", "episode") and item.get("id"):
        menu_command("", item["type"], str(item["id"]))
    elif xbmcgui.Dialog().contextmenu([menu.texts(kodi.spoken())["play"]]) == 0:
        xbmc.executebuiltin(f'PlayMedia({quoted(row["path"])})')


# the tiles of the folders: the plugin lists a level, the service changes the place

FOLDERS = "plugin://script.lexmedia/folders"
TILES = 120
CLEAR = "lexmedia/clear.png"
TILE_DETAILS = {"movie": ("VideoLibrary.GetMovieDetails", "movieid", "moviedetails", ["title", "year", "art", "playcount", "resume", "file"]),
                "tvshow": ("VideoLibrary.GetTVShowDetails", "tvshowid", "tvshowdetails", ["title", "year", "art", "playcount", "episode", "watchedepisodes"])}
ALL_TITLES = {"movie": ("VideoLibrary.GetMovies", "movies"), "tvshow": ("VideoLibrary.GetTVShows", "tvshows")}
ONE_FOR_ALL = 20
UNWATCHED, WATCHED = "4", "5"  # Kodi's numbers of the overlay of an item
FOLDER_STEPS = 200
LIST_STEPS = 400  # the list below may be that of an add-on
FOLDER_LOCK = threading.Lock()


def enter_folder(at="", name="", source="", page=1):
    """The place among the folders; without an address the first level."""
    put("folder.name", name)
    put("folder.source", source)
    put_page(page)
    put("folder.at", in_address(at))


def put_page(page):
    put("folder.page", str(page) if page > 1 else "")


def folder_asked(name, at, page, stamp):
    return "|".join((name, at, page, stamp))


def folder_wanted():
    """The list that the skin asks for at this place."""
    return folder_asked(current_library(), *(place(f"folder.{field}") for field in ("at", "page", "stamp")))


def folder_shown():
    """What the plugin has told of the last list it made."""
    return json.loads(place("folder.shown") or "{}")


def held_folders(name):
    state, selections = library_list.now()
    if libraries.kind(name, state) == "shows":
        found = library.episodes(kodi.call, name, ["file", "tvshowid", "showtitle"], state, selections)
        files = [("tvshow", item["tvshowid"], item["showtitle"], item["file"]) for item in found if item["file"]]
    else:
        files = [("movie", item["movieid"], item["title"], item["file"]) for item in library.items(kodi.call, name, ["file", "title"], state, selections) if item["file"]]
    sources = kodi.call("Files.GetSources", {"media": "video"}).get("sources", [])
    return folders.Folders(files, [(source["label"].rstrip("/\\") or source["label"], source["file"]) for source in sources])


def folder_place(held, node):
    """What enter_folder takes for a folder."""
    return {} if node == held.first else {"at": held.address(node), "name": held.name(node), "source": held.address(node[:1])}


def folder_above(held, node):
    """The place above a folder, and the tile of the folder there."""
    if node == held.first:
        return {}
    parent, at = held.above(node)
    page = at // TILES + 1
    return {"at": "", "name": "", "source": "", **folder_place(held, parent), "page": page, "tile": at % TILES + (page > 1)}


def folder_tiles(options):
    name, asked = options.get("library"), options.get("at", "")
    if name not in library.LIBRARIES:
        return []
    held = held_folders(name)
    wanted = held.node(asked, place("folder.source"))
    node = held.nearest(wanted)
    tiles, page, more = tag_music.paged(held.tiles(node), number(options.get("page")) or 1, TILES)
    items = tile_items(name, held, tiles)
    if folder_asked(name, in_address(asked), options.get("page", ""), options.get("stamp", "")) == folder_wanted():
        if asked and (node != wanted or node == held.first):
            enter_folder(**folder_place(held, node))
        put("folder.shown", json.dumps({"for": folder_wanted(), "above": folder_above(held, node)}))
    say = music.texts(kodi.spoken())
    return [*([step_tile(say["back"], page - 1)] if page > 1 else []), *items, *([step_tile(say["load_more"], page + 1)] if more else [])]


def tile_items(name, held, tiles):
    kind = "tvshow" if kind_of(name) == "shows" else "movie"
    titles =[tile.number for tile in tiles if tile.kind]
    inside = {title.number for tile in tiles for title in tile.titles} - set(titles)
    details = {**tile_details(kind, titles), **tile_pictures(kind, sorted(inside), held.count)}
    return [title_tile(tile, details[tile.number]) if tile.kind else folder_tile(name, held, tile, details) for tile in tiles]


def tile_details(kind, numbers, properties=None):
    method, ident, answer, whole = TILE_DETAILS[kind]
    found = kodi.call_each(method, [{ident: number, "properties": properties or whole} for number in numbers])
    return {number: one.get(answer, {}) for number, one in zip(numbers, found)}


def tile_pictures(kind, numbers, count):
    """One question for the pictures of all titles takes Kodi as long as one for each of a twentieth of them."""
    if len(numbers) * ONE_FOR_ALL <= count:
        return tile_details(kind, numbers, ["art"])
    ident, (method, answer) = TILE_DETAILS[kind][1], ALL_TITLES[kind]
    found = {one[ident]: one for one in kodi.call(method, {"properties": ["art"]}).get(answer, [])}
    return {number: found.get(number, {}) for number in numbers}


def poster(details):
    return details.get("art", {}).get("poster", "")


def plain_tile(label, address, **properties):
    """A tile that is no title. Kodi looks for the picture of an item without one, and believes that every address of a plugin has it."""
    item = xbmcgui.ListItem(label, path=address)
    item.setArt({"thumb": CLEAR, "icon": CLEAR})
    item.setProperties(properties)
    return address, item, True


def step_tile(label, page):
    return plain_tile(label, f"{FOLDERS}?turn={page}", turn=str(page))


def folder_tile(name, held, tile, details):
    at = held.address(tile.node)
    pictures = folders.quarters(tile.titles, {title: poster(details[title.number]) for title in tile.titles})
    quarters = {f"q{number}": picture for number, picture in enumerate(pictures, 1)}
    return plain_tile(tile.name, f"{FOLDERS}?{urlencode({'library': name, 'at': at}, errors='surrogateescape')}", folder="1", at=in_address(at), source=held.address(tile.node[:1]), **quarters)


def title_tile(tile, details):
    """The same as Kodi's own item of the title, so that the skin and Kodi's menu need no other way for it."""
    show = tile.kind == "tvshow"
    address = f"videodb://tvshows/titles/{tile.number}/" if show else f"videodb://movies/titles/{tile.number}"
    item = xbmcgui.ListItem(tile.name, path=address)
    tag = item.getVideoInfoTag()
    tag.setMediaType(tile.kind)
    tag.setDbId(tile.number)
    tag.setTitle(tile.name)
    tag.setYear(details.get("year", 0))
    tag.setPlaycount(details.get("playcount", 0))
    item.setInfo("video", {"overlay": WATCHED if details.get("playcount") else UNWATCHED})
    item.setArt(details.get("art", {}))
    if show:
        episodes, seen = details.get("episode", 0), details.get("watchedepisodes", 0)
        item.setProperties({"totalepisodes": str(episodes), "watchedepisodes": str(seen), "unwatchedepisodes": str(episodes - seen), "inprogressepisodes": "0"})
    else:
        tag.setFilenameAndPath(details.get("file", ""))
        resume = details.get("resume", {})
        if resume.get("position"):
            tag.setResumePoint(resume["position"], resume["total"])
    return address, item, show


def folder_is_there():
    """Waits for the list of this place. Kodi crashes when it is asked for the items of a list it is just filling, so the plugin tells when it is made."""
    return kodi.wait_for(lambda: folder_shown().get("for") == folder_wanted() and not xbmc.getCondVisibility("Container(50).IsUpdating"), FOLDER_STEPS)


def focus_tile(at):
    wanted = folder_wanted()
    if folder_is_there() and folder_wanted() == wanted and xbmc.getCondVisibility(f"Window.IsActive({LIBRARY}) + [Control.HasFocus(50) | ControlGroup(5310).HasFocus | ControlGroup(5320).HasFocus]"):
        xbmc.executebuiltin(f"SetFocus(50,{at},absolute)")


def tile_property(name):
    return xbmc.getInfoLabel(f"Container(50).ListItem.Property({name})")


def open_tile():
    page, before, tile = number(tile_property("turn")), number(place("folder.page")) or 1, 0
    if page:
        put_page(page)
        tile = int(page > 1) + (TILES if page < before else 0)
    elif tile_property("folder"):
        enter_folder(from_address(tile_property("at")), xbmc.getInfoLabel("Container(50).ListItem.Label"), tile_property("source"))
    else:
        return
    focus_tile(tile)


def folder_ok(_=""):
    once(open_tile)


def place_above():
    held = held_folders(current_library())
    return folder_above(held, held.nearest(held.node(from_address(place("folder.at")), place("folder.source"))))


def folder_up(_=""):
    with FOLDER_LOCK:
        there = folder_is_there()
        if not place("folder.at"):
            return
        above = dict(folder_shown()["above"]) if there else place_above()
        tile = above.pop("tile", 0)
        enter_folder(**above)
    focus_tile(tile)


def play_below(at, source, shuffled):
    name = current_library()
    held = held_folders(name)
    node = held.node(at, source)
    play_files(name, held.files(node) if node else [], shuffled)  # a folder that has gone plays nothing, not what is above it


def folder_play(how="ordered"):
    play_below(from_address(place("folder.at")), place("folder.source"), how == "shuffled")


def folder_view(how):
    if how in ("tiles", "tree"):
        xbmc.executebuiltin("Skin.SetBool(folder_tree)" if how == "tree" else "Skin.Reset(folder_tree)", True)
        fill_tab()


def tile_menu():
    """The menu of a tile that is no title. Whether the tile is one."""
    if tile_property("folder"):
        at, source = from_address(tile_property("at")), tile_property("source")
        ask_how_to_play(xbmc.getInfoLabel("Container(50).ListItem.Label"), lambda shuffled: play_below(at, source, shuffled))
        return True
    return bool(tile_property("turn"))


def genre(title):
    apply_filters(current_library(), {"genre": [title]})
    skin_set(f"grouping_{current_library()}", "")
    set_tab("")
    wait_for("Control.IsVisible(50)")
    xbmc.executebuiltin("SetFocus(50,0,absolute)")


def rail_out(_=""):
    """Back or Left from the letters: the last card of the first row that is shown."""
    first = number(xbmc.getInfoLabel("Container(50).CurrentItem")) - 1 - number(xbmc.getInfoLabel("Container(50).Position"))
    columns = max(number(xbmc.getInfoLabel("Container(50).Columns")), 1)
    last = number(xbmc.getInfoLabel("Container(50).NumItems")) - 1
    xbmc.executebuiltin(f"SetFocus(50,{max(min(first - first % columns + columns - 1, last), 0)},absolute)")


def sort(field):
    put("lettered", "")
    name = current_library()
    skin_set(f"sort_{name}", field)
    if not field:
        skin_set(f"order_{name}", "")


def order(direction):
    xbmc.executebuiltin(f"Skin.SetString(order_{current_library()},{direction})")


def two_lines(_=""):
    """Names of the cards whose title takes two lines: the skin cannot measure a text and puts the year under it. A longer title stays on one line, which
    ends in an ellipsis and scrolls under the focus."""
    density = skin_string("density") or "1"
    face = wrap.Face(wrap.faces()["Regular"].widths)
    named = [(file_name(item["file"]), item["title"]) for item in kodi.call("VideoLibrary.GetMovies", {"properties": ["title", "file"]}).get("movies", [])]
    for method, key in (("GetTVShows", "tvshows"), ("GetMovieSets", "sets")):
        named += [(item["title"], item["title"]) for item in kodi.call(f"VideoLibrary.{method}", {"properties": ["title"]}).get(key, [])]
    measured = [(name, title, face.width(title, 14, CARD_STRETCH)) for name, title in named]
    for end, widths in CARD.items():
        width = widths[density]
        put(f"two.{end}", "|".join(name for name, title, whole in measured if whole > width and len(wrap.lines(face, title, 14, width, CARD_STRETCH)) == 2))
    put("two.density", density)


def instead(address):
    """Kodi's own address of a library or a show: our window takes its place."""
    if "/titles/" in address and number(address.rstrip("/").rsplit("/", 1)[-1]):
        shown = xbmc.getInfoLabel("Container.FolderPath")
        xbmc.executebuiltin("Action(Back)")
        # Kodi empties the list before it leaves the window
        kodi.wait_for(lambda: xbmc.getInfoLabel("Container.FolderPath") not in ("", shown) or not xbmc.getCondVisibility("Window.IsActive(videos)"), LIST_STEPS)
        open_page("tvshow", address.rstrip("/").rsplit("/", 1)[-1])
        return
    if address.startswith(("videodb://movies/", "videodb://tvshows/")):
        kind = "movies" if address.startswith("videodb://movies/") else "shows"
        there = libraries.visible_of(kind, library_list.now()[0])
        xbmc.executebuiltin(f"Skin.SetString(library,{kind if kind in there else next(iter(there), kind)})")
    xbmc.executebuiltin("ReplaceWindow(1140)")


def info(kind, ident, name=""):
    """Kodi's own information dialog of a title of the library gives way to its page."""
    xbmc.executebuiltin("Dialog.Close(movieinformation,true)", True)
    open_page(kind, ident, name=name)


def open_library(name):
    kodi.sheet_gone()
    xbmc.executebuiltin(f"Skin.SetString(library,{name})")
    kodi.open_window("ActivateWindow(1140)")


def home_more(row):
    """See all at the end of a row of Home. A row of several libraries asks which one, because the page of one lacks the titles of the others."""
    from . import area_music
    state, _ = library_list.now()
    inside = dict(home_places.sections(kodi.skin_strings(home_places.SAID).get, state))[int(row)]
    if len(inside) < 2:
        for name in inside:
            open_library(name)
        return
    put("sheet", "home_more")
    put("sheet.title", area_music.say()["library"])
    kodi.show_sheet(area_music.SHEET, "sheet", [{"label": library_list.called(name, state), "glyph": icon, "choice": f"run:NotifyAll(script.lexmedia,library|{name})"}
                                                for name, _, icon in libraries.shown(inside, state)])


SETTLE = 3.0


def settle_on(window, chip):
    """Wait for the destination header, then hand control to the remote."""
    settled = time.monotonic() + SETTLE
    ready = f"Window.IsActive({window}) + Control.IsVisible({chip}) + !Window.IsOpening"
    if window == "music":
        ready += " + !String.IsEmpty(Window(home).Property(lm.albums.seen))"
    while time.monotonic() < settled:
        time.sleep(0.05)
        if xbmc.getCondVisibility("System.HasActiveModalDialog"):
            continue
        if xbmc.getCondVisibility(ready):
            if not xbmc.getCondVisibility(f"Control.HasFocus({chip})"):
                xbmc.executebuiltin(f"SetFocus({chip})")
            return


def switch_library(name):
    """A video library chosen in the sheet of Music or Radio: the page opens with the focus on its library chip, as when another video library is chosen in its own sheet."""
    open_library(name)
    settle_on(1140, 301)


def filters(_=""):
    from . import filter_sheet
    name = current_library()
    before = chosen_filters(name)
    after = filter_sheet.ask(name, before)
    if after != before:
        apply_filters(name, after)


def shuffle(what):
    if what == "library":
        name = current_library()
        state, selections = library_list.now()
        if libraries.kind(name, state) == "shows":
            method, asked, key = library.question(name, [], state, selections, chosen_filters(name))
            episodes = {"properties": ["file"], "sort": {"method": "random"}}
            shows = None
            if "filter" in asked:
                shows = {item["tvshowid"] for item in kodi.call(method, asked).get(key, [])}
                if not shows:
                    nothing_to_play()
                    return
            multiple = bool(shows and len(shows) > 1)
            if shows and not multiple:
                episodes["tvshowid"] = next(iter(shows))
            if not multiple and not selections.get("shows"):
                episodes["limits"] = {"end": 200}
            found = library.scoped_episodes(kodi.call, episodes, library.cut(kodi.call, state, selections), shows if multiple else None)[:200]
        else:
            found = library.items(kodi.call, name, ["file"], state, selections, chosen_filters(name))
        files = files_in(found)
    else:
        files = files_in(page_files())
    start_playlist(files, False, shuffled=True)


def nothing_to_play():
    xbmcgui.Dialog().notification("", titles.texts(kodi.spoken())["no_items"], "", 3000, False)


# OK on a card

PRESSES = {"last": 0.0, "acted": 0.0}
PRESSES_LOCK = threading.Lock()
EPISODE_PRESS = None
EPISODE_PRESS_LOCK = threading.Lock()
EPISODE_RELEASE_MS = 200


def selection_target():
    return tuple(xbmc.getInfoLabel(field) for field in
                 ("System.CurrentWindow", "System.CurrentControlID", "Container.FolderPath",
                  "ListItem.FileNameAndPath", "ListItem.Label"))


def once(act):
    """Only a possible first repeat waits for the next event in a held-key burst."""
    now = time.monotonic()
    with PRESSES_LOCK:
        repeat = now - PRESSES["last"] <= REPEAT_GAP_MS / 1000
        ambiguous = FIRST_REPEAT_MS[0] / 1000 <= now - PRESSES["acted"] <= FIRST_REPEAT_MS[1] / 1000
        PRESSES["last"] = now
        if not repeat and not ambiguous:
            PRESSES["acted"] = now
    try:
        if ambiguous and not repeat:
            target = selection_target()
            if xbmc.Monitor().waitForAbort(REPEAT_GAP_MS / 1000) or target != selection_target():
                return
            with PRESSES_LOCK:
                if PRESSES["last"] != now:
                    return
                PRESSES["acted"] = now
        if not repeat:
            act()
            with PRESSES_LOCK:
                PRESSES["last"] = time.monotonic()
    finally:
        put("hold", "")


def open_season(ident, name=""):
    season = details("season", ident)
    if season.get("tvshowid"):
        open_page("tvshow", season["tvshowid"], season=season["season"], name=name)


def page_name(item):
    """What the page of a film or an episode is called: that of an episode has the name of its show."""
    return item.get("showtitle", "") if item["type"] == "episode" else item.get("title", "")


def card_action(kind, ident, what, name=""):
    if kind == "season":
        open_season(number(ident), name)
        return
    details = kind == "episode" and skin_string("episode_details") == "details"
    if what == "open" or details or what == "continue" and skin_string("continue_details") == "details":
        open_page(kind, ident, name=name)
    else:
        play_title(kind, number(ident), True)


def ok(kind="", ident="", what="open", name=""):
    """A card: opens or plays its title. The item menu has the Menu key, the right click and the three dots."""
    once(lambda: card_action(kind, ident, what, name))


def episode_target(ident):
    if (ident and page_is_open() and xbmc.getCondVisibility("Control.HasFocus(860) + !System.HasActiveModalDialog")
            and xbmc.getInfoLabel("Container(860).ListItem.DBID") == ident):
        return place("p.id"), ident
    return None


def context_ok(mode=""):
    if not xbmc.getCondVisibility("Window.IsActive(contextmenu)"):
        return
    with EPISODE_PRESS_LOCK:
        press = EPISODE_PRESS
        if press and press["held"]:
            now = time.monotonic()
            if mode == "hold" or now - press["last"] < EPISODE_RELEASE_MS / 1000:
                press["last"] = now
                return
    if mode == "hold":
        return
    xbmc.executebuiltin("Action(Select)")


def episode_hold(_=""):
    global EPISODE_PRESS
    ident = xbmc.getInfoLabel("Container(860).ListItem.DBID")
    target = episode_target(ident)
    if target is None:
        if EPISODE_PRESS is None and not xbmc.getCondVisibility("Control.HasFocus(860) | System.HasActiveModalDialog"):
            menu_command()
        return
    now = time.monotonic()
    with EPISODE_PRESS_LOCK:
        press = EPISODE_PRESS
        if press:
            if press["target"] == target:
                press["last"] = now
                press["held"] = True
            return
        press = {"target": target, "start": now, "last": now, "repeat": None, "held": True, "decided": True}
        EPISODE_PRESS = press
    try:
        if episode_target(ident) == target:
            menu_command("", "episode", ident)
    finally:
        with EPISODE_PRESS_LOCK:
            if EPISODE_PRESS is press:
                EPISODE_PRESS = None


def episode_ok(ident=""):
    """Wayland sends separate Select presses. Two closely spaced repeats distinguish a hold from a double tap."""
    global EPISODE_PRESS
    target = episode_target(ident)
    if target is None:
        return
    first_min, first_max = (bound / 1000 for bound in FIRST_REPEAT_MS)
    repeat_gap = REPEAT_GAP_MS / 1000
    now = time.monotonic()
    with EPISODE_PRESS_LOCK:
        press = EPISODE_PRESS
        if press is not None and press["target"] == target:
            press["last"] = now
            if press["decided"]:
                return
            if press["repeat"] is not None and now - press["repeat"] <= repeat_gap:
                press["held"] = True
            elif first_min <= now - press["start"] <= first_max:
                press["repeat"] = now
            return
        press = {"target": target, "start": now, "last": now, "repeat": None, "held": False, "decided": False}
        EPISODE_PRESS = press
    try:
        monitor = xbmc.Monitor()
        while episode_target(ident) == target:
            with EPISODE_PRESS_LOCK:
                if EPISODE_PRESS is not press:
                    return
                now = time.monotonic()
                if press["held"] or (now - press["start"] >= first_max and now - press["last"] >= repeat_gap):
                    press["decided"] = True
                    held = press["held"]
                    break
            if monitor.waitForAbort(WAIT_STEP_MS / 1000):
                return
        else:
            return
        if episode_target(ident) == target:
            if held:
                menu_command("", "episode", ident)
            else:
                card_action("episode", ident, "play")
    finally:
        with EPISODE_PRESS_LOCK:
            if EPISODE_PRESS is press:
                EPISODE_PRESS = None


def play_page(_=""):
    """The big button: plays on from where it stopped."""
    remember_focus()
    if place("p.kind") == "tvshow" and not place("p.file"):
        once(lambda: xbmc.executebuiltin(f'Notification("{place("p.name").replace(chr(34), "")}","{titles.texts(kodi.spoken())["no_episodes"]}",3000)'))
        return
    once(lambda: place("p.file") and play_file(place("p.file"), place("p.kind"), place("p.id"), True))


def remember_focus():
    """A page that a film is started from comes back with the focus where it was."""
    with PAGE_LOCK:
        pages = stack()
        if pages and page_is_open():
            keep_pages(json.dumps([*pages[:-1], {**pages[-1], "focus": focused()}]))


def play_title(kind, ident, resume):
    method = {"movie": "GetMovieDetails", "episode": "GetEpisodeDetails"}.get(kind)
    item = kodi.call(f"VideoLibrary.{method}", {f"{kind}id": ident, "properties": ["file"]}).get(f"{kind}details", {}) if method else {}
    if item.get("file"):
        put("return", "1")
        remember_focus()
        play_file(item["file"], kind, ident, resume)


def play_file(file, kind, ident, resume):
    """A builtin takes no name that is not UTF-8, so such a film or episode is played by its number."""
    if raw(file) == file:
        xbmc.executebuiltin(f'PlayMedia({quoted(file)},{"resume" if resume else "noresume"})')
    elif kind in ("movie", "episode"):
        kodi.call("Player.Open", {"item": {f"{kind}id": number(ident)}, "options": {"resume": resume}})


# pages of a film, a show, a person and a collection

PAGE_LOCK = threading.Lock()  # held for every change of the pile and for every word written on the page
PAGE_ASKED = 0
BACK_STEPS = (9990, 9991)  # where the focus is while Back is on its way


class AnotherPage(Exception):
    """Another page was asked for while this one was still read."""


def ask_page():
    """The number of the page that is asked for now, taken under PAGE_LOCK together with the change of the pile. Earlier pages write nothing and take no focus from here on."""
    global PAGE_ASKED
    PAGE_ASKED += 1
    put("p.under", "1" if len(stack()) > 1 else "")
    put("p.loading", "1")
    return PAGE_ASKED


def stack():
    try:
        return json.loads(place("pages") or "[]")
    except ValueError:
        return []


def page_is_open():
    return xbmc.getCondVisibility(f"Window.IsActive({PAGE})")


def open_page(kind, ident, role="", season=None, episode=None, name=""):
    """The page of a show opens on the asked season and episode whatever lies below; the pile does not keep them, so coming back lands as usual.
    name: what the page is called, as far as the row that opens it knows; for an episode the name of its show."""
    page = titles.page_of(kind, ident, name)
    if page is None:
        return
    if role:
        page["role"] = role
    with PAGE_LOCK:
        under = stack() if page_is_open() else []
        open_already = bool(under) and titles.same_page(page, under[-1])
        if open_already and season is None:
            return
        if open_already:
            page = {**page, "name": titles.name_of(under[-1]) or name}
        if not under:
            put("from", "home" if xbmc.getCondVisibility("Window.IsActive(home)") else "search" if search_open() else "library")
        if not open_already:
            keep_pages(json.dumps(titles.pushed(under, page, focused())))
        if season is not None:
            put("season.of", page["id"])
            put("season", str(season))
            page = {**page, "land": (season, episode)}
        elif not under:
            put("season.of", "")
        asked = ask_page()
    show(asked, page, not under)


def focused():
    control = number(xbmc.getInfoLabel("System.CurrentControlID"))
    return [control, number(xbmc.getInfoLabel(f"Container({control}).CurrentItem"))]


def show(asked, page, opens, focus=None):
    """The window opens at once on an empty page of the right kind; reading the library takes longer than OK may. What the page does goes through
    `now`, which ends it when another one was asked for meanwhile."""
    def now(act, *given):
        with PAGE_LOCK:
            if asked != PAGE_ASKED:
                raise AnotherPage
            act(*given)

    write = functools.partial(now, put)
    with contextlib.suppress(AnotherPage):
        if opens:
            clear_page(page, write)
            now(kodi.open_window, f"ActivateWindow({PAGE})")
        describe(page, write)
        now(keep_name)
        give_focus(page, focus, now)
        now(xbmc.executebuiltin, "ClearProperty(lm.p.loading,home)")


def clear_page(page, put):
    """Only the name stays, or comes, while the page is read."""
    for name in PAGE_FIELDS:
        put(f"p.{name}", "")
    put("p.name", titles.name_of(page))
    put("p.kind", page["kind"])


def keep_name():
    """What Kodi calls the page on top of the pile stays with it, for the way back to it."""
    held, name = stack(), place("p.name")
    if held and name and name != titles.name_of(held[-1]):
        keep_pages(json.dumps([*held[:-1], {**held[-1], "name": name}]))


def back(_=""):
    with PAGE_LOCK:
        held = stack()
        if not held:
            return
        under = held[:-1]
        keep_pages(json.dumps(under) if under else "")
        asked = ask_page()
    if under:
        show(asked, under[-1], False, under[-1].get("focus"))
    else:
        leave()


def leave():
    """Out of the last page, also while it is still read. Kodi carries out what the helper sends in its order, so a focus of this page comes before
    the window goes, and ask_page has seen to it that none comes after. One that came later would take the focus of the next window away."""
    put("p.loading", "")
    put("return", "1")
    xbmc.executebuiltin("Action(Back)")


def page_done(_=""):
    """The last page of a destination was closed by Back: the destination has nothing left to come back to."""
    page_forget(page_owner())


def page_forget(owner):
    with PAGE_LOCK:
        keep(owner, "")


def forget(slot):
    """What the viewer had set in an own library goes with it, or the next one in its place would begin with that."""
    for name in library.KEPT:
        if skin_string(f"{name}_{slot}"):
            xbmc.executebuiltin(f"Skin.Reset({name}_{slot})")
    if place("tab.owner") == slot:
        put("tab.owner", "gone")
    apply_filters(slot, {})
    page_forget(slot)
    TREES.pop(slot, None)


def page_owner():
    origin = place("from")
    return origin if origin in ("home", "search") else current_library()


def keep_pages(value):
    """The pile of pages is the shown one and, for the destination it belongs to, kept for when that destination is picked again."""
    put("pages", value)
    keep(page_owner(), value)


def keep(owner, value):
    """The destinations with pages are named in lm.pages.kept: a place of the side menu knows its destination only by a string of the skin, and Kodi cannot ask for a
    property by a name that a string says."""
    others = [name for name in place("pages.kept").split() if name != owner]
    put(f"pages.{owner}", value)
    put("pages.kept", " ".join([*others, owner] if value else others))


def page_restore(owner=""):
    """A destination picked again shows the page it was left on, with the pile under it."""
    kept = place(f"pages.{owner}")
    pages = json.loads(kept) if kept else []
    if owner not in ("home", "search"):
        xbmc.executebuiltin(f"Skin.SetString(library,{owner})", True)
    if not pages:
        kodi.open_window("ActivateWindow(Home)" if owner == "home" else f"ActivateWindow({SEARCH})" if owner == "search" else f"ActivateWindow({LIBRARY})")
        return
    put("from", owner if owner in ("home", "search") else "library")
    with PAGE_LOCK:
        put("pages", kept)
        asked = ask_page()
    show(asked, pages[-1], True, pages[-1].get("focus"))


def show_again(focus_of=lambda page: None):
    """The page on top of the pile, asked for once more."""
    with PAGE_LOCK:
        held = stack()
        if not held:
            return
        asked = ask_page()
    show(asked, held[-1], False, focus_of(held[-1]))


def describe_again(_=""):
    show_again()


def after_film():
    """The page a film was started from has changed with it, and has its focus back."""
    if stack() and wait_for(f"Window.IsActive({PAGE})", 20):
        show_again(lambda page: page.get("focus") or ([802, 0] if page["kind"] in ("movie", "tvshow") else None))


def wait_for(condition, steps=WAIT_STEPS):
    monitor = xbmc.Monitor()
    for _ in range(steps):
        if xbmc.getCondVisibility(condition):
            return True
        if monitor.waitForAbort(WAIT_STEP_MS / 1000):
            return False
    return False


def on_page(act, *given):
    """The row and the focus belong to whatever is on the screen: a page that was left while it was read leaves them alone."""
    if page_is_open():
        act(*given)


def give_focus(page, focus, now):
    if not wait_for(f"Window.IsActive({PAGE})"):
        return
    now(on_page, put, "row", {"movie": "title", "episode": "title", "tvshow": "episodes" if place("season") else "title"}.get(page["kind"], "grid"))
    control = "" if kodi.menu_walks() else landing(page, focus)
    if control and not kodi.menu_walks():
        now(on_page, xbmc.executebuiltin, f"SetFocus({control})")


def landing(page, focus):
    """What SetFocus takes for a page that is written: a control, or a list with one of its rows once that row is there."""
    if place("p.failed"):
        return 990 if place("p.retry") and wait_for("Control.IsVisible(990)") else 9991
    if focus and focus[0]:
        control, row = focus
        there = row and wait_for(f"Integer.IsGreater(Container({control}).NumItems,{row - 1})")
        return f"{control},{row - 1},absolute" if there else control
    if page["kind"] in ("movie", "episode"):
        return 802
    if page["kind"] == "tvshow":
        row = number(place("p.row"))
        there = place("season") and wait_for(f"Integer.IsGreater(Container(860).NumItems,{row}) + String.IsEqual(Container(860).ListItem.Season,{place('season')})")
        return f"860,{row},absolute" if there else 802
    grid = 910 if page["kind"] == "person" else 920
    wait_for(f"Integer.IsGreater(Container({grid}).NumItems,0)")
    return f"{grid},0,absolute"


def language(code):
    return (xbmc.convertLanguage(code, xbmc.ENGLISH_NAME) or code) if code else ""


def describe(page, put):
    say, faces = titles.texts(kodi.spoken()), wrap.faces()
    clear_page(page, put)
    {"episode": describe_episode, "movie": describe_movie, "tvshow": describe_show, "person": describe_person, "set": describe_set}[page["kind"]](page, say, faces, put)
    put("p.kind", page["kind"])
    put("p.id", page["id"])
    put("p.key", f"{page['kind']}-{page['id']}")


def describe_text(name, plot, faces, put, width=PLOT_WIDTH):
    put("p.name", name)
    lines, missing = wrap.cut(faces["Regular"], plot, 14, width, 3, STRETCH)
    put("p.plot", "[CR]".join(lines))
    put("p.plot.count", len(lines))
    put("p.plot.cut", "1" if missing else "")
    put("p.plot.whole", plot)


def describe_title(item, say, faces, put):
    art = item.get("art", {})
    describe_text(item["title"], item.get("plot", ""), faces, put)
    put("p.fanart", art.get("fanart"))
    put("p.info", titles.info_line(item, say))
    score, critics = titles.scores(item)
    put("p.score", score)
    put("p.critics", critics)
    put("p.cast", "1" if item.get("cast") else "")
    describe_cast(item, put)
    put("p.watched", "1" if item.get("playcount") else "")
    facts = titles.facts(item, say)
    put("p.facts", len(facts))
    put("p.facts.longest", max((value for pair in facts for value in pair), key=lambda text: faces["Regular"].width(text, 14), default=""))
    for row in range(3):
        label, value = facts[row] if row < len(facts) else ("", "")
        put(f"p.fact{row + 1}.label", label)
        put(f"p.fact{row + 1}.value", value)


def describe_streams(details, say, put):
    sound = titles.sound_line(details, language, panel.codec_name, lambda count: panel.channel_name(count, say))
    words = [language(one.get("language", "")) for one in details.get("subtitle", [])]
    parts = titles.picture_line(details)
    if not parts:
        return
    put("p.sound", sound and sound + "  •  ")
    put("p.words", next(filter(None, words), str(len(words))) if words else say["off"])
    put("p.picture", "  •  ".join(parts) + "  •  ")


def fetch(method, params, key, say, put):
    """What Kodi holds under `key`; when it gives nothing the page says why instead (a gone item, or a failure that may pass, with Retry)."""
    result, error = kodi.ask(method, params)
    item = result.get(key)
    if not item:
        text, retry = titles.missing(error, say)
        put("p.failed", text)
        put("p.retry", "1" if retry else "")
    return item


def describe_movie(page, say, faces, put):
    item = fetch("VideoLibrary.GetMovieDetails", {"movieid": page["id"], "properties": MOVIE}, "moviedetails", say, put)
    if not item:
        return
    describe_title(item, say, faces, put)
    if item.get("setid", 0) > 0 and item.get("set"):
        seen = seen_rules("movies")
        if seen is not None:
            put("p.set", library.address("movies", [*library.set_rest(item["set"], item["title"]), *seen]))
            put("p.set.name", item["set"])
    describe_streams(item.get("streamdetails", {}), say, put)
    put("p.file", item["file"])
    put("p.trailer", item.get("trailer"))
    put("p.play", say["resume" if item["resume"]["position"] else "play"])
    describe_similar(item, "movie", put)


def describe_episode(page, say, faces, put):
    item = fetch("VideoLibrary.GetEpisodeDetails", {"episodeid": page["id"], "properties": EPISODE_PAGE}, "episodedetails", say, put)
    if not item:
        return
    art = item["art"]
    shown = {**item, "title": item["showtitle"], "genre": [],
             "art": {"fanart": art.get("thumb") or art.get("tvshow.fanart")}}
    describe_title(shown, say, faces, put)
    put("p.part", item["title"])
    place_in_show = titles.episode_code(item["season"], item["episode"], kodi.spoken())
    put("p.info", " · ".join(part for part in (place_in_show, item.get("firstaired", ""), titles.length(item["runtime"], say)) if part))
    describe_streams(item.get("streamdetails", {}), say, put)
    put("p.file", item["file"])
    put("p.play", say["resume" if item["resume"]["position"] else "play"])


SEASON_CHIPS = {"show": "", "rows": []}  # all seasons of the show on the page


def season_row(season, episodes, following):
    state = titles.season_state(season)
    of_season = [one for one in episodes if one["season"] == season["season"]]
    return {"state": state if state in ("", "watched") else max(1, min(20, round(int(state) / 5))), "number": str(season["season"]), "id": str(season["seasonid"]),
            "name": titles.season_name(season, xbmc.getLocalizedString(20373), xbmc.getLocalizedString(20381)), "card": titles.season_card(of_season, following)}


def seasons_on_page():
    return SEASONS if len(SEASON_CHIPS["rows"]) <= SEASONS else SEASONS - STEPS


def write_seasons(at, put):
    """Writes the chips of the page that has the season at this place among all, and tells its chip."""
    size = seasons_on_page()
    shown, page, more = tag_music.paged(SEASON_CHIPS["rows"], at // size + 1, size)
    put_rows("season", between_steps(shown, page, more), SEASONS, profile_marks.SEASON, put)
    return at - (page - 1) * size + (page > 1)


def season_step(chip):
    """OK on "Load more" goes on with the first new season, on "Back" with the last one before it."""
    page, size = number(place(f"season.{chip}.turn")), seasons_on_page()
    if not page:
        return
    if place("p.id") != SEASON_CHIPS["show"]:
        describe_again()
        return
    with PAGE_LOCK:
        chip = 821 + write_seasons(page * size - 1 if chip == "0" else (page - 1) * size, put)
        put("season.at", "")
    if wait_for(f"Control.IsVisible({chip})"):
        xbmc.executebuiltin(f"SetFocus({chip})")


def describe_show(page, say, faces, put):
    item = fetch("VideoLibrary.GetTVShowDetails", {"tvshowid": page["id"], "properties": SHOW}, "tvshowdetails", say, put)
    if not item:
        return
    cut = library.cut(kodi.call, *library_list.now())
    roots = [] if page["id"] in cut[1] else cut[0]
    seasons = kodi.call("VideoLibrary.GetSeasons", {"tvshowid": page["id"], "properties": ["title", "season", "episode", "watchedepisodes"],
                                                    "sort": {"method": "season", "order": "ascending"}}).get("seasons", [])
    episodes = library.scoped_episodes(kodi.call, {"tvshowid": page["id"], "properties": EPISODE}, cut)
    if roots:
        scoped_seasons = []
        for season in seasons:
            found = [episode for episode in episodes if episode["season"] == season["season"]]
            if found:
                scoped_seasons.append({**season, "episode": len(found), "watchedepisodes": sum(bool(episode["playcount"]) for episode in found)})
        seasons = scoped_seasons
        item = {**item, "episode": len(episodes), "watchedepisodes": sum(bool(episode["playcount"]) for episode in episodes)}
    describe_title(item, say, faces, put)
    describe_similar(item, "tvshow", put)
    seasons = titles.season_order(seasons, skin_string("specials"), titles.first_aired(episodes))
    following = titles.next_episode(episodes)
    kept = (number(place("season.of")), number(place("season"))) if place("season.of") and place("season") else None
    chosen = titles.season_shown([one["season"] for one in seasons], following["season"], kept, page["id"]) if following else None
    at = next((row for row, season in enumerate(seasons) if season["season"] == chosen), 0)
    SEASON_CHIPS.update(show=str(page["id"]), rows=[] if titles.flattened(seasons) else [season_row(season, episodes, following) for season in seasons])
    chip = write_seasons(at, put)
    put("season.scope", in_address(category_paths.as_xsp(category_paths.included(roots))))
    put("p.started","1" if following and following.get("resume", {}).get("position") else "")
    put("p.empty", "" if seasons else "seasons")
    put("p.loaded", "1")
    if following is None:
        put("season", "")
        put("p.play", say["play"])
        return
    describe_streams(following.get("streamdetails", {}), say, put)
    put("p.file", following["file"])
    put("p.play", f"  {titles.episode_code(following['season'], following['episode'], kodi.spoken())}")
    put("season.at", str(chip))
    put("season", str(chosen))
    put("season.of", page["id"])
    same = sorted((one for one in episodes if one["season"] == chosen), key=lambda one: one["episode"])
    landing = next((one for one in same if (one["season"], one["episode"]) == page.get("land")), following)
    put("p.row", same.index(landing) if landing in same else max(0, titles.season_card(same, None) - 1))


def seen_rules(kind):
    """What lets through the titles that may stand among others: those of the visible libraries of this kind. None when there is no such library."""
    state, selections = library_list.now()
    rule = libraries.any_of(libraries.visible_of(kind, state), state, selections)
    return None if rule is None else [rule] if rule else []


def titles_with(kind, person):
    """(those he plays in, for films also those he directed, Kodi's own list of them)"""
    (method, key), seen = library.METHODS[kind], seen_rules(kind)
    if seen is None:
        return [], ""
    his = [{"field": field, "operator": "is", "value": [person]} for field in (("actor", "director") if kind == "movies" else ("actor",))]
    rules = [category_paths.group("or", his), *seen]
    found = kodi.call(method, {"filter": category_paths.group("and", rules), "properties": ["cast"]}).get(key, [])
    return found, library.address(key, rules) if found else ""


SET_QUESTION = {"properties": ["title", "plot", "art"], "movies": {"properties": BRIEF, "sort": {"method": "year", "order": "ascending"}}}


def set_details(number):
    return with_seen_films(kodi.call("VideoLibrary.GetMovieSetDetails", {**SET_QUESTION, "setid": number}).get("setdetails", {}))


def with_seen_films(collection):
    """The collection without the films of hidden libraries."""
    if not collection.get("movies"):
        return collection
    state, selections = library_list.now()
    seen = library.ids(kodi.call, "movies", libraries.visible_of("movies", state), state, selections, {"field": "set", "operator": "is", "value": [collection["title"]]})
    return collection if seen is None else {**collection, "movies": [film for film in collection["movies"] if film["movieid"] in seen]}


def describe_person(page, say, faces, put):
    (films, films_at), (shows, shows_at) = (titles_with(kind, page["id"]) for kind in library.METHODS)
    portraits = [one.get("thumbnail") for film in [*films, *shows] for one in film.get("cast", []) if one["name"] == page["id"] and one.get("thumbnail")]
    put("p.name", page["id"])
    put("p.role", page.get("role"))
    put("p.count", titles.counted(len(films) + len(shows), kodi.spoken()))
    put("p.poster", portraits[0] if portraits else "")
    put("p.titles", films_at)
    put("p.shows", shows_at)
    put("p.failed", "" if films or shows else say["no_items"])


def describe_set(page, say, faces, put):
    item = fetch("VideoLibrary.GetMovieSetDetails", {**SET_QUESTION, "setid": page["id"]}, "setdetails", say, put)
    if not item:
        return
    films, seen = with_seen_films(item).get("movies", []), seen_rules("movies")
    put("p.fanart", item.get("art", {}).get("fanart") or next((film["art"]["fanart"] for film in films if film.get("art", {}).get("fanart")), ""))
    put("p.poster", item.get("art", {}).get("poster"))
    describe_text(item.get("title", ""), item.get("plot", ""), faces, put, SIDE_WIDTH)
    years = [film["year"] for film in films if film.get("year")]
    span = f"  ·  {min(years)}–{max(years)}" if years and min(years) != max(years) else ""
    put("p.count", titles.counted(len(films), kodi.spoken(), "item") + span)
    if not films:
        put("p.failed", say["no_items"])
        return
    put("p.titles", library.address("movies", seen, within=f"sets/{page['id']}") if seen else f"videodb://movies/sets/{page['id']}/")


def show_episodes(asked):
    """Of one show: those that its page has."""
    return library.scoped_episodes(kodi.call, asked, library.cut(kodi.call, *library_list.now()))


def page_files():
    held = stack()
    if not held:
        return []
    page = held[-1]
    if page["kind"] == "set":
        return set_details(page["id"]).get("movies", [])
    return show_episodes({"tvshowid": page["id"], "properties": ["file"]})


def play(_=""):
    start_playlist(files_in(page_files()), False)


# the item menu

def details(kind, number):
    if kind == "set":
        collection = set_details(number)  # Kodi's own playcount counts the films of hidden libraries too
        return {**collection, "playcount": min((film["playcount"] for film in collection.get("movies", [])), default=0)} if collection else {}
    method = {"movie": "GetMovieDetails", "episode": "GetEpisodeDetails", "tvshow": "GetTVShowDetails", "season": "GetSeasonDetails"}.get(kind)
    if method is None:
        return {}
    wanted = {"movie": [*BRIEF, "trailer", "streamdetails", "userrating", "setid"], "episode": [*EPISODE, "userrating"],
              "tvshow": [*SHOW_BRIEF, "userrating", "file"], "season": ["title", "season", "tvshowid", "playcount", "userrating"]}[kind]
    item = kodi.call(f"VideoLibrary.{method}", {f"{kind}id": number, "properties": wanted}).get(f"{kind}details", {})
    if item and kind == "season" and "title" not in item:
        item["title"] = item.get("label", "")
    return item


def chip_season():
    control = number(xbmc.getInfoLabel("System.CurrentControlID"))
    return place(f"season.{control - 821}.id") if 821 <= control < 821 + SEASONS and page_is_open() else ""


def episode_menu(slot, ident=""):
    slot = number(slot)
    visible = xbmc.getInfoLabel(f"Container(860).ListItemPosition({slot}).DBID")
    if not visible or ident and ident != visible or not page_is_open():
        return
    xbmc.executebuiltin(f"SetFocus(860,{slot})")
    if wait_for(f"Control.HasFocus(860) + String.IsEqual(Container(860).ListItem.DBID,{number(visible)})"):
        menu_command("", "episode", visible)


def menu_command(where="", kind="", ident=""):
    control = xbmc.getInfoLabel("System.CurrentControlID")
    if not where and not kind and 8660 <= number(control) < 8676:
        episode_menu(number(control) - 8660)
        return
    if where == "selection" or not where and control in ("859", "861"):
        kind = kind or ("season" if control == "859" else "episode")
        if kind == "season":
            chip = number(place("season.at"))
            ident = place(f"season.{chip}.id")
            source = 821 + chip
        else:
            ident = xbmc.getInfoLabel("Container(860).ListItem.DBID")
            source = 860
        if not ident:
            return
        xbmc.executebuiltin(f"SetFocus({source})", True)
    if where == "home":
        where = "home" if control == "101" else ""
        if not kind:
            row = number(control)
            kind = xbmc.getInfoLabel(f"Container({row}).ListItem.Property(dbtype)") or xbmc.getInfoLabel(f"Container({row}).ListItem.DBTYPE")
            ident = xbmc.getInfoLabel(f"Container({row}).ListItem.Property(dbid)") or xbmc.getInfoLabel(f"Container({row}).ListItem.DBID")
    if not kind and where != "page" and chip_season():
        kind, ident = "season", chip_season()
    if not kind and where != "page" and control == "55":
        tree_menu()
        return
    if not kind and where != "page" and control == "50" and tile_menu():
        return
    if not kind and where != "page" and control == "75":
        playlist_card_menu()
        return
    if not kind and where != "page" and xbmc.getCondVisibility(f"Window.IsActive({PLAYLIST_PAGE})") and control in ("1350", "1351", "1352", "1353"):
        playlist_row_menu()
        return
    if where == "page" and stack():
        kind, ident = stack()[-1]["kind"], stack()[-1]["id"]
    elif not kind and search_open():
        row = number(xbmc.getInfoLabel("System.CurrentControlID")) - 1000
        kind, ident = result_property(row, "kind"), result_property(row, "ident")
    elif not kind:
        kind = xbmc.getInfoLabel("ListItem.DBTYPE") or xbmc.getInfoLabel("ListItem.Property(dbtype)")
        ident = xbmc.getInfoLabel("ListItem.Property(dbid)") or xbmc.getInfoLabel("ListItem.DBID")
    item = details(kind, number(ident))
    if not item:
        xbmc.executebuiltin("Action(ContextMenu)")
        return
    if where == "page" and kind == "tvshow":
        item["started"] = bool(place("p.started"))
    say = menu.texts(kodi.spoken())
    allow_delete = kind in ("movie", "episode") and menu.deletable(item.get("file", "")) and file_deletion_allowed()
    entries = menu.entries(item, kind, where, allow_delete=allow_delete)
    native = where != "page" and kind != "season"
    put("menu.title", item["title"])
    picked = xbmcgui.Dialog().contextmenu([say[entry] for entry in entries] + ([say["more"]] if native else []))
    put("menu.title", "")
    if native and picked == len(entries):
        xbmc.executebuiltin("Action(ContextMenu)")
    elif picked >= 0:
        act(entries[picked], item, kind, number(ident))


def menu_pick(kind, ident, key):
    """One entry of the item menu without the menu: for the lab and for the voice."""
    item = details(kind, number(ident))
    if item:
        act(key, item, kind, number(ident))


def season_files(item, ident):
    return files_in(show_episodes({"tvshowid": item["tvshowid"], "season": item["season"],
                                   "properties": ["file", "season", "episode"], "sort": {"method": "episode", "order": "ascending"}}))


def show_files(ident, specials=True):
    found = sorted(show_episodes({"tvshowid": ident, "properties": ["file", "season", "episode"]}), key=episode_place)
    return files_in(one for one in found if specials or one["season"])


def files_of(item, kind, ident):
    if kind in ("movie", "episode"):
        return [item["file"]] if item.get("file") else []
    if kind == "season":
        return season_files(item, ident)
    return show_files(ident)


def act(entry, item, kind, ident):
    say = menu.texts(kodi.spoken())
    if entry == "rate":
        start_rating(kind, ident, item)
    elif entry == "addto":
        start_add(kind, ident, item)
    elif entry == "removeset":
        remove_from_set(item, ident, say)
    elif entry == "edit":
        from . import area_edit
        area_edit.open_editor(kind, ident)
    elif entry == "quicktag":
        from . import area_edit
        area_edit.quick_tag(kind, ident)
    elif entry == "match":
        fix_match(kind, ident, item)
    elif entry == "delete":
        delete_item(kind, ident, item, say)
    elif kind in ("tvshow", "season") and entry in ("beginning", "shuffle"):
        if kind == "season":
            files = season_files(item, ident)
        elif entry == "beginning":
            files = show_files(ident, False) or show_files(ident)
        else:
            files = show_files(ident)
        start_playlist(files, False, shuffled=entry == "shuffle")
    elif kind == "set" and entry in ("play", "shuffle"):
        files = [one["file"] for one in item.get("movies", [])]
        start_playlist(files, False, shuffled=entry == "shuffle")
    elif entry in ("play", "beginning"):
        play_title(kind, ident, False)
    elif entry in ("watched", "unwatched"):
        mark(kind, ident, entry == "watched", item.get("movies", []))
    elif entry == "forget":
        kodi.call(*menu.forget_call(kind, ident))
        changed()
    elif entry == "series":
        open_page("tvshow", item["tvshowid"], name=item.get("showtitle", ""))
    elif entry == "trailer":
        xbmc.executebuiltin(f'PlayMedia({quoted(item["trailer"])})')
    elif entry == "file":
        file_info(item)
    elif entry == "details":
        open_page(kind, ident, name=page_name({"type": kind, **item}))


def file_info(item):
    say = titles.texts(kodi.spoken())
    streams = item.get("streamdetails", {})
    size = xbmcvfs.Stat(item["file"]).st_size()
    lines = [item["file"], menu.size(size, kodi.spoken()), "  •  ".join(titles.picture_line(streams)), ""]
    lines += [titles.sound_line({"audio": [one]}, language, panel.codec_name, lambda count: panel.channel_name(count, say)) for one in streams.get("audio", [])]
    lines += ["", ", ".join(language(one.get("language", "")) for one in streams.get("subtitle", []))]
    put("file.title", item["title"])
    put("file.text", "\n".join(lines))
    open_sheet("file")


def turn_page(way):
    """A swipe in the sheet from the right. The finger has given the focus to what it is on: the bar, which it has drawn along already, or a row of another sheet stays as it is."""
    if xbmc.getCondVisibility("Control.HasFocus(764)"):
        xbmc.executebuiltin(f"Page{way}(761)")


def mark(kind, ident, seen, films=()):
    if kind == "season":
        season = details("season", ident)
        for one in show_episodes({"tvshowid": season["tvshowid"], "season": season["season"], "properties": ["playcount"]}):
            if bool(one["playcount"]) != seen:
                kodi.call(*menu.watched_call("episode", one["episodeid"], seen))
    elif kind == "set":
        for one in films:
            if bool(one["playcount"]) != seen:
                kodi.call(*menu.watched_call("movie", one["movieid"], seen))
    elif kind == "tvshow":
        for one in show_episodes({"tvshowid": ident, "properties": ["playcount"]}):
            if bool(one["playcount"]) != seen:
                kodi.call(*menu.watched_call("episode", one["episodeid"], seen))
    else:
        kodi.call(*menu.watched_call(kind, ident, seen))
    changed()
    say = menu.texts(kodi.spoken())
    playlist_notice("", say["marked_watched" if seen else "marked_unwatched"])


def changed(titles=False):
    """A title has another mark or place now. `titles`: it may also stand in another library, or be a new one."""
    search_changed()
    if page_is_open():
        focus = focused()
        show_again(lambda page: page.get("focus") if focus[0] in BACK_STEPS else focus)
    area_home.refresh("list" if titles else "marks")


def watched(_=""):
    held = stack()
    if held and held[-1]["kind"] in ("movie", "tvshow", "episode"):
        mark(held[-1]["kind"], held[-1]["id"], not place("p.watched"))


# rate, add to, fix match, delete

PICKS = 60
RATING = {"kind": "", "id": 0}
RATING_LOCK = threading.Lock()
ADDING = {"kind": "", "id": 0, "item": {}, "target": ""}
CHOICE_DIALOGS = "Window.IsActive(selectdialog) | Window.IsActive(yesnodialog) | Window.IsActive(virtualkeyboard) | Window.IsActive(progressdialog) | Window.IsActive(busydialog)"
MATCH_CHOICE_SECONDS, MATCH_QUIET_STEPS = 30, 8
LOCAL_INFO_FOUND = 20446
SHEET_REOPEN_PAUSE = 0.5


def open_sheet(name):
    put("sheet", name)
    xbmc.executebuiltin("ActivateWindow(1142)")


def put_rating(value):
    kodi.home().setProperty("lm.rate.value", str(value))
    kodi.home().setProperty("lm.rate.text", f"{value / 2:g}")
    for at, name in enumerate(menu.stars(value)):
        kodi.home().setProperty(f"lm.rate.star.{at}", name)


def start_rating(kind, ident, item):
    RATING.update(kind=kind, id=ident)
    put_rating(item.get("userrating") or 0)
    open_sheet("rate")


def rate_step(step="0"):
    """Left and Right on the stars: half a star each, saved at once."""
    rate_set(None, int(step))


def rate_set(value, step=0):
    """The pointer sets the score where it presses, rounded across the stars to half stars; a key moves it by a step."""
    if not RATING["kind"]:
        return
    with RATING_LOCK:
        value = menu.rated(number(place("rate.value")), step) if value is None else menu.rated(0, int(value))
        put_rating(value)
        if kodi.call(*menu.rating_call(RATING["kind"], RATING["id"], value)) != "OK":
            playlist_notice("", menu.texts(kodi.spoken())["rate_failed"])


def rate_done(_=""):
    if RATING["kind"]:
        RATING["kind"] = ""
        wait_for("!Window.IsActive(1142)", 40)
        changed()


def start_add(kind, ident, item):
    ADDING.update(kind=kind, id=ident, item=item)
    if kind == "movie":
        open_sheet("addto")
    else:
        show_pick("playlist")


def add_target(target):
    """The sheet that asked is closing; a sheet asked for while it still closes does not open."""
    wait_for("!Window.IsActive(1142)", 40)
    xbmc.Monitor().waitForAbort(SHEET_REOPEN_PAUSE)
    show_pick(target)


def show_pick(target):
    say = menu.texts(kodi.spoken())
    ADDING["target"] = target
    if target == "playlist":
        rows = [{"label": f"{one['name']}  ·  {one['subtitle']}",
                 "file": one["file"], "smart": "1" if one["smart"] else ""}
                for one in playlist_cards()]
    else:
        found = kodi.call("VideoLibrary.GetMovieSets", {"properties": ["title"], "sort": {"method": "title", "order": "ascending"}}).get("sets", [])
        rows = [{"label": one["title"], "name": one["title"]} for one in found]
    kodi.write_rows("pick", rows[:PICKS - 1], ("label", "name", "file", "smart"))
    put("pick.title", say["select_playlist" if target == "playlist" else "select_collection"])
    put("sheet", "pick")
    if not xbmc.getCondVisibility("Window.IsActive(1142)"):
        xbmc.executebuiltin("ActivateWindow(1142)")


def pick(at="new"):
    say = menu.texts(kodi.spoken())
    item, kind, ident = ADDING["item"], ADDING["kind"], ADDING["id"]
    title = item.get("title", "")
    if ADDING["target"] == "playlist":
        if at == "new":
            name = playlists.safe_name(xbmcgui.Dialog().input(say["create_playlist"]))
            file = f"{name}.m3u"
        else:
            name, file = "", place(f"pick.{at}.file")
        if at == "new" and not name:
            return
        path = PLAYLIST_FOLDER + file
        target = playlist_target(path)
        if target is None:
            playlist_notice(title, xbmc.getLocalizedString(40005))
            return
        if not xbmcgui.Dialog().yesno(xbmc.getLocalizedString(526), str(target)):
            return
        existed = target.exists()
        previous = playlist_entries(path) if existed else []
        if previous is None:
            playlist_notice(title, xbmc.getLocalizedString(40005))
            return
        if not playlist_store(path, [*previous, *files_of(item, kind, ident)], previous):
            playlist_notice(title, xbmc.getLocalizedString(329))
            return
        playlist_notice(title, say["playlist_added" if existed else "playlist_created"])
    else:
        name = xbmcgui.Dialog().input(say["collection_name"]).strip() if at == "new" else place(f"pick.{at}.name")
        if name and kodi.call(*menu.collection_call(ident, name)) == "OK":
            playlist_notice(title, say["collection_created" if at == "new" else "collection_added"])
            changed()


def remove_from_set(item, ident, say):
    if not xbmcgui.Dialog().yesno(say["removeset"], say["remove_confirm"].format(item["title"]), nolabel=say["cancel"], yeslabel=say["removeset"]):
        return
    done = kodi.call(*menu.collection_call(ident, "")) == "OK"
    playlist_notice(item["title"], say["removed" if done else "remove_failed"])
    changed()


def match_watch(state):
    """Kodi's own information dialog has the Refresh button that asks the scraper; it is pressed for the viewer and the dialog is closed again when the
    scraper has answered, so only the scraper's choice shows."""
    monitor = xbmc.Monitor()
    if not wait_for("Window.IsActive(movieinformation)", 120):
        return
    xbmc.executebuiltin("SendClick(12003,6)")
    waited, quiet = 0.0, 0
    while not state["ended"] and not monitor.waitForAbort(0.25):
        waited += 0.25
        if xbmc.getCondVisibility("Window.IsActive(yesnodialog)") and xbmc.getInfoLabel("Control.GetLabel(9)") == xbmc.getLocalizedString(LOCAL_INFO_FOUND):
            xbmc.executebuiltin("SendClick(11)")
        if xbmc.getCondVisibility(CHOICE_DIALOGS):
            state["choice"] = True
            quiet = 0
        elif xbmc.getCondVisibility("Window.IsActive(movieinformation)") and state["choice"]:
            quiet += 1
            if quiet >= MATCH_QUIET_STEPS:
                xbmc.executebuiltin("Dialog.Close(movieinformation,true)")
                return
        if not state["choice"] and waited > MATCH_CHOICE_SECONDS:
            state["failed"] = True
            xbmc.executebuiltin("Dialog.Close(all,true)")
            return


def fix_match(kind, ident, item):
    say = menu.texts(kodi.spoken())
    shown = xbmcgui.ListItem(item.get("title", ""), path=item.get("file", ""))
    tag = shown.getVideoInfoTag()
    tag.setDbId(ident)
    tag.setMediaType(kind)
    tag.setPath(item.get("file", ""))
    shown.setIsFolder(kind == "tvshow")
    state = {"ended": False, "choice": False, "failed": False}
    before = (item.get("title"), item.get("year"))
    put("fixing", "1")
    watcher = threading.Thread(target=match_watch, args=(state,))
    watcher.start()
    try:
        xbmcgui.Dialog().info(shown)
    finally:
        state["ended"] = True
        watcher.join()
        put("fixing", "")
    now = ident if details(kind, ident) else relocated(kind, item)
    after = details(kind, now) if now else {}
    if state["failed"]:
        playlist_notice(item.get("title", ""), say["match_failed"])
    elif (after.get("title"), after.get("year")) != before:
        playlist_notice(after.get("title", ""), say["match_applied"])
    with PAGE_LOCK:
        held = stack()
        moved = held and page_is_open() and (held[-1]["kind"], held[-1]["id"]) == (kind, ident) and now != ident
        if moved and now:
            keep_pages(json.dumps([*held[:-1], {**held[-1], "id": now}]))
    if moved and not now:
        back()
        return
    changed(titles=True)


def relocated(kind, item):
    """A title that Kodi read anew has a new number in the library: a film is found again by its file, a show by its folder."""
    return next((one[f"{kind}id"] for one in titles_of(kind, item.get("file", ""))), 0)


def titles_of(kind, path, properties=()):
    """What the library has of a file, or of the folder of a show. For a film in several parts, in an archive or of an add-on Kodi calls the whole path the name
    of the file."""
    names = [file_name(path), path]
    method, key, field, value = {"movie": ("GetMovies", "movies", "filename", names), "episode": ("GetEpisodes", "episodes", "filename", names),
                                 "tvshow": ("GetTVShows", "tvshows", "path", [path])}[kind]
    found = kodi.call(f"VideoLibrary.{method}", {"filter": {"field": field, "operator": "is", "value": value}, "properties": ["file", *properties]}).get(key, [])
    return [one for one in found if one["file"] == path]


def file_deletion_allowed():
    setting = kodi.call("Settings.GetSettingValue", {"setting": "filelists.allowfiledeletion"})
    return isinstance(setting, dict) and setting.get("value") is True


def other_versions(ident, path):
    """The other files of a film: Kodi takes them out of the library together with this one. None when Kodi does not name this one."""
    found = kodi.call("Files.GetDirectory", {"directory": f"videodb://movies/videoversions/0/?mediaid={ident}", "media": "video", "properties": ["file"]}).get("files", [])
    files = sorted(one["file"] for one in found)
    return [file for file in files if file != path] if path in files else None


def names_beside(path, others):
    """The others by their place below the folder that all of them share, or whole when that is only a disk: names alone can be the same."""
    files = [folders.address_of(file) for file in others]
    shared = file_folder(os.path.commonprefix([path, *files]))
    if not ntpath.splitdrive(shared)[1].strip("/\\"):
        return files
    return [file[len(shared):] for file in files]


def delete_item(kind, ident, item, say):
    path, title = item.get("file", ""), item.get("title", "")
    if kind not in ("movie", "episode") or not file_deletion_allowed() or not menu.deletable(path) or not xbmcvfs.exists(path):
        playlist_notice(title, say["delete_failed"])
        return
    folder, name = ntpath.split(path)
    asked = None
    while True:
        held = titles_of(kind, path, ["title", "season", "episode"]) if kind == "episode" else [{"movieid": ident}]
        others = other_versions(ident, path) if kind == "movie" else []
        numbers = sorted(one[f"{kind}id"] for one in held)
        if not held or others is None or not asked and ident not in numbers:  # Kodi did not say what else the file holds
            playlist_notice(title, say["delete_failed"])
            return
        lines = [f"{titles.episode_code(one['season'], one['episode'], kodi.spoken())}  {one['title']}" for one in held] if numbers != [ident] else []
        heading, told = say[f"delete_{kind}_title"], [*lines, name, folder]
        if others:
            heading, told = say["delete_movie"], [say["delete_file"], name, folder, "", say["delete_others"], *names_beside(path, others)]
        if (numbers, heading, told) == asked:
            break
        asked = numbers, heading, told
        if not xbmcgui.Dialog().yesno(heading, "\n".join(told), nolabel=say["cancel"], yeslabel=say[f"delete_{kind}"]):
            return
    if not file_deletion_allowed() or not xbmcvfs.delete(path):
        playlist_notice(title, say["delete_failed"])
        return
    for number in numbers:  # the file is gone, whatever Kodi answers: it says OK also for an entry that it could not take out
        kodi.call(*menu.remove_call(kind, number))
    playlist_notice(title, say["deleted"])
    held = stack()
    if page_is_open() and held and (held[-1]["kind"], held[-1]["id"]) == (kind, ident):
        back()
        area_home.refresh("list")
    else:
        xbmc.executebuiltin("Container.Refresh")
        changed(titles=True)


# playlists

PLAYLIST_PAGE, PLAYLIST_CARDS, PLAYLIST_ROWS = 1143, 200, 500
PLAYLIST_EDIT = None
PLAYLIST_READ = "", [], []  # the open playlist, its files and the rows of its page, as Kodi has read them
PLAYLIST_FOLDER = "special://profile/playlists/video/"
PLAYLIST_MUSIC_FOLDER = "special://profile/playlists/music/"
PLAYLIST_ITEM = ["title", "art", "runtime", "showtitle", "season", "episode", "duration", "artist", "year", "file"]


def playlist_text(name):
    return playlists.texts(kodi.spoken())[name]


def playlist_entries(path, read=playlists.editable_entries):
    target = playlist_target(path)
    if target is None:
        return None
    try:
        return read(target.read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError):
        return None


def playlist_store(path, entries, expected=None):
    target = playlist_target(path)
    if target is None:
        return False
    temp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
    try:
        previous = playlist_bytes(target)
        current = playlists.editable_entries(previous.decode("utf-8-sig")) if previous is not None else []
        if expected is not None and current != expected:
            return False
        data = playlists.text(entries).encode("utf-8")
        if playlists.editable_entries(data.decode("utf-8")) != entries:
            return False
        with xbmcvfs.File(str(temp), "w") as file:
            if not file.write(bytearray(data)):
                return False
        if temp.read_bytes() != data or playlist_target(path) != target or playlist_bytes(target) != previous:
            return False
        # Kodi's Windows VFS rename cannot replace an existing file.
        temp.replace(target)
        return True
    except (OSError, ValueError):
        return False
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            xbmc.log("script.lexmedia: could not remove temporary playlist", xbmc.LOGWARNING)


def playlist_items(path, music_files=False):
    media = "music" if music_files else "video"
    found = kodi.call("Files.GetDirectory", {"directory": path, "media": media, "properties": PLAYLIST_ITEM}).get("files", [])
    return [item for item in found if item.get("filetype") != "directory"] or lone_entry(path, media)


def lone_entry(path, media):
    """Kodi opens a playlist as a folder only when it holds two entries or more."""
    alone = playlist_entries(path, playlists.lone)
    if not alone:
        return []
    name, line = alone
    file = playlists.whole(str(playlist_target(path).parent), line)
    known = kodi.call("Files.GetFileDetails", {"file": file, "media": media, "properties": PLAYLIST_ITEM}).get("filedetails", {})
    return [{**known, "file": file, "label": name or known.get("label") or file_name(file)}]


def playlist_bytes(target):
    try:
        return target.read_bytes()
    except FileNotFoundError:
        return None


def playlist_target(path):
    if not path:
        return None
    folder, name = path.rsplit("/", 1) if "/" in path else ("", path)
    if folder + "/" not in (PLAYLIST_FOLDER, PLAYLIST_MUSIC_FOLDER) or any(char in name for char in playlists.FORBIDDEN + "\x00\r\n") or not name.endswith((".m3u", ".m3u8")):
        return None
    target = Path(xbmcvfs.translatePath(path))
    profile = Path(xbmcvfs.translatePath("special://profile/"))
    if not target.is_absolute() or not profile.is_absolute():
        return None
    try:
        expected = profile.resolve() / without_prefix(path, "special://profile/")
        if target.is_symlink() or target.parent.resolve() != expected.parent or target.name != expected.name or target.exists() and not target.is_file():
            return None
        return expected
    except (OSError, RuntimeError):
        return None


def playlist_cards(kind=""):
    folder = PLAYLIST_MUSIC_FOLDER if kind == "music" else PLAYLIST_FOLDER
    language = kodi.spoken()
    found = kodi.call("Files.GetDirectory", {"directory": folder, "media": "files"}).get("files", [])
    names = [ntpath.basename(item["file"].rstrip("/\\")) for item in found if item.get("file")]
    rows = []
    for one in playlists.listed(names):
        count = 0 if one["smart"] else len(playlist_entries(folder + one["file"]) or playlist_items(folder + one["file"], kind == "music"))
        rows.append(playlists.card(one, count, language))
    return rows


def playlists_tab(kind=""):
    rows = playlist_cards(kind)
    kodi.write_rows("plist", rows[:PLAYLIST_CARDS], profile_marks.ROWS["plist"])
    kodi.home().setProperty("lm.plist.count", str(len(rows)))


def playlist_notice(name, text):
    xbmcgui.Dialog().notification(name, text, "", 3000, False)


def playlist_read():
    """Reads the open playlist. Kodi takes seconds for a long one on a weak box, so it is kept for its other pages and for Play."""
    global PLAYLIST_READ
    path, language = place("pl.file"), kodi.spoken()
    items = playlist_items(path, bool(place("pl.music")))
    PLAYLIST_READ = path, [item["file"] for item in items], [playlists.row(item, language) for item in items]


def playlist_kept():
    """(files, rows) of the open playlist, also those its page does not show."""
    if PLAYLIST_READ[0] != place("pl.file"):
        playlist_read()
    return PLAYLIST_READ[1:]


def playlist_write_page():
    """Writes a page of the open playlist: its rows with the steps, their stamp, and how many items the playlist has."""
    stamp, (_, whole) = str(time.time()), playlist_kept()
    shown, page, more = tag_music.paged(whole, max(1, number(place("pl.page"))), PLAYLIST_ROWS)
    rows = between_steps(shown, page, more)
    kodi.write_rows("pl", [{**row, "stamp": stamp} for row in rows], ("name", "subtitle", "thumb", "file", "kind", "ident", "stamp", "turn"))
    put("pl.page", page)
    kodi.home().setProperty("lm.pl.count", str(len(whole)))
    put("pl.facts", playlists.facts(len(whole), bool(place("pl.smart")), bool(place("pl.music")), kodi.spoken()))
    return rows, stamp, len(whole)


def playlist_read_rows():
    """Reads the open playlist anew, writes its rows and tells their stamp; the list takes them within a second."""
    playlist_read()
    return playlist_write_page()[1:]


def playlist_step(row):
    """OK on "Load more" or "Back"."""
    page = number(place(f"pl.{row}.turn"))
    onward = page > number(place("pl.page"))
    put("pl.page", page)
    focus_after_step(1350, playlist_write_page()[0], onward)


def playlist_wait_rows(stamp, count):
    return not count or wait_for(f"String.IsEqual(Container(1350).ListItemAbsolute(0).Property(stamp),{stamp})", ROWS_TAKEN)


def playlist_open(at, kind=""):
    if kind == "music":
        open_playlist(number(at), True)
        return
    once(lambda: open_playlist(number(at), False))


def open_playlist(at, music_files=False):
    global PLAYLIST_EDIT
    name = place(f"plist.{at}.name")
    if not name:
        return
    put("pl.file", (PLAYLIST_MUSIC_FOLDER if music_files else PLAYLIST_FOLDER) + place(f"plist.{at}.file"))
    put("pl.name", name)
    put("pl.smart", place(f"plist.{at}.smart"))
    put("pl.music", "1" if music_files else "")
    put("pl.edit", "")
    put("pl.page", "")
    PLAYLIST_EDIT = None
    playlist_read_rows()
    put("return", "1")
    xbmc.executebuiltin(f"ActivateWindow({PLAYLIST_PAGE})")


FILMS, FILMS_BATCH = 1, 50
FILMS_LOCK = threading.RLock()
FILLING = 0  # the number of the list that went into the queue of films last


def start_playlist(files, music_files, at=0, shuffled=False):
    if not files:
        nothing_to_play()
        return
    put("return", "1")
    if music_files:
        from . import area_music
        area_music.queue_up(files, shuffled=shuffled, source=place("pl.name"), first=at)
    else:
        play_films(files, at, shuffled)


def add_films(files):
    kodi.call("Playlist.Add", {"playlistid": FILMS, "item": [{"file": file} for file in files]})


def films_queued():
    """(the first film of Kodi's queue, how many it has)"""
    found = kodi.call("Playlist.GetItems", {"playlistid": FILMS, "properties": ["file"], "limits": {"start": 0, "end": 1}})
    return next((item["file"] for item in found.get("items", [])), ""), found.get("limits", {}).get("total", 0)


def take_back(files, size):
    """Kodi looks for the files of a call before it adds them. When another film has begun meanwhile, they stand behind it."""
    start = max(1, size - len(files))
    found = kodi.call("Playlist.GetItems", {"playlistid": FILMS, "properties": ["file"], "limits": {"start": start, "end": size}}).get("items", [])
    ours = itertools.takewhile(lambda place: found[place - start]["file"] in files, range(start + len(found) - 1, start - 1, -1))
    kodi.call_each("Playlist.Remove", [{"playlistid": FILMS, "position": place} for place in ours])


def play_films(files, at, shuffled):
    """The first films play while the rest is added. Something else that is played meanwhile keeps its queue: it begins with another film or is shorter."""
    global FILLING
    if shuffled:
        files = random.sample(files, len(files))
    with FILMS_LOCK:
        FILLING = filling = FILLING + 1
        kodi.call("Playlist.Clear", {"playlistid": FILMS})
        position, added = queue.begun(add_films, lambda: films_queued()[1], files, at, FILMS_BATCH)
        kodi.call("Player.Open", {"item": {"playlistid": FILMS} if shuffled else {"playlistid": FILMS, "position": position}, "options": {"shuffled": shuffled}})
        first, length = films_queued()
    monitor = xbmc.Monitor()
    for start in range(added, len(files), FILMS_BATCH):
        with FILMS_LOCK:
            now, size = films_queued()
            if monitor.abortRequested() or filling != FILLING or now != first or size < length:
                return
            length, batch = size, files[start:start + FILMS_BATCH]
            add_films(batch)
            now, size = films_queued()
            if now != first:
                take_back(batch, size)
                return


def playlist_files():
    return playlist_kept()[0]


def play_row(row):
    if place(f"pl.{row}.turn"):
        playlist_step(row)
        return
    page = max(1, number(place("pl.page")))
    before = (page - 1) * PLAYLIST_ROWS - (page > 1)
    start_playlist(playlist_files(), bool(place("pl.music")), before + number(row))


def playlist_play(row=""):
    """A row of the page, or the whole playlist from its start."""
    once(lambda: play_row(row) if row else start_playlist(playlist_files(), bool(place("pl.music"))))


def playlist_shuffle(_=""):
    start_playlist(playlist_files(), bool(place("pl.music")), shuffled=True)


def playlist_row_focus(row, arrow=""):
    count = number(place("pl.count"))
    if not count:
        xbmc.executebuiltin("SetFocus(1305)")
        return
    xbmc.executebuiltin(f"SetFocus(1350,{max(0, min(row, count - 1))},absolute)")
    if arrow:
        xbmc.executebuiltin(f"SetFocus({arrow})")


def playlist_displayed():
    return [tuple(place(f"pl.{at}.{field}") for field in ("file", "name", "subtitle")) for at in range(min(PLAYLIST_ROWS, number(place("pl.count"))))]


def playlist_matches_rows(path, entries):
    target = playlist_target(path)
    count = number(place("pl.count"))
    if target is None or count != len(entries) or count > PLAYLIST_ROWS:
        return False
    for entry, (shown, *_) in zip(entries, playlist_displayed()):
        raw = entry.rsplit("\n", 1)[-1]
        if raw == shown:
            continue
        if shown.startswith("special://"):  # what Kodi makes of a relative line
            shown = xbmcvfs.translatePath(shown)
        if not shown or "://" in raw or "://" in shown:
            return False
        expected = os.path.normcase(os.path.normpath(playlists.whole(str(target.parent), raw)))
        if expected != os.path.normcase(os.path.normpath(shown)):
            return False
    return True


def playlist_reload_edit(entries, row=None, arrow=""):
    global PLAYLIST_EDIT
    path = place("pl.file")
    PLAYLIST_EDIT = None
    stamp, count = playlist_read_rows()
    ready = playlist_wait_rows(stamp, count)
    current = playlist_entries(path)
    if ready and entries is not None and current == entries and path == place("pl.file") and playlist_matches_rows(path, entries):
        PLAYLIST_EDIT = (path, tuple(entries))
    if row is not None and path == place("pl.file"):
        playlist_row_focus(row, arrow if PLAYLIST_EDIT else "")
    return PLAYLIST_EDIT is not None


def dots_sheet_closed():
    """Edit and Delete are chosen in the sheet behind the dots. Their question and the way back are for the page below it."""
    wait_for("!Window.IsVisible(1142)", 40)


def playlist_edit(how=""):
    global PLAYLIST_EDIT
    if place("pl.edit"):
        PLAYLIST_EDIT = None
        put("pl.edit", "")
        target = 1303 if how == "back" else 1301
        wait_for(f"Control.IsVisible({target}0)")  # the group of the button: Kodi asks only for its own visibility
        xbmc.executebuiltin(f"SetFocus({target})")
    else:
        dots_sheet_closed()
        path = place("pl.file")
        target = playlist_target(path)
        if target is None:
            playlist_notice(place("pl.name"), xbmc.getLocalizedString(40005))
            return
        if not xbmcgui.Dialog().yesno(xbmc.getLocalizedString(586), str(target)):
            return
        entries = playlist_entries(path)
        if entries is None:
            playlist_notice(place("pl.name"), xbmc.getLocalizedString(40005))
            return
        before = playlist_displayed()
        if not playlist_reload_edit(entries):
            playlist_notice(place("pl.name"), xbmc.getLocalizedString(329))
            return
        if playlist_displayed() != before:
            playlist_notice(place("pl.name"), playlist_text("changed"))
        put("pl.edit", "1")
        wait_for("Control.IsVisible(1305)")
        xbmc.executebuiltin("SetFocus(1305)")


def playlist_lines(row=0):
    """The lines of the open .m3u, only while they are the rows that show: a line Kodi could not read would shift every index."""
    if not place("pl.edit"):
        return []
    path = place("pl.file")
    entries = playlist_entries(path)
    if entries is None:
        playlist_reload_edit(entries, row)
        playlist_notice(place("pl.name"), xbmc.getLocalizedString(40005))
        return []
    if PLAYLIST_EDIT != (path, tuple(entries)) or not playlist_matches_rows(path, entries):
        refreshed = playlist_reload_edit(entries, row)
        playlist_notice(place("pl.name"), playlist_text("changed") if refreshed else xbmc.getLocalizedString(329))
        return []
    return entries


def playlist_changed(entries, row, arrow, previous):
    if not playlist_store(place("pl.file"), entries, previous):
        current = playlist_entries(place("pl.file"))
        refreshed = current != previous and playlist_reload_edit(current, row)
        playlist_notice(place("pl.name"), playlist_text("changed") if refreshed else xbmc.getLocalizedString(329))
        return False
    if playlist_reload_edit(entries, row, arrow):
        return True
    playlist_notice(place("pl.name"), xbmc.getLocalizedString(329))
    return False


def playlist_remove(at):
    row = number(at) - 1
    entries = playlist_lines(row)
    if not 0 <= row < len(entries):
        return
    if playlist_changed(playlists.removed(entries, row), row, "1351" if len(entries) > 1 else "", entries):
        playlist_notice(place("pl.name"), playlist_text("removed"))


def playlist_move(at, step):
    row, by = number(at) - 1, int(step)
    entries = playlist_lines(row)
    to = row + by
    if not 0 <= row < len(entries) or not 0 <= to < len(entries):
        return
    arrow = ("1353" if to < len(entries) - 1 else "1352") if by > 0 else ("1352" if to > 0 else "1353")
    playlist_changed(playlists.moved(entries, row, by), to, arrow, entries)


def playlist_delete_file(path, name):
    target = playlist_target(path)
    if target is None:
        playlist_notice(name, xbmc.getLocalizedString(40005))
        return False
    message = f"{playlist_text('message').format(name)}\n{target}"
    if not xbmcgui.Dialog().yesno(playlist_text("confirm"), message, yeslabel=playlist_text("delete")):
        return False
    if playlist_target(path) != target or not xbmcvfs.delete(str(target)):
        playlist_notice(name, menu.texts(kodi.spoken())["delete_failed"])
        return False
    playlist_notice(name, playlist_text("deleted"))
    return True


def playlist_delete(_=""):
    dots_sheet_closed()
    if not playlist_delete_file(place("pl.file"), place("pl.name")):
        return
    put("pl.edit", "")
    music_files = bool(place("pl.music"))
    playlists_tab("music" if music_files else "")
    put("return", "")
    xbmc.executebuiltin("Action(Back)")
    if music_files:
        if wait_for("Window.IsActive(10502)"):
            xbmc.executebuiltin("SetFocus(76,0,absolute)" if number(place("plist.count")) else "SetFocus(512)")
    elif wait_for("Window.IsActive(1140)"):
        xbmc.executebuiltin("SetFocus(75,0,absolute)" if number(place("plist.count")) else "SetFocus(302)")


def playlist_card_menu():
    at = number(xbmc.getInfoLabel("Container(75).CurrentItem")) - 1
    name, file, smart = place(f"plist.{at}.name"), place(f"plist.{at}.file"), bool(place(f"plist.{at}.smart"))
    if not name:
        return
    say = playlists.texts(kodi.spoken())
    picked = xbmcgui.Dialog().contextmenu([say["play"], say["shuffle"], *([] if smart else [say["delete"]])])
    path = PLAYLIST_FOLDER + file
    if picked in (0, 1):
        files = [item.get("file") for item in playlist_items(path) if item.get("file")]
        start_playlist(files, False, shuffled=picked == 1)
    elif picked == 2 and playlist_delete_file(path, name):
        playlists_tab()
        xbmc.executebuiltin("SetFocus(75,0,absolute)" if number(place("plist.count")) else "SetFocus(302)")


def playlist_row_menu():
    at = number(xbmc.getInfoLabel("Container(1350).CurrentItem")) - 1
    kind, ident = place(f"pl.{at}.kind"), place(f"pl.{at}.ident")
    if kind and ident:
        menu_command("", kind, ident)


# lists, as properties for the static lists of the skin or as addresses of Kodi's own (README, The script add-on)

CAST, GENRES = 30, 40


def put_rows(name, rows, limit, fields, write):
    """The twin of kodi.write_rows for a page, whose words may come too late: `write` ends it then. It clears every place without rows."""
    for at in range(limit):
        row = rows[at] if at < len(rows) else {}
        for field in fields:
            write(f"{name}.{at}.{field}", row.get(field))


def describe_cast(item, put):
    cast = [{"name": one["name"], "role": one.get("role"), "thumb": one.get("thumbnail")} for one in item.get("cast", [])]
    put_rows("cast", cast, CAST, ("name", "role", "thumb"), put)


def describe_similar(item, kind, put):
    """Chosen among the titles that can be seen. All others count for the names, by which Kodi finds the chosen ones."""
    of, (state, selections) = {"movie": "movies", "tvshow": "shows"}[kind], library_list.now()
    seen = library.ids(kodi.call, of, libraries.visible_of(of, state), state, selections)
    if seen == set():
        return
    compared = ["title", "year", "genre", "file"]
    method, key, wanted, field = {"movie": ("GetMovies", "movies", [*compared, "director", "set"], "filename"), "tvshow": ("GetTVShows", "tvshows", compared, "title")}[kind]
    everything = kodi.call(f"VideoLibrary.{method}", {"properties": wanted}).get(key, [])
    others = everything if seen is None else [one for one in everything if one[f"{kind}id"] in seen]

    def named(one):
        return (file_name(one["file"]), file_folder(one["file"])) if kind == "movie" else (one["title"], one["file"])

    put("p.similar", library.exactly(key, field, [named(one) for one in titles.similar(item, others, f"{kind}id")], [named(one) for one in everything]))


def genres(_=""):
    name = current_library()
    tiles = library.genre_tiles(library.items(kodi.call, name, ["genre", "art"], *library_list.now()))
    kodi.write_rows("genre", [{"name": one["label"], "colour": "C7" + one["colour"][2:], "thumb": one["picture"]} for one in tiles[:GENRES]], profile_marks.ROWS["genre"])
    put("genre.library", name)


# the search

ROW_WIDTH, ROW_LINES = 1044, 2
SEARCH_LOCK = threading.Lock()
SEARCH_CACHE = None, b"", {}
SEARCH_INDEX, SEARCH_DETAILS = {}, {}
SEARCH_SETTLE_MS, SEARCH_POLL_MS = 300, 50
SEARCH_TIMER = "Skin.TimerIsRunning(lm_search)"
NAMES_LOCK = threading.Lock()
NAMES_PAUSE_S, NAMES_VIDEO_PAUSE_S, NAMES_SHOW_PAUSE_S = 0.1, 2, 0.5
BUILD_NAMES = "NotifyAll(script.lexmedia,music_names)"
ON_A_RESULT = "ControlGroup(5100).HasFocus"
# What a shown row asks for: (method, its number, key of the answer, fields of the line).
DETAILS = {"movies": ("VideoLibrary.GetMovieDetails", "movieid", "moviedetails", ["title", "year", "mpaa", "runtime", "ratings", "plot", "art", "playcount", "resume"]),
           "shows": ("VideoLibrary.GetTVShowDetails", "tvshowid", "tvshowdetails", ["title", "year", "mpaa", "ratings", "plot", "art", "playcount", "episode", "watchedepisodes"]),
           "episodes": ("VideoLibrary.GetEpisodeDetails", "episodeid", "episodedetails", ["title", "showtitle", "season", "episode", "plot", "art", "playcount", "resume", "runtime"]),
           "artists": ("AudioLibrary.GetArtistDetails", "artistid", "artistdetails", ["thumbnail"]),
           "albums": ("AudioLibrary.GetAlbumDetails", "albumid", "albumdetails", ["title", "artist", "thumbnail"]),
           "songs": ("AudioLibrary.GetSongDetails", "songid", "songdetails", ["title", "artist", "album", "thumbnail"])}
SEARCH_KINDS = {"movie": "movies", "tvshow": "shows", "episode": "episodes"}
TITLES_TOLD, NAMES_AT_ONCE = set(), 100  # SQLite takes a rule of no more than a thousand parts
TITLES_BY_ONE = 200  # with more of a kind, all of it is read
# The field of a song that Kodi compares with the text while there is no names file.
MUSIC = {"artists": "artist", "albums": "album", "songs": "title"}


def typed_text():
    return xbmc.getInfoLabel("Control.GetLabel(2).index(1)")


def search_open():
    return xbmc.getCondVisibility(f"Window.IsActive({SEARCH})")


def search_covered():
    return xbmc.getCondVisibility("System.HasVisibleModalDialog")


def search_active():
    return search_open() and not search_covered()


def title_told(told):
    """Kodi names the title that has changed, not what of it: a watched mark looks like a new name. A scan names every title, and its end asks for all of them."""
    title = told.get("item", told)
    if title.get("type") in SEARCH_KINDS and title.get("id") and not told.get("transaction"):
        TITLES_TOLD.add((SEARCH_KINDS[title["type"]], title["id"]))


def take_told(kind):
    taken = {(of, number) for of, number in [*TITLES_TOLD] if of == kind}
    TITLES_TOLD.difference_update(taken)
    return {number for _, number in taken}


def read_told(state, selections):
    """The titles that Kodi has named since are read again for the index, each with the library it is in now, and no others."""
    for kind in SEARCH_KINDS.values():
        revision, items = SEARCH_INDEX.get(kind, (None, []))
        numbers = take_told(kind) if revision == (ITEMS_REVISION, state, selections) else set()
        if not numbers:
            continue
        if len(numbers) > TITLES_BY_ONE:
            fresh = holding(kind, state, selections)
        else:
            method, field, key, _ = DETAILS[kind]
            answers = kodi.call_each(method, [{field: number, "properties": ["title"]} for number in numbers])
            names = [answer[key]["title"] for answer in answers if key in answer]
            named = [{"field": "title", "operator": "is", "value": names[start:start + NAMES_AT_ONCE]} for start in range(0, len(names), NAMES_AT_ONCE)]
            now = {item[field]: item for rule in named for item in holding(kind, state, selections, rule) if item[field] in numbers}
            fresh = [now.pop(item[field], None) if item[field] in numbers else item for item in items]
            fresh = [*filter(None, fresh), *now.values()]
        if fresh == items:
            continue
        SEARCH_INDEX[kind] = revision, fresh
        if kind == "shows" and places_of(fresh) != places_of(items):
            SEARCH_INDEX.pop("episodes", None)  # they come and go with their show
        put("q.renamed", "1")  # while a result has the focus the rows stay, until the field or a chip has it


def places_of(shows):
    return {(show["tvshowid"], show["lexmedia_library"]) for show in shows}


def holding(kind, state, selections, *rules):
    """What the visible libraries hold of a kind, by the fields to match and group by. rules: as Kodi's filters take them."""
    if kind == "stations":
        return kodi.call("PVR.GetChannels", {"properties": ["thumbnail"], "channelgroupid": "allradio"}).get("channels", [])
    if kind == "episodes":
        every_show = libraries.any_of(libraries.visible_of("shows", state), state, selections) == {}
        shows = None if every_show else {item["tvshowid"] for item in indexed("shows", state, selections)}
        asked = {"properties": ["title", "tvshowid"], **({"filter": category_paths.group("and", rules)} if rules else {})}
        return library.scoped_episodes(kodi.call, asked, library.cut(kodi.call, state, selections), shows)
    return library.placed(kodi.call, kind, ["title", "originaltitle", "cast"], state, selections, *rules)


def indexed(kind, state, selections):
    """What the visible libraries hold of a kind. Asked once while the search is open and neither an item nor a library comes or goes."""
    revision = ITEMS_REVISION, state, selections
    if SEARCH_INDEX.get(kind, (None, []))[0] != revision:
        take_told(kind)
        SEARCH_INDEX[kind] = revision, holding(kind, state, selections)
    return SEARCH_INDEX[kind][1]


def music_scope():
    from . import area_music
    return area_music.music_scope()


def names_file():
    return Path(xbmcvfs.translatePath(DATA)) / music_names.FILE


def unhurried(blocks):
    """The blocks with a pause before each. They wait while a video plays and end when Kodi does. The window reads q.building: a search
    that finds nothing goes on turning while the names file is really being written."""
    monitor = xbmc.Monitor()
    while not monitor.waitForAbort(NAMES_VIDEO_PAUSE_S if (playing := xbmc.getCondVisibility("Player.HasVideo")) else NAMES_PAUSE_S):
        put("q.building", "" if playing else "1")
        if playing:
            continue
        try:
            yield next(blocks)
        except StopIteration:
            return


def build_names(_=""):
    """Writes the names file when it is not the one of the library as it is now, and shows what the open search finds there."""
    if not NAMES_LOCK.acquire(blocking=False):
        return
    try:
        try:
            write_names()
        finally:
            NAMES_LOCK.release()
        show_names()
    finally:
        put("q.building", "")


def write_names():
    """Whether the names file has been written now."""
    try:
        scope = music_scope()
        stamp = music_names.stamp(kodi.call, scope)
        if not stamp or stamp == music_names.usable(names_file(), scope):
            return False
        return music_names.build(names_file(), stamp, unhurried(tag_music.song_blocks(kodi.call, music_names.FIELDS)), scope)
    except OSError:
        xbmc.log("script.lexmedia: the names of the music library cannot be written", xbmc.LOGWARNING)
        return False


def show_names():
    """Runs the search until its results come from the new names file: it holds them back under a dialog, where the typed text reads as
    empty, and while one has the focus. Other text is searched in the file anyway."""
    monitor = xbmc.Monitor()
    while search_open() and (typed_text() == place("q.done") or search_covered()):
        find()
        if SEARCH_CACHE[1] == usable_names(search_key("")) or monitor.waitForAbort(NAMES_SHOW_PAUSE_S):
            return


def music_found(kind, query, scope):
    """The numbers of what Kodi's own filter finds: songs, and the artists and albums of songs, so each of them has one that the music lists show."""
    asked = search.music_question(MUSIC[kind], query, music_names.FIELDS, category_paths.scope_rule(scope))
    songs = kodi.call("AudioLibrary.GetSongs", asked).get("songs", [])
    names = {}
    for _, song in tag_music.shown_songs(songs, *scope):
        for number, name in tag_music.song_groups(song, kind):
            names.setdefault(number, name)
    return [number for number, _ in search.best(query, names.items(), lambda named: named[1:])]


def music_results(query, names):
    """The music that matches, from the names file with the first line `names`, or filtered by Kodi without one. None when the text has
    changed meanwhile."""
    stopped = lambda: typed_text().strip() != query or not search_active()
    if names and search.simplified(query):
        try:
            return music_names.find(names_file(), query, stopped)
        except (OSError, ValueError, KeyError):
            xbmc.log("script.lexmedia: the names of the music library cannot be read", xbmc.LOGWARNING)
            with contextlib.suppress(OSError):
                names_file().unlink()
            xbmc.executebuiltin(BUILD_NAMES)
    scope, found = music_scope(), {}
    for kind in MUSIC:
        if stopped():
            return None
        found[kind] = music_found(kind, query, scope)
    return found


def search_key(query):
    """What the results of a query depend on, but for the names file."""
    state, selections = library_list.now()
    return query, state, selections, music_scope() if "music" in libraries.visible(state) else ""


def usable_names(key):
    """The first line of the names file for the music folders of a search key, nothing without such a file."""
    return music_names.usable(names_file(), key[-1])


def up_to_date(raw):
    """Whether the results on screen are those of this text. When only the names file is another one they stay while a result has the
    focus, or OK could open another item than the one seen."""
    key, names, _ = SEARCH_CACHE
    return (raw == place("q.done") and key == search_key(raw.strip())
            and (names == usable_names(key) or xbmc.getCondVisibility(ON_A_RESULT)))


def found_for(query, names=b""):
    """What matches by kind, None when the text has changed meanwhile. Kodi's database tells letters apart by case and accent, so names are
    compared here."""
    state, selections = library_list.now()
    visible = libraries.visible(state)
    episodes, stations, heard = [], [], {kind: [] for kind in MUSIC}
    films, shows = indexed("movies", state, selections), indexed("shows", state, selections)
    if libraries.visible_of("shows", state):
        places = {show["tvshowid"]: show["lexmedia_library"] for show in shows}
        episodes = [{**item, "lexmedia_library": places.get(item["tvshowid"], "shows")}
                    for item in search.best(query, indexed("episodes", state, selections), lambda item: (item["title"],))[:search.ROWS]]
    if "music" in visible:
        heard = music_results(query, names)
        if heard is None:
            return None
    if "radio" in visible:
        stations = indexed("stations", state, selections)
    return {"movies": search.best(query, films, lambda item: (item["title"], item.get("originaltitle"))),
            "shows": search.best(query, shows, lambda item: (item["title"], item.get("originaltitle"))),
            "episodes": episodes,
            **{kind: [{DETAILS[kind][1]: number} for number in numbers] for kind, numbers in heard.items()},
            "people": search.people(query, [*films, *shows]), "stations": search.best(query, stations, lambda item: (item["label"],))}


def described(kind, item):
    """A shown item with the fields of its line, asked once while the search is open. None when the library no longer has it."""
    if kind not in DETAILS:
        return item
    method, field, key, properties = DETAILS[kind]
    shown_as = SEARCH_REVISION, kind, item[field]
    details = SEARCH_DETAILS.get(shown_as)
    if details is None:
        details = kodi.call(method, {field: item[field], "properties": properties}).get(key, {})
        if kind == "albums" and details:
            from . import area_music
            details["thumbnail"] = area_music.album_pictures({item[field]: details["thumbnail"]})[item[field]]
        SEARCH_DETAILS[shown_as] = details
    return {**item, **details} if details else None


def shown_rows(found, only):
    """The chosen chip, none when nothing of its kind is left, and the rows to show. An item the library no longer has leaves the results
    and the index, and the next one takes its place."""
    while True:
        only = only if found.get(only) else ""
        rows = [(kind, first, item, described(kind, item)) for kind, first, item in search.grouped(found, only)]
        gone = [(kind, item) for kind, _, item, details in rows if details is None]
        if not gone:
            return only, [(kind, first, details) for kind, first, _, details in rows]
        for kind, item in gone:
            found[kind].remove(item)
            if kind in SEARCH_INDEX:
                field, (_, items) = DETAILS[kind][1], SEARCH_INDEX[kind]
                items[:] = [other for other in items if other[field] != item[field]]


def result_row(kind, item, say):
    """(label, facts, text, picture, shape, icon, kind for a page, its number or address, where it is)"""
    if kind in ("movies", "shows"):
        place = "movie" if kind == "movies" else "tvshow"
        score, _ = titles.scores(item)
        facts = [titles.rating(item), str(item.get("year") or ""), titles.length(item.get("runtime", 0), say), score]
        return item["title"], facts, item.get("plot", ""), item["art"].get("poster", ""), "poster", "Movie", place, item[f"{place}id"], say[f"lib_{item['lexmedia_library']}"]
    if kind == "episodes":
        art = item["art"]
        number_shown = "" if flag("hide_episode_number") else titles.episode_code(item["season"], item["episode"], kodi.spoken())
        plot = "" if flag("hide_spoilers") and not item.get("playcount") else item.get("plot", "")
        return (item["title"], [item["showtitle"], number_shown], plot, art.get("season.poster") or art.get("tvshow.poster", ""),
                "poster", "Tv", "episode", item["episodeid"], say[f"lib_{item['lexmedia_library']}"])
    if kind == "people":
        return item["name"], [], "", item["thumbnail"], "round", "Person", "person", item["name"], ""
    if kind == "artists":
        return (item["artist"], [], "", item.get("thumbnail", ""), "round", "Mic", "artist",
                tag_music.address("albums", artists=item["artistid"], title=item["artist"]), say["lib_music"])
    if kind == "albums":
        return (item["title"], [], "", item.get("thumbnail", ""), "square", "Album", "album",
                tag_music.address("tracks", albums=item["albumid"], title=item["title"]), music_place(item, say))
    if kind == "songs":
        return item["title"], [], "", item.get("thumbnail", ""), "square", "MusicNote", "song", item["songid"], music_place(item, say)
    return item["label"], [], "", item.get("thumbnail", ""), "square", "Radio", "channel", item["channelid"], say["lib_radio"]


def result_marks(item):
    """(watched, step of the bar), one of them at most, as on the pages of the libraries"""
    played = continue_watching.played(item)
    return "1" if item.get("playcount") and not played else "", str(played)


def music_place(item, say):
    return " • ".join(part for part in (", ".join(item.get("artist", [])), item.get("album", ""), say["lib_music"]) if part)


RESULT = profile_marks.ROWS["r"]


def find(moment=""):
    """The text is searched once it rests. Kodi starts the lm_search timer once and stops it when it sees the text searched, so the
    search goes on until then: text typed after the results came but before the timer stopped is searched too, and so is the text under a
    dialog that closes before the timer has noticed it."""
    global SEARCH_CACHE
    with SEARCH_LOCK:
        if moment == "open":
            SEARCH_INDEX.clear()
            SEARCH_DETAILS.clear()
            if not xbmc.getCondVisibility(ON_A_RESULT):
                SEARCH_CACHE = None, b"", {}
            if "music" in libraries.visible(library_list.now()[0]):
                xbmc.executebuiltin(BUILD_NAMES)
        done = None
        while search_open():
            covered, query, stale = search_covered(), typed_text(), bool(place("q.stale"))
            if covered or query == done and not stale:
                if not xbmc.getCondVisibility(SEARCH_TIMER):
                    break
                xbmc.sleep(SEARCH_POLL_MS)
            else:
                if stale:
                    xbmc.sleep(SEARCH_SETTLE_MS)  # many change one after the other, such as the episodes of a season
                if not stale and up_to_date(query) or show_results(query, reuse=stale) and up_to_date(query):
                    done = query
            if covered or typed_text() == query == done:
                continue
            xbmc.sleep(SEARCH_SETTLE_MS)
            while typed_text() != query and search_active():
                query = typed_text()
                xbmc.sleep(SEARCH_SETTLE_MS)
        if search_active() and place("q.typed") and typed_text() == place("q.done"):
            put("q.typed", "")
            if place("r.0.name"):
                xbmc.executebuiltin("SetFocus(1000)")


def show_results(raw, reuse=False):
    """Whether the results are on screen. They do not count as those of a names file that was dropped or replaced meanwhile."""
    global SEARCH_CACHE
    query = raw.strip()
    key = search_key(query)
    read_told(*key[1:3])
    on_a_result = xbmc.getCondVisibility(ON_A_RESULT)
    if reuse and SEARCH_CACHE[0] == key and (on_a_result or not place("q.renamed")):
        _, names, found = SEARCH_CACHE
    else:
        names = usable_names(key)
        found = found_for(query, names) if query else {}
        names = names if names == usable_names(key) else b""
        if found is None:
            return False
        found = {kind: items[:search.ROWS] for kind, items in found.items()}
    if typed_text() != raw or not search_active():
        return False
    stale = reuse or place("q.stale")
    put("q.stale", "")
    only, shown = shown_rows(found, place("q.only"))
    present = search.present(found)
    say, heads, face, rows = titles.texts(kodi.spoken()), search.texts(kodi.spoken()), wrap.faces()["Regular"], []
    say = {**say, **{f"lib_{name}": libraries.name_of(name, key[1]) for name in key[1]["own"]}}
    for row, (kind, first, item) in enumerate(shown):
        label, facts, text, picture, shape, icon, kind_of_page, ident, where = result_row(kind, item, say)
        lines, _ = wrap.cut(face, text, 12, ROW_WIDTH, ROW_LINES, 1.06)
        left = item.get("episode", 0) - item.get("watchedepisodes", 0) if kind == "shows" and not flag("hide_unwatched_count") else 0
        unseen = (str(left), str(min(3, len(str(left))))) if left > 0 else ("", "")
        values = (label, " • ".join(part for part in facts if part), heads[kind] if first and len(present) > 1 and not only else "", "1" if row == 0 else "", "[CR]".join(lines), shape, icon,
                  where, kind_of_page, str(ident), picture, *unseen, *result_marks(item), item["showtitle"] if kind == "episodes" else label)
        rows.append(dict(zip(RESULT, values)))
    if typed_text() != raw or not search_active() or search_key(query) != key:
        if stale:
            put("q.stale", "1")  # the text may be the old one again, and so are the rows on screen
        return False
    SEARCH_CACHE = key, names, found
    if not on_a_result:
        put("q.renamed", "")
    put("q.only", only)
    put("q.kinds", " ".join(present))
    put("q.many", "1" if len(present) > 1 else "")
    put("q.found", ("some" if present else "none") if query else "")
    kodi.write_rows("r", rows[:search.ROWS], RESULT)
    put("q.done", raw)
    return True


def only(kind=""):
    with SEARCH_LOCK:
        put("q.only", kind)
        show_results(typed_text(), reuse=True)


def result_property(row, name):
    return place(f"r.{row}.{name}")


def result(row):
    kind, ident = result_property(row, "kind"), result_property(row, "ident")
    put("return", "1")
    page = result_property(row, "page")
    if kind in ("movie", "tvshow", "person"):
        open_page(kind, ident, name=page)
    elif kind == "episode":
        if skin_string("episode_details") == "details":
            open_page(kind, ident, name=page)
        else:
            play_title(kind, number(ident), True)
    elif kind == "song":
        from . import area_music
        area_music.remember_source()
        area_music.open_music({"item": {"songid": number(ident)}})
    elif kind in ("artist", "album"):
        xbmc.executebuiltin(f"ActivateWindow(Music,{quoted(ident)},return)")
    elif kind == "channel":
        kodi.call("Player.Open", {"item": {"channelid": number(ident)}})


def clear(_=""):
    """Kodi 21 crashes on setText. Input.SendText posts the change asynchronously."""
    with SEARCH_LOCK:
        xbmc.executebuiltin("SetFocus(2)")
        if wait_for("Control.HasFocus(2)"):
            kodi.call("Input.SendText", {"text": "", "done": False})
            if kodi.wait_for(lambda: not typed_text() or not search_active()):
                show_results("")


PAGES = {"folders": folder_tiles}


def season_card(chip):
    """A season chip got the focus: the episode row stands on the card last left in that season, once its episodes are in."""
    chip = number(chip)
    wanted = number(place(f"season.{chip}.card")) or 1
    season = place(f"season.{chip}.number")
    if not wait_for(f"Integer.IsGreater(Container(860).NumItems,{wanted - 1}) + String.IsEqual(Container(860).ListItem.Season,{season})"):
        return
    if number(xbmc.getInfoLabel("System.CurrentControlID")) == 821 + chip:
        xbmc.executebuiltin(f"SetFocus(860,{wanted - 1},absolute)")
        xbmc.executebuiltin(f"SetFocus({821 + chip})")


POINTER_SETTLES_MS = 100


def season_focus(chip):
    """A season chip got the focus: a key or a finger chooses the season, the pointer only passes. Kodi shows the pointer one picture after its first movement and
    hides it one after a key, so this waits before it looks. A chip that a held key has passed by then is left alone."""
    xbmc.sleep(POINTER_SETTLES_MS)
    if number(xbmc.getInfoLabel("System.CurrentControlID")) != 821 + number(chip) or place("season.at") == chip:
        return
    if xbmc.getCondVisibility("Window.IsVisible(99)") and place("season.at"):  # after "Load more" no season is chosen
        return
    put("season.at", chip)
    put("season", place(f"season.{chip}.number"))
    put("season.of", place("p.id"))
    season_card(chip)


COMMANDS = {"context_ok": context_ok, "season_card": season_card, "season_focus": season_focus, "season_step": season_step, "ok": ok, "episode_ok": episode_ok, "episode_hold": episode_hold, "play_page": play_page, "opened": opened, "page_done": page_done, "page_forget": page_forget, "page_restore": page_restore, "genre": genre, "genres": genres, "sort": sort, "order": order, "filters": filters,
            "shuffle": shuffle, "open": open_page, "person": lambda name, role="": open_page("person", name, role), "back": back, "describe_again": describe_again,
            "play": play, "menu": menu_command, "episode_menu": episode_menu, "watched": watched, "lines": two_lines, "instead": instead, "info": info, "library": open_library, "home_more": home_more, "library_refresh": lambda _="": video_scan.scan(current_library()), "switch_library": switch_library,
            "find": find, "music_names": build_names, "only": only, "result": result, "clear": clear, "tree": show_tree, "tree_ok": tree_ok, "tree_play": tree_play, "grouping": grouping, "library_view": library_view,
            "folder_ok": folder_ok, "folder_up": folder_up, "folder_play": folder_play, "folder_view": folder_view,
            "playlists_tab": playlists_tab, "playlist_open": playlist_open, "playlist_play": playlist_play, "playlist_shuffle": playlist_shuffle,
            "playlist_edit": playlist_edit, "playlist_remove": playlist_remove, "playlist_move": playlist_move, "playlist_delete": playlist_delete,
            "tab": tab, "tab_sync": tab_sync, "filters_back": filters_back, "rail_out": rail_out, "menu_pick": menu_pick, "rate_step": rate_step, "rate_set": rate_set,
            "rate_done": rate_done, "add_target": add_target, "pick": pick, "turn_page": turn_page}
