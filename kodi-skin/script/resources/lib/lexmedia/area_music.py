"""Music, radio, what is playing and the queue."""
import contextlib
import hashlib
import itertools
import json
import os
import random
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import unquote

import xbmc
import xbmcgui
import xbmcvfs

from . import area_library, category_paths, folders, kodi, libraries, library_folders, library_list, music, music_names, playback, profile_files, profile_marks, queue, same_list, startup, tag_music, tree, video_sleep, wrap
from .text import as_json, natural, quoted, raw

PLAYER = 0
QUEUE = 0
BATCH = 250
FIRST_BATCH = 50
# Usually far more than the albums of the row on home have.
NEWEST_SONGS = 1000
# Kodi compares every song with every folder or album of a question, so more of them are looked up in the whole library.
FEW_FOLDERS, FEW_ALBUMS = 20, 100
SORT_CHIPS = {"name": 513, "date": 510}
GRID, ROWS, SHEET, SHEET_LIST, QUEUE_LIST = 50, 51, 1152, 50, 50
QUEUE_ROWS, QUEUE_RESTS_S = 9, 1.5  # the rows that show beside the cover; after so long without a new song the queue counts as whole
ROWS_AT_ONCE = 20
DOTS = range(5311, 5321)
WAIT_STEPS, WAIT_STEP_MS = 60, 50
DIALOG_STEP_S = 0.25  # Kodi answers between two pictures, and steady questions a few pictures apart make it draw ever fewer
NEXT_SCAN = "lm.music.scan.next"  # the chosen folders and the place of the next one, while they are scanned one after the other
SCAN_RUNS = threading.Event()  # or a clean, as Kodi tells the service; its conditions stay what they were while it draws nothing
SCAN_ASKED = threading.Event()  # and Kodi has not told of its start
NEXT_FOLDER = threading.Lock()
PUT_AWAY_STEPS = 2400  # of kodi.wait_for: 60 s
LOADS, LOADS_BEGIN_S, LOADS_STEPS = threading.Lock(), 0.5, 600  # Kodi has begun to load the open list by then, and has 15 s for it
READING_WAITS = 100  # of three seconds each
DATA = "special://profile/addon_data/script.lexmedia/"
BLURS = 40
PLAY_STEPS = 200
STATION_STEPS = 40
NEAR = 20  # so many songs behind the playing one keep their order when a song goes in before them: the viewer may have moved them there
LOOKUP_STEPS = 2400  # a minute; Kodi itself gives an add-on all the time it takes
ADDRESSES = 5  # as many as Kodi follows when an add-on names an address of an add-on
MARK = "script.lexmedia.queue"  # the sender of the helper's own words among those of Kodi
NEXT, HELD, GOES = "plays_next", "held", "goes"  # what a song in Kodi's queue carries, see next_ones, put_mixed and remove_row
TAB, PLAY, LISTEN = 512, 601, 604
ALL_TRACKS = tag_music.address("tracks")
COVER_FOLDERS = "NotifyAll(script.lexmedia,folder_covers)"
COVERING = threading.Lock()
RADIO_GROUPS = "pvr://channels/radio/"
FAVOURITES_TEXT = 1036  # Kodi's word for favourites
VISUAL, VISUAL_TYPE, VISUAL_CONTROL = "musicplayer.visualisation", "xbmc.player.musicviz", 7000
RADIO_SORTS = {"name": (46, 551), "number": (47, 549), "played": (41, 568)}
SESSION_LOCK, ECHOES_LOCK = threading.RLock(), threading.Lock()
SESSION = {"stamp": None, "kept": None}  # the kept queue as it was read from this state of its file
# due: the music queue has waited, so its song goes on when it starts. cleared: it was emptied since a song last played. clears: how often it was
# emptied. echoes: how many of these Kodi has yet to tell of. coming: the kept queue is on its way into Kodi's. late: the files that were added
# to the end of the queue since the last list began to go into it. filling: `clears` as it was when that list began, None once it is whole.
# told: how many songs Kodi has told of since the queue was last emptied. ended: these numbers of the queues that others emptied since the last list
# began. asked, heard: the numbers of the last marks of `heard_all`. changed: what Kodi has told of since the queue was last kept, CHANGED, or EMPTIED
# by others, 0 for nothing. words: how often it told of a change. loading: how often the kept queue goes into Kodi's without Kodi having told of all of it.
# adding: a part of a list goes to the end of a queue in which nothing was added, so Shuffle need not wait for it. mixed: when the helper last turned Shuffle on.
WAITING = {"due": False, "cleared": False, "clears": 0, "echoes": 0, "coming": False, "late": [], "filling": None, "told": 0, "ended": [], "asked": 0, "heard": 0, "changed": 0, "words": 0, "loading": 0, "adding": False, "mixed": 0}
CHANGED, EMPTIED = 1, 2


def say():
    return music.texts(kodi.spoken())


def label(name):
    return xbmc.getInfoLabel(name)


def tell(**properties):
    for name, value in properties.items():
        kodi.home().setProperty("lm." + name.replace("_", "."), value)


def wait_for(ready):
    monitor = xbmc.Monitor()
    for _ in range(WAIT_STEPS):
        if ready():
            return True
        if monitor.waitForAbort(WAIT_STEP_MS / 1000):
            return False
    return False


def give_focus(control):
    """Asked again until it has it: Kodi 22 drops the request while a list is still at work."""
    def there():
        if kodi.menu_walks() or label("System.CurrentControlID") == str(control):
            return True
        xbmc.executebuiltin(f"SetFocus({control})")
        return False
    wait_for(there)


def data_file(name):
    return Path(xbmcvfs.translatePath(DATA)) / name


def read_json(name):
    try:
        return json.loads(data_file(name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_json(name, value):
    profile_files.replace_contents(data_file(name), as_json(json.dumps(value, ensure_ascii=False)))


def music_sources():
    return kodi.call("Files.GetSources", {"media": "music"}).get("sources", [])


def music_roots(sources=None):
    chosen = label("Skin.String(music_root)")
    return library_folders.selected("music") or music.source_roots(chosen, music_sources() if sources is None and not chosen else sources)


def music_scope():
    """The music folders and the sources left out of them in Manage Libraries."""
    sources = music_sources()
    return category_paths.scope(music_roots(sources), [source.get("file", "") for source in sources])


def station_roots():
    selected = library_folders.selected("radio")
    if selected:
        return selected
    chosen = label("Skin.String(station_songs)")
    return music.roots_of(chosen, () if chosen else music_roots())


def native_folder_tile(folder, entry=None, subtitle=""):
    entry = entry or {}
    return {"label": music.path_title(folder), "path": music.slash(folder), "cover": entry_cover(entry), "subtitle": subtitle, "changed": entry.get("lastmodified", "")}


def entry_cover(entry):
    return (entry.get("art") or {}).get("thumb") or entry.get("thumbnail") or ""


def native_root_tiles(roots):
    rows = []
    for root in roots:
        if not music.local_roots((root,)):
            rows.append(native_folder_tile(root))
            continue
        parent = os.path.normpath(root)
        inner, tracks = [], []
        for entry in native_music_files(music.slash(root), ["art", "thumbnail", "lastmodified"]):
            path = entry.get("file", "").rstrip("/\\")
            if (not path or os.path.dirname(path) != parent or path != os.path.normpath(path)
                    or os.path.basename(path).startswith(".")):
                continue
            if entry.get("filetype") == "directory":
                inner.append(native_folder_tile(path, entry))
            elif entry.get("filetype") == "file" and music.is_audio(path):
                tracks.append(entry)
        if tracks:
            newest = max(track.get("lastmodified", "") for track in tracks)
            rows.append(native_folder_tile(root, {**tracks[0], "lastmodified": newest}, "" if inner else music.counted(len(tracks), say(), "tracks")))
        elif not inner:
            rows.append(native_folder_tile(root))
        rows.extend(inner)
    return sorted(rows, key=lambda row: row["label"].casefold())


def folder_covers(places):
    """{address of a folder: `whole`, the cover of its only album, or its `quarters`}, from Kodi's library. One question for all songs takes Kodi as long as one
    for each of three folders. What it does not know stays out."""
    monitor = xbmc.Monitor()
    blocks = itertools.takewhile(lambda _: not monitor.abortRequested(), tag_music.song_blocks(kodi.call, ["file", "albumid"]))
    songs = (song for answer in blocks for song in answer.get("songs", []))
    below = folders.albums_below(places, ((path, song["albumid"]) for path, song in tag_music.shown_songs(songs, *music_scope())))
    if not any(below.values()):
        return {}
    pictures = {album["albumid"]: album["thumbnail"] for album in kodi.call("AudioLibrary.GetAlbums", {"properties": ["thumbnail"]}).get("albums", [])}
    blank = {}
    for albums in below.values():
        bare = [album for album in albums if not pictures.get(album)]
        blank.update(dict.fromkeys(bare[:max(0, folders.QUARTERS - len(albums) + len(bare))], ""))
    pictures.update(album_pictures(blank))
    return {place: {"whole": pictures[albums[0]]} if len(albums) == 1 and pictures.get(albums[0]) else {"quarters": folders.album_quarters(albums, pictures)}
            for place, albums in below.items() if albums}


def known_covers():
    return json.loads(kodi.home().getProperty("lm.folders.covers") or "{}")


def covers_stamp():
    """What the covers depend on: the library, the music folders, and which of the folders have no picture. Nothing when Kodi does not tell."""
    stamp = music_names.stamp(kodi.call, music_scope()).decode()
    return stamp and stamp + kodi.home().getProperty("lm.folders.blank")


def with_covers(tiles):
    """The tiles with the covers found last. The list never waits for new ones: a large library takes a TV box seconds."""
    kodi.home().setProperty("lm.folders.blank", json.dumps(sorted(tile["path"] for tile in tiles if not tile["cover"])))
    xbmc.executebuiltin(COVER_FOLDERS)
    found = known_covers()
    return [{**tile, **found.get(tile["path"], {})} for tile in tiles]


def cover_folders(_=""):
    """Looks for the covers again when what they depend on has changed, and loads the list on screen once more if that gave others."""
    if same_list.scan_runs():  # the library changes with every album, and Kodi loads the list again at the end
        return
    home, monitor = kodi.home(), xbmc.Monitor()  # Kodi tells of its end only the monitors there are at that moment
    with COVERING:
        stamp = covers_stamp()
        if not stamp or stamp == home.getProperty("lm.folders.stamp"):
            return
        places = json.loads(home.getProperty("lm.folders.blank") or "[]")
        before, found = known_covers(), folder_covers(places) if places else {}
        if monitor.abortRequested():
            return
        home.setProperty("lm.folders.covers", json.dumps(found))
        home.setProperty("lm.folders.stamp", stamp)
    if found != before and not same_list.scan_runs():
        reload_folders(monitor)


def reload_folders(monitor):
    """Loads the list of folders again once nothing lies over it, unless the viewer has left it. Kodi loads a list behind a modal dialog of its own."""
    def covered():
        return xbmc.getCondVisibility("System.HasActiveModalDialog")
    while wait_for(lambda: covered() or folders_shown()):
        if not covered() and folders_shown():
            xbmc.executebuiltin("Container.Refresh")
            return
        if monitor.waitForAbort(WAIT_STEP_MS / 1000):
            return


def folders_shown():
    path = label("Container.FolderPath")
    return path.startswith(music.ALBUMS) and tag_music.options(path).get("group") not in tag_music.GROUPS and xbmc.getCondVisibility("Window.IsActive(music)")


def album_card(tile, order, density, face):
    item = xbmcgui.ListItem(tile["label"], tile["subtitle"], path=tile["path"])
    item.setArt({"thumb": tile["cover"], "icon": "lexmedia/clear.png"})
    item.setProperty("subtitle", tile["subtitle"])
    lines = wrap.cut(face, tile["label"], 14, music.CARD_WIDTHS[density], music.TITLE_LINES[density], 1.015)[0]
    item.setProperty("title", "[CR]".join(lines))
    item.setProperty("two", "true" if len(lines) > 1 else "")
    item.setProperty("order", order)
    item.setProperty("whole", tile.get("whole", ""))
    for number, quarter in enumerate(tile.get("quarters", ()), 1):
        item.setProperty(f"q{number}", quarter)
    if tile.get("tag_path"):
        item.setProperty("tag_path", tile["tag_path"])
    elif tile.get("more"):
        item.setProperty("more", "true")
        item.setProperty("back", tile["back"])
    else:
        item.setProperty("lm_folder", "1")
    return tile["path"], item, True


def network_source(path):
    """A source Kodi opens over the network: the only tile whose folder can fail to open."""
    shared = path.startswith("\\\\") or "://" in path and not path.startswith("plugin://")
    return path if shared else ""


def warn_unreachable():
    """OK on a network source left its address in lm.opening. Kodi lists the albums again when that folder could not be opened;
    the Music window still shows the album list then, unlike Back from a folder that did open."""
    home = kodi.home()
    if not home.getProperty("lm.opening"):
        return
    home.clearProperty("lm.opening")
    if label("Container.FolderPath").startswith(music.ALBUMS):
        say_unreachable()


def say_unreachable():
    xbmcgui.Dialog().notification(label("$LOCALIZE[257]"), label("$LOCALIZE[15301]"), xbmcgui.NOTIFICATION_ERROR, 5000)


def albums_page(options):
    if options.get("group") in tag_music.GROUPS:
        return tagged_grid(options)
    warn_unreachable()
    rows, density, face = [], int(label("Skin.String(density)") or 1), wrap.faces()["Regular"]
    order = options.get("sort") or label("Skin.String(music_sort)")
    tiles = with_covers(music.arranged(native_root_tiles(music_roots()), *music.sort_of(order)))
    for tile in tiles:
        rows.append(album_card(tile, order, density, face))
    if xbmc.getCondVisibility("Skin.HasSetting(music_tree)"):
        hand_over(tiles)
    return rows


GROUP_LABELS = {"folders": 31227, "artists": 133, "albums": 31258, "tracks": 31259, "genres": 31223}


def group_name(group):
    return label(f"$LOCALIZE[{GROUP_LABELS[group]}]")


def library_albums(songs=None):
    """Kodi's albums by number: those named as the albums of the songs, or all when there are many or no songs are given."""
    names = {song.get("album", "") for song in songs or ()}
    if songs is not None and not names:
        return {}
    asked = {"filter": {"or": [{"field": "album", "operator": "is", "value": name} for name in sorted(names)]}} if 0 < len(names) <= FEW_ALBUMS else {}
    albums = kodi.call("AudioLibrary.GetAlbums", {"properties": tag_music.ALBUM_FIELDS, **asked}).get("albums", [])
    return tag_music.album_index(albums, kodi.call("AudioLibrary.GetAlbums", {"properties": ["artist"], **asked}).get("albums", []))


def tagged_songs(options, pictures=True, **asked):
    """The songs of a grouping. Without `pictures` a song has its album's picture only: asking every song for its own takes seconds."""
    for group, field in (("albums", "albumid"), ("artists", "artistid"), ("genres", "genreid")):
        if options.get(group, "").isdigit():
            asked["filter"] = {field: int(options[group])}
            break
    songs = [song for answer in tag_music.song_blocks(kodi.call, tag_music.fields(options, pictures), **asked) for song in answer.get("songs", [])]
    songs = tag_music.selected(tag_music.scoped_songs(songs, *music_scope()), options)
    return tag_music.with_albums(songs, library_albums(songs))


def own_pictures(songids):
    found = kodi.call_each("AudioLibrary.GetSongDetails", [{"songid": songid, "properties": ["thumbnail"]} for songid in songids])
    return {songid: answer.get("songdetails", {}).get("thumbnail", "") for songid, answer in zip(songids, found)}


def other_pictures(songids):
    """The pictures of many songs in parts: only theirs when they are a small part of the library, else those of all songs, a block at a
    time. Kodi finds a song's picture faster when its album is asked too."""
    if len(songids) <= (tag_music.library_size(kodi.call) or 0) * tag_music.SINGLE_SHARE:
        yield own_pictures(songids)
        return
    for answer in tag_music.song_blocks(kodi.call, ["albumid", "thumbnail"]):
        yield {song["songid"]: song["thumbnail"] for song in answer.get("songs", []) if song.get("thumbnail")}


def covers(groups):
    return tag_music.covers(groups, own_pictures, other_pictures)


def artist_pictures(artists):
    """Kodi's own picture of each artist, or the cover of an album of theirs, or that of an album they have a song on, or that of one of two
    songs. Kodi has none for many artists of music files. Asking for the songs of one artist takes as long as reading the numbers of thousands
    of songs. Only for a list that `library_rule` allows, so the rule for the folders holds for albums too."""
    found = {artist["artistid"]: artist["thumbnail"] for artist in artists}
    missing = {number for number, picture in found.items() if not picture}
    if not missing:
        return found
    rule = category_paths.scope_rule(music_scope())
    asked = {"filter": rule} if rule else {}
    albums = {album["albumid"]: album for album in kodi.call("AudioLibrary.GetAlbums", {"properties": ["artistid", "thumbnail"], **asked}).get("albums", [])}
    for album in albums.values():
        for number in missing.intersection(album["artistid"]):
            found[number] = found[number] or album["thumbnail"]
    songs = {number: [] for number in missing if not found[number]}
    if songs:
        for answer in tag_music.song_blocks(kodi.call, ["artistid", "albumid"], **asked):
            for song in answer.get("songs", []):
                for number in songs.keys() & song["artistid"]:
                    songs[number].append({"songid": song["songid"], "thumbnail": albums.get(song["albumid"], {}).get("thumbnail", "")})
        found.update(zip(songs, tag_music.covers(list(songs.values()), own_pictures, lambda songids: ())))
    return found


def song_pictures(filters):
    """The first picture among the songs of each of these, a page of songs at most."""
    asked = [{"properties": ["thumbnail"], "filter": one, "limits": {"start": 0, "end": tag_music.PAGE}} for one in filters]
    answers = kodi.call_each("AudioLibrary.GetSongs", asked) if asked else []
    return [next((song["thumbnail"] for song in answer.get("songs", []) if song["thumbnail"]), "") for answer in answers]


def album_pictures(albums):
    """The picture of each album by its number, the same in every list, on its page and in the search: Kodi's own, else that of its first song in the
    library that has one, whoever sings it. One short question for each album without its own."""
    blank = [number for number, picture in albums.items() if not picture]
    return {**albums, **dict(zip(blank, song_pictures([{"albumid": number} for number in blank])))}


def pages_shown():
    """The page of each list that is past its first, by list. The address of a list stays the same on every page, so the Back key works on
    all of them as on the first and finds the page again from an artist or album opened there."""
    return json.loads(kodi.home().getProperty("lm.music.pages") or "{}")


def to_first_page(options):
    """Whether the list was past its first page."""
    pages = pages_shown()
    later = pages.pop(tag_music.list_key(options), 1) > 1
    tell(music_pages=json.dumps(pages))
    return later


def page_shown(options):
    """A list opened anew starts at its first page; coming back from a list opened there and loading it again keep the page."""
    before = tag_music.options(label("Container.FolderPath"))
    if before != options and not tag_music.opened_from(before, options):
        to_first_page(options)
    return pages_shown().get(tag_music.list_key(options), 1)


def turn(options):
    """OK or a click on "Load more" or "Back". Both are folders, so Kodi never queues them as songs. This one cannot be opened: Kodi goes back
    to the list on screen and loads it again, now at the other page, without a new step in its history. After "Load more" it would select
    "Back"; the skin's timer lm_music_turned puts the focus on the first new entry below it. A script must not ask for the entries
    meanwhile: Kodi 21.3 crashes when it is asked for a list it is just filling."""
    shown, before = tag_music.options(label("Container.FolderPath")), int(options["before"])
    if shown.get("group") not in tag_music.GROUPS:
        return
    view = GRID if label("Container.FolderPath").startswith(music.ALBUMS) else ROWS
    forward = int(label(f"Container({view}).ListItemAbsolute({first_music_item(view)}).Property(back)") or 1) < before
    pages = {**pages_shown(), tag_music.list_key(shown): before if forward else before - 1}
    tell(music_pages=json.dumps(pages), music_turned=str(before) if forward else "")


def turns(page, more, make):
    """The rows around a page: "Back" over it and "Load more" under it, made by `make` from (text, address, page shown or nothing)."""
    return ([make(say()["back"], tag_music.turn_address(page), str(page))] if page > 1 else [],
            [make(say()["load_more"], tag_music.turn_address(page + 1), "")] if more else [])


def library_rule(group):
    """The filter with which Kodi lists what `tagged_songs` would keep of the whole library, None when it cannot. A song has one path. An
    artist or album has those of all its songs and may pass each part of a rule with another one, so two sources left out are too many, and
    for an artist one beside a role such as the composer. Kodi takes "_" and "%" in a folder's name for any character."""
    scope = music_scope()
    left_out = scope[1]
    if group != "tracks" and len(left_out) > 1 or any(set("%_") & set(root) for root in category_paths.selected_inside(scope)):
        return None
    hidden = kodi.call("AudioLibrary.GetSongs", {"properties": [], "filter": tag_music.hidden_rule(scope), "limits": {"start": 0, "end": 1}})
    if hidden.get("limits", {}).get("total") != 0:
        return None
    rules = [category_paths.scope_rule(scope)]
    if group == "artists":
        roles = {role["roleid"]: role["label"] for role in kodi.call("AudioLibrary.GetRoles", {}).get("roles", [])}
        if tag_music.ARTIST_ROLE not in roles or left_out and len(roles) > 1:
            return None
        rules += [{"field": "role", "operator": "is", "value": roles[tag_music.ARTIST_ROLE]}, {"field": "artist", "operator": "isnot", "value": tag_music.NO_ARTIST}]
    return category_paths.group("and", [rule for rule in rules if rule])


def library_question(options):
    """How to ask Kodi for a list of the whole library in the chosen order: the method, its name for the rows, and the parameters. None for
    another list, and for artists by date: Kodi has no date for those of a media server."""
    group = options["group"]
    field, descending = music.sort_of(label("Skin.String(music_sort)"))
    if group not in tag_music.KODI_LISTS or any(kind in options for kind in tag_music.FILTERS) or (group, field) == ("artists", "date"):
        return None
    rule = library_rule(group)
    if rule is None:
        return None
    method, name = tag_music.KODI_LISTS[group]
    asked = {"sort": {"method": "dateadded" if field == "date" else name, "order": "descending" if descending else "ascending"}, **({"filter": rule} if rule else {})}
    if group == "artists":
        asked["albumartistsonly"] = False
    return method, "songs" if group == "tracks" else group, asked


def library_page(options, *properties):
    """One page of such a list, asked once for each set of properties: the rows of each answer, the page, whether more follow, and the size of
    the list. A list that has become shorter shows its last page."""
    question = library_question(options)
    if question is None:
        return None
    method, name, asked = question

    def answer(page, fields):
        return kodi.call(method, {"properties": fields, "limits": {"start": (page - 1) * tag_music.PAGE, "end": page * tag_music.PAGE}, **asked})

    page = page_shown(options)
    first = answer(page, properties[0])
    total = first.get("limits", {}).get("total")
    if total is None:
        return None
    last = max(1, -(-total // tag_music.PAGE))
    if page > last:
        page, first = last, answer(last, properties[0])
    answers = [first, *(answer(page, fields) for fields in properties[1:])]
    return [found.get(name, []) for found in answers], page, page < last, total


def genre_cards(options):
    """The cards of a page of all genres, with one short question for each genre. None with a source left out: Kodi finds the songs of a genre by
    its number only when nothing else is asked, and by its name no faster than all songs can be read."""
    if any(kind in options for kind in tag_music.FILTERS) or library_rule("tracks") != {}:
        return None
    genres = kodi.call("AudioLibrary.GetGenres", {}).get("genres", [])
    newest = {"properties": ["dateadded", "thumbnail"], "sort": {"method": "dateadded", "order": "descending"}, "limits": {"start": 0, "end": 1}}
    answers = kodi.call_each("AudioLibrary.GetSongs", [{**newest, "filter": {"genreid": genre["genreid"]}} for genre in genres])
    found = [(genre, answer["songs"][0], answer["limits"]["total"]) for genre, answer in zip(genres, answers) if genre["label"] and answer.get("songs")]
    found.sort(key=lambda row: row[0]["label"].casefold())
    field, descending = music.sort_of(label("Skin.String(music_sort)"))
    if field == "date":
        found.sort(key=lambda row: row[1]["dateadded"])
    if descending:
        found.reverse()
    shown, page, more = tag_music.paged(found, page_shown(options))
    blank = [genre["genreid"] for genre, song, _ in shown if not song["thumbnail"]]
    others, words = dict(zip(blank, song_pictures([{"genreid": number} for number in blank]))), say()
    return [(tag_music.address("tracks", genres=genre["genreid"], title=genre["label"]), genre["label"], music.counted(total, words, "tracks"),
             song["thumbnail"] or others[genre["genreid"]]) for genre, song, total in shown], page, more


def artist_cards(options):
    found = library_page(options, ["thumbnail"])
    if found is None:
        return None
    (artists,), page, more, _ = found
    pictures = artist_pictures(artists)
    return [(tag_music.address("albums", artists=artist["artistid"], title=artist["label"]), artist["label"], "", pictures[artist["artistid"]]) for artist in artists], page, more


def album_cards(options):
    found = library_page(options, tag_music.ALBUM_FIELDS, ["artist"])
    if found is None:
        return None
    answers, page, more, _ = found
    albums = tag_music.album_index(*answers)
    pictures = album_pictures({number: album["thumbnail"] for number, album in albums.items()})
    return [(tag_music.address("tracks", albums=number, title=album["label"]), album["label"], ", ".join(album["artist"]), pictures[number])
            for number, album in albums.items()], page, more


# The cards of a page of the whole library as Kodi gives them: (address, name, subtitle, picture), the page, and whether more follow.
LIBRARY_CARDS = {"artists": artist_cards, "albums": album_cards, "genres": genre_cards}


def card_songs(options):
    """The songs behind a list of cards. For the whole library Kodi leaves out the other sources itself, and only what the cards need is read."""
    rule = None if any(kind in options for kind in tag_music.FILTERS) else library_rule("tracks")
    if rule is None:
        return tagged_songs(options, pictures=False)
    asked = {"filter": rule} if rule else {}
    songs = [song for answer in tag_music.song_blocks(kodi.call, tag_music.CARD_FIELDS[options["group"]], **asked) for song in answer.get("songs", [])]
    return tag_music.with_albums(songs, library_albums()) if songs else []


def grouped_cards(options):
    """The cards of any other list, in the same form. All its songs are grouped and sorted first, so counts and order are those of the whole list."""
    group, songs, words = options["group"], card_songs(options), say()
    entries = tag_music.entries(songs, group)
    field, descending = music.sort_of(label("Skin.String(music_sort)"))
    if field == "date":
        entries.sort(key=lambda row: tag_music.newest_date(row[2]))
    if descending:
        entries.reverse()
    cards = []
    filters = {kind: options[kind] for kind in tag_music.FILTERS if kind in options}
    if group == "albums" and "artists" in filters and songs:
        cards.append((tag_music.address("tracks", **filters, title=options.get("title", "")), group_name("tracks"), music.counted(len(songs), words, "tracks"), None, songs))
    subtitles = {"artists": lambda tracks: "", "albums": lambda tracks: ", ".join(tracks[0].get("albumartist", [])), "genres": lambda tracks: music.counted(len(tracks), words, "tracks")}
    for key, name, tracks in entries:
        cards.append((tag_music.address("albums" if group == "artists" else "tracks", **{**filters, group: key}, title=name), name, subtitles[group](tracks), key, tracks))
    shown, page, more = tag_music.paged(cards, page_shown(options))
    own = {}
    if group == "artists":
        artists = kodi.call("AudioLibrary.GetArtists", {"properties": ["thumbnail"], "albumartistsonly": False}).get("artists", [])
        own = {artist["artistid"]: artist["thumbnail"] for artist in artists if artist["thumbnail"]}
    elif group == "albums":
        own = album_pictures({key: tracks[0]["thumbnail"] for *_, key, tracks in shown if key})
    others = iter(covers([tracks for *_, key, tracks in shown if key not in own]))
    return [(path, name, subtitle, own[key] if key in own else next(others)) for path, name, subtitle, key, _ in shown], page, more


def tagged_grid(options):
    order, density, face = label("Skin.String(music_sort)"), int(label("Skin.String(density)") or 1), wrap.faces()["Regular"]
    shown, page, more = LIBRARY_CARDS[options["group"]](options) or grouped_cards(options)
    rows = [album_card({"label": name, "subtitle": subtitle, "path": path, "tag_path": path, "cover": cover}, order, density, face) for path, name, subtitle, cover in shown]
    back, onward = turns(page, more, lambda text, path, back: album_card({"label": text, "subtitle": "", "path": path, "cover": "", "more": True, "back": back},
                                                                         order, density, face))
    return back + rows + onward


def sorted_tagged(options):
    return tag_music.sorted_tracks(tagged_songs(options, pictures=False), label("Skin.String(music_sort)"), "albums" in options)


def turn_row(text, path, back):
    item = xbmcgui.ListItem(text, path=path)
    item.setProperty("more", "true")
    item.setProperty("back", back)
    return path, item, True


def library_tracks(options):
    """The songs of a page of all tracks, the page, whether more follow, and what the head says of the list: its length only when one page
    holds it all."""
    found = library_page(options, tag_music.SONG_FIELDS)
    if found is None:
        return None
    (songs,), page, more, total = found
    facts = {"total": str(total)} if page > 1 or more else songs_facts(songs)
    return tag_music.with_albums(songs, library_albums(songs)), page, more, facts


def songs_facts(songs):
    return {"total": str(len(songs)), "seconds": str(sum(song.get("duration", 0) for song in songs))}


def listed_tracks(options):
    """The same of any other list of tracks, with the picture of an album."""
    songs = sorted_tagged(options)
    shown, page, more = tag_music.paged(songs, page_shown(options))
    own = own_pictures([song["songid"] for song in shown])
    facts = songs_facts(songs)
    if "albums" in options and songs:
        (facts["cover"],) = album_pictures({songs[0]["albumid"]: songs[0]["thumbnail"]}).values()
    return [{**song, "thumbnail": own.get(song["songid"]) or song.get("thumbnail", "")} for song in shown], page, more, facts


def tagged_tracks(options):
    shown, page, more, facts = library_tracks(options) or listed_tracks(options)
    rows = []
    for song in shown:
        item = xbmcgui.ListItem(song.get("title", ""), path=song["file"])
        info = item.getMusicInfoTag()
        info.setDbId(song["songid"], "song")
        info.setTitle(song.get("title", ""))
        info.setArtist(", ".join(song.get("artist", [])))
        info.setAlbumArtist(", ".join(song.get("albumartist", [])))
        info.setAlbum(song.get("album", ""))
        info.setGenres(song.get("genre", []))
        info.setTrack(song.get("track", 0))
        info.setDisc(song.get("disc", 0))
        info.setDuration(song.get("duration", 0))
        info.setYear(song.get("year", 0))
        item.setArt({"thumb": song["thumbnail"]})
        item.setProperty("IsPlayable", "true")
        rows.append((song["file"], item, False))
    for name, value in facts.items() if rows else ():
        rows[0][1].setProperty(name, value)
    back, onward = turns(page, more, turn_row)
    return back + rows + onward


def newest_albums(count, scope):
    """The albums of the row on home. Kodi's newest songs usually tell them. When these are too few, such as with a large source left out or
    many songs of one date, all songs are read a block at a time and only the albums' dates are kept."""
    answer = kodi.call("AudioLibrary.GetSongs", {"properties": tag_music.DATE_FIELDS, "sort": {"method": "dateadded", "order": "descending"},
                                                 "limits": {"start": 0, "end": NEWEST_SONGS}})
    songs, limits = answer.get("songs", []), answer.get("limits", {})
    dates = tag_music.album_dates(songs, scope)
    albums = tag_music.newest_albums(dates, count)
    if limits.get("end", 0) >= limits.get("total", 0) or len(albums) >= count and dates[albums[-1]] > songs[-1]["dateadded"]:
        return albums
    dates = {}
    for answer in tag_music.song_blocks(kodi.call, tag_music.DATE_FIELDS):
        for album, date in tag_music.album_dates(answer.get("songs", []), scope).items():
            dates[album] = max(date, dates.get(album, ""))
    return tag_music.newest_albums(dates, count)


def newest(count):
    """The cards of the row on home."""
    scope = music_scope()
    albums = newest_albums(count, scope)
    if not albums:
        return []
    songs = [song for albumid, _ in albums
             for song in kodi.call("AudioLibrary.GetSongs", {"properties": tag_music.DATE_FIELDS, "filter": {"albumid": albumid}}).get("songs", [])]
    entries = tag_music.entries(tag_music.with_albums(tag_music.scoped_songs(songs, *scope), library_albums(songs)), "albums")
    entries.sort(key=lambda row: tag_music.newest_date(row[2]), reverse=True)
    shown = entries[:count]
    pictures = album_pictures({key: tracks[0]["thumbnail"] for key, _, tracks in shown})
    return [{"label": name, "subtitle": ", ".join(tracks[0].get("albumartist", [])), "thumb": pictures[key], "dbid": key,
             "path": tag_music.address("tracks", albums=key, title=name)}
            for key, name, tracks in shown]


def station_list(options):
    """The page of a station without recordings has no rows; its header comes from `page`."""
    return []


def channel(name):
    found = kodi.call("PVR.GetChannels", {"channelgroupid": "allradio", "properties": ["thumbnail", "broadcastnow"]}).get("channels", [])
    return next((entry for entry in found if entry["label"] == name), {})


def start_page(path, title, station=""):
    """The head of a page that opens has its title at once; what is read from the rows follows."""
    tell(page_path=path, page_title=title, page_station=station, page_facts="", page_artist="", page_cover="", page_covers="", page_text="", page_songs="", page_q1="", page_q2="", page_q3="", page_q4="")


def folder_picture(folder):
    """The one on the tile of the open folder: Kodi finds it by the names in its settings, else the tile tries folder.jpg."""
    return label("Container.Art(thumb)") or kept_picture(folder)


def kept_picture(folder):
    picture = music.slash(folder) + "folder.jpg"
    return picture if xbmcvfs.exists(picture) else ""


def page_album():
    """Whether the songs of the page are one album, and whether each of them has its number there."""
    names, numbered = set(), True
    for at, *_ in audio_rows("Album", "TrackNumber"):
        names.add(label(f"{at}.Album"))
        numbered = numbered and bool(label(f"{at}.TrackNumber"))
        if len(names) > 1 or "" in names:
            return False, False
    return bool(names), numbered


def rows_read(path):
    """Kodi reads the tags of a folder under its progress window, a minute or more on a slow disk; until then the list is empty or has the rows
    of the page before, and it is filled a moment after the window has closed."""
    def reading():
        return xbmc.getCondVisibility("Window.IsVisible(progressdialog)")

    for _ in range(READING_WAITS):
        was_reading = reading()
        if wait_for(lambda: label("Container.FolderPath") != path or not reading() and label(f"Container({ROWS}).NumItems") not in ("", "0")):
            return
        if not was_reading and not reading():
            return


def page(value=""):
    """Only the start of the timer lm_page calls this, and Kodi looks at its timers twice a second. Stopped here, it can start again for a
    folder that is opened before the next look."""
    write_head()
    xbmc.executebuiltin("Skin.TimerStop(lm_page)")


def focus_head(path, control):
    """The timer has given the focus for the folder it saw. Another one may have been opened before the helper was asked."""
    if kodi.home().getProperty("lm.page.asked") != path and not kodi.menu_walks():
        xbmc.executebuiltin(f"SetFocus({control})")


def write_head():
    """What the head of a folder's page says."""
    path, words = label("Container.FolderPath"), say()
    if not path:
        return
    if path.startswith(tag_music.SONGS):
        options = tag_music.options(path)
        start_page(path, options.get("title") or group_name("tracks"))
        focus_head(path, TAB if path == ALL_TRACKS else PLAY)
        wait_for(lambda: label("Container.FolderPath") != path or label(f"Container({ROWS}).NumItems") not in ("", "0"))
        if label("Container.FolderPath") != path:
            return
        start = music_rows().start
        start += bool(label(f"Container({ROWS}).ListItemAbsolute({start}).Property(back)"))
        first = f"Container({ROWS}).ListItemAbsolute({start})"
        artist = label(f"{first}.Artist") if "albums" in options else ""
        cover = label(f"{first}.Property(cover)")
        seconds = int(label(f"{first}.Property(seconds)") or 0)
        total = label(f"{first}.Property(total)")
        clock = f"{seconds // 3600}:{seconds // 60 % 60:02}:{seconds % 60:02}" if seconds else "" if total else label("Container.TotalTime")
        facts = music.facts("", int(total or label(f"Container({ROWS}).NumItems") or 0), clock, words)
        tell(page_artist=artist, page_facts=facts, page_cover=cover, left_music=path)
        return
    opened = kodi.home().getProperty("lm.station.open")
    station = music.station_of(path, station_overrides(), station_roots()) if path == opened or path.startswith(music.STATION) else ""
    grid = not station and folder_grid()
    if grid:
        give_focus(GRID)
    if label("Container.FolderPath") != path:
        return
    start_page(path, station or music.path_title(path), station)
    tell(**{f"left_{'radio' if station else 'music'}": path})
    if grid:
        return
    focus_head(path, LISTEN if station else PLAY)
    entry = channel(station) if station else {}
    native_page = not path.startswith("plugin://")
    if native_page:
        rows_read(path)
        if label("Container.FolderPath") != path:
            return
    one_album, numbered = page_album() if native_page else (False, False)
    if label("Container.FolderPath") != path:
        return
    tell(page_covers="" if numbered else "1")
    native = listed_songs() if native_page else []
    native_folders = native_page and any(xbmc.getCondVisibility(f"Container({ROWS}).ListItemAbsolute({row}).IsFolder")
                                         for row in music_rows())
    artists = {song["artist"] for song in native}
    artist = "" if station else (artists.pop() if len(artists) == 1 else "")
    cover = entry.get("thumbnail") or (folder_picture(path) if native_page else "")
    if station and not cover:
        cover = next((song["cover"] for song in native if song["cover"]), "")
    if label("Container.FolderPath") != path:
        return
    tell(page_artist=artist, page_cover=cover,
         page_songs="1" if station and (native or native_folders) else "",
         page_text=entry.get("broadcastnow", {}).get("plot", "") if station else "")
    if station and not native and not native_folders:
        give_focus(LISTEN)
        return
    first = f"Container({ROWS}).ListItemAbsolute({first_music_item(ROWS)})"
    tell(page_facts=music.facts(label(f"{first}.Year") if one_album and not station else "", len(native), label("Container.TotalTime"), words))
    if one_album and not cover:
        wait_for(lambda: label("Container.FolderPath") != path or label(f"{first}.Art(thumb)"))  # Kodi reads the covers after the list is there
        cover = next(filter(None, (label(f"{at}.Art(thumb)") for at, *_ in audio_rows("Art(thumb)"))), "")
        if label("Container.FolderPath") == path:
            tell(page_cover=cover)
    elif native_page and not station and not cover:
        hold = xbmc.getCondVisibility("Library.IsScanningMusic") or covers_stamp() == kodi.home().getProperty("lm.folders.stamp")
        known = known_covers() if hold else {}
        found = known.get(path) or folder_covers([path]).get(path, {})
        if label("Container.FolderPath") == path:
            tell(page_cover=found.get("whole", ""), **{f"page_q{number}": quarter for number, quarter in enumerate(found.get("quarters", ()), 1)})


def restore(owner=""):
    """Music or Radio picked from another destination shows the folder or the station page it was left on, its head written anew."""
    path = kodi.home().getProperty(f"lm.left.{owner}")
    tell(page_path="", music_files="")
    if owner == "radio":
        mark_station(music.station_of(path, station_overrides(), station_roots()), path)
    chain = music.folder_chain(path, music_roots()) if owner == "music" and path and not path.startswith("plugin://") else []
    if not chain:
        kodi.open_window(f"ActivateWindow(Music,{quoted(path)},return)")
        return
    kodi.open_window(f'ActivateWindow(Music,"{music.ALBUMS}",return)')
    shown = music.ALBUMS
    for folder in chain:
        if not wait_for(lambda: xbmc.getCondVisibility("Window.IsActive(music)") and label("Container.FolderPath").rstrip("/") in (shown.rstrip("/"), path.rstrip("/"))):
            return
        if label("Container.FolderPath").rstrip("/") == path.rstrip("/"):  # Kodi has come back to it by itself
            return
        xbmc.executebuiltin(f"Container.Update({quoted(folder)})")
        shown = folder
    wait_for(lambda: label("Container.FolderPath").rstrip("/") == shown.rstrip("/"))


def remember_source(title="", folder="", song=""):
    """What the playing screen names as the source of the queue: for the songs inside `folder`, or as long as `song`, the first of the list,
    is in the queue. Without lm.now.path the screen asks for the source again, also for a song it has already named."""
    home = kodi.home()
    home.setProperty("lm.now.from", title)
    home.setProperty("lm.now.from.folder", folder)
    home.setProperty("lm.now.from.song", song)
    home.clearProperty("lm.now.path")


def remember_page(song=""):
    """The page on screen as the source. Right after a folder opened, the title kept is still that of the page before."""
    path, home = label("Container.FolderPath"), kodi.home()
    if path.startswith("plugin://"):
        remember_source(home.getProperty("lm.page.title"), song=song)
    else:
        remember_source(home.getProperty("lm.page.title") if home.getProperty("lm.page.path") == path else music.path_title(path), path)


def queue_size():
    """With everything that was just added or removed. Kodi's label may still tell the length before that."""
    return kodi.call("Playlist.GetProperties", {"playlistid": QUEUE, "properties": ["size"]}).get("size", 0)


def queue_up(files, shuffled=False, source="", first=0, song_ids=None, folder=""):
    """The first songs play while the rest is added. Something else that was played meanwhile keeps its queue. With `song_ids` only the first
    of the files is needed, and those whose number is 0. `source` names the songs inside `folder`, else the queue as long as its first song is in it."""
    if not files:
        return
    items = queue_items(files) if song_ids is None else [{"songid": song_id} if song_id else {"file": files[at]} for at, song_id in enumerate(song_ids)]
    first = random.randrange(len(items)) if shuffled else first
    with SESSION_LOCK:
        if xbmc.getCondVisibility("Player.HasAudio"):
            kodi.call("Player.Stop", {"playerid": PLAYER})
        clear_queue()
        clears, WAITING["ended"] = WAITING["clears"], []
        place, added = queue.begun(into_queue, queue_size, items, first, FIRST_BATCH)
        if source:
            remember_source(source, folder, song="" if folder else files[0])
        else:
            remember_page(files[0])
        kodi.call("Player.Open", {"item": {"playlistid": QUEUE, "position": place}, "options": {"shuffled": False, **playback.shuffle_options(xbmc.getCondVisibility("Skin.HasSetting(shuffle_from_start)"))}})
        length = queue_size()
        late, WAITING["filling"] = [], clears
        WAITING["late"] = late
    if shuffled:
        with SESSION_LOCK:
            if WAITING["clears"] == clears:
                mix()
    for start in range(added, len(items), BATCH):
        time.sleep(.005)  # Python before 3.13 gives a lock at once to the thread that has just let it go, and a press would wait for the whole list
        with SESSION_LOCK:
            size = queue_size()
            if size != length:  # maybe another queue: Kodi tells of an emptied one only a moment later
                heard_all()
            if WAITING["clears"] != clears:
                return
            to_move = mixed() and next_ones(place_now(), 2)
            WAITING["adding"] = not (to_move or late)
            try:
                length = add_part(items[start:start + BATCH], clears, size, late)
            finally:
                WAITING["adding"] = False
            if to_move:
                stand_next()
    if WAITING["filling"] == clears:
        WAITING["filling"] = None
    keep("queue")


def into_queue(items, position=None):
    """At this place, or at the end. JSON-RPC takes no name that is not UTF-8, so such songs go in as Kodi's Python can."""
    for odd, part in itertools.groupby(items, lambda item: raw(item.get("file", "")) != item.get("file", "")):
        part = list(part)
        if odd:
            put(part, position)
        else:
            request = {"playlistid": QUEUE, "item": part}
            kodi.call(*(("Playlist.Add", request) if position is None else ("Playlist.Insert", {**request, "position": position})))
        if position is not None:
            position += len(part)


def place_before(late, size):
    """Where the next part of a list goes: before the songs that were added to its end meanwhile, None for the end of the queue. When one of them
    plays, or is the next to play while Kodi looks for the part, the rest follows them: Kodi loses the place of the song that plays when a part goes
    in before it. In a shuffled queue there is no end, and Kodi loses the order from before the shuffle when songs go into its middle."""
    if not late or xbmc.getCondVisibility("Playlist.IsRandom(music)"):
        return None
    behind = queue.behind([file for file, _ in queue_songs(max(0, size - len(late)), size)], late)
    if not behind or (waiting_place(size) if queue_waits() else current_place()) >= size - behind - 1:
        late.clear()
        return None
    return size - behind


def add_part(items, clears, size, late=()):
    """Adds to a queue of this size, and tells the new size. Kodi looks for the songs of a call before it adds them. When another queue is there by
    then, they stand in that one and go away again. The songs look the same whether they came before or after it, so what Kodi tells decides. Until it
    tells, nothing is removed: a song too many is better than one of the other music gone. Kodi does not tell of a queue without songs that it empties.
    Then songs of others are a start when music plays, and else a phone has only queued them."""
    place = place_before(late, size)
    into_queue(items, place)
    now = queue_size()
    if now != size + len(items) or WAITING["clears"] != clears:  # Kodi leaves out a local file that is gone, or has not told of another queue yet
        items = [item for item in items if "songid" in item or "://" in item["file"] or xbmcvfs.exists(item["file"])]
    if now == size + len(items) and WAITING["clears"] == clears:
        return now

    started = not size and now > len(items) and kodi.wait_for(lambda: WAITING["clears"] != clears or music_plays(), STATION_STEPS)
    if not heard_all() or not started and not WAITING["ended"]:
        return now
    songs = queue_songs()
    if heard_all() and queue.outlived(WAITING["ended"], size, len(items)) and queue_songs()[:len(songs)] == songs:  # not yet another one
        if place is not None and not xbmc.getCondVisibility("Playlist.IsRandom(music)"):
            songs = songs[:place + len(items)]
        kodi.call_each("Playlist.Remove", [{"playlistid": QUEUE, "position": place} for place in queue.taken_back(songs, items)])
    return now


def end_filling():
    """The list that still goes into the queue stops here. It waits for nothing: `add_part` takes back what comes later."""
    WAITING["clears"] += 1


def open_music(request):
    """Player.Open for other music than the queue. Kodi reads a whole folder before it answers, and the list goes on when that does not open."""
    if kodi.call("Player.Open", request) == "OK":
        end_filling()


def library_songs(files, properties):
    """(path, song) for each song of these files that the library has."""
    if not files or not xbmc.getCondVisibility("Library.HasContent(music)"):
        return
    wanted, places = {os.path.normpath(file) for file in files}, tag_music.folders_of(files)
    asked = {"filter": {"field": "path", "operator": "is", "value": sorted(places)}} if len(places) <= FEW_FOLDERS else {}
    for answer in tag_music.song_blocks(kodi.call, properties, **asked):
        for song in answer.get("songs", []):
            path = os.path.normpath(song["file"])
            if path in wanted:
                yield path, song


def queue_items(files, numbers=()):
    """`numbers`: the songs' own in the library as they were kept, 0 without one. They tell the songs of one cue sheet apart, as long as the library still has them there."""
    # Kodi adds both a library song and a raw item for an indexed file through Playlist.Add.
    songs = [(path, song["songid"]) for path, song in library_songs(files, ["file"])]
    by_path, known, items = dict(songs), set(songs), []
    for file, number in itertools.zip_longest(files, numbers[:len(files)], fillvalue=0):
        path = os.path.normpath(file)
        number = number if (path, number) in known else by_path.get(path)
        items.append({"songid": number} if number else {"file": file})
    return items


def first_music_item(container):
    return int(label(f"Container({container}).ListItemAbsolute(0).Label") == "..")


def music_rows():
    """Kodi excludes the optional parent from NumItems but includes it in absolute positions."""
    first = first_music_item(ROWS)
    rows = int(label(f"Container({ROWS}).NumItems") or 0)
    return range(first, first + rows)


def audio_rows(*fields):
    """fields: what the caller asks of each row. Kodi is told of some rows at a time, not once for every label."""
    tagged = label("Container.FolderPath").startswith(tag_music.SONGS)
    rows = music_rows()
    for row in rows:
        at = f"Container({ROWS}).ListItemAbsolute({row})"
        if (row - rows.start) % ROWS_AT_ONCE == 0:
            kodi.name_labels(f"Container({ROWS}).ListItemAbsolute({one}).{field}" for one in rows[row - rows.start:][:ROWS_AT_ONCE] for field in ("FileNameAndPath", *(["DBID"] if tagged else []), *fields))
        file = label(f"{at}.FileNameAndPath")
        if tagged:
            dbid = label(f"{at}.DBID")
            if file and dbid.isdigit() and int(dbid) > 0:
                yield at, file, int(dbid)
        elif music.is_audio(file):
            yield at, file, None


def listed_songs():
    """The tracks of the page as they stand in it, with the tags the list has read; Kodi would put a folder's files in an order of its own."""
    return [{"file": file, "title": label(f"{at}.Title"), "artist": label(f"{at}.Artist"), "album": label(f"{at}.Album"), "cover": label(f"{at}.Art(thumb)"), **({"songid": dbid} if dbid else {})} for at, file, dbid in audio_rows("Title", "Artist", "Album", "Art(thumb)")]


def shows_part():
    """A tag list with "Back" at its start or "Load more" at its end."""
    rows = music_rows()
    return label("Container.FolderPath").startswith(tag_music.SONGS) and len(rows) > 0 and any(
        label(f"Container({ROWS}).ListItemAbsolute({row}).Property(more)") for row in (rows[0], rows[-1]))


def page_songs():
    """The songs of the page's menu: all of a tag list that shows only a page of them, else the rows as they stand."""
    path = label("Container.FolderPath")
    if shows_part() or path.startswith(music.ALBUMS):
        return [{**song, "artist": ", ".join(song.get("artist", [])), "cover": song.get("thumbnail", "")} for song in every_track({**tag_music.options(path), "group": "tracks"})]
    return listed_songs()


def every_track(options):
    """All songs of a list of tracks in the order of its rows."""
    question = library_question(options)
    if question is None:
        return sorted_tagged(options)
    asked = question[2]
    songs = [song for answer in tag_music.song_blocks(kodi.call, tag_music.fields(options, pictures=False), **asked) for song in answer.get("songs", [])]
    return tag_music.with_albums(songs, library_albums(songs))


def listed():
    return [file for _, file, _ in audio_rows()]


def folder_grid():
    return xbmc.getCondVisibility("Control.IsVisible(50) + Container.HasFolders") and not label("Container.FolderPath").startswith("plugin://")


def play_directory(shuffled):
    options = {"shuffled": shuffled}
    if shuffled:
        options.update(playback.shuffle_options(xbmc.getCondVisibility("Skin.HasSetting(shuffle_from_start)")))
    open_music({"item": {"directory": label("Container.FolderPath"), "recursive": True, "media": "music"}, "options": options})


def play(how=""):
    """The folder on screen, in its order or shuffled: the queue is the page's list in page order, the shuffle mode of the queue does the mixing."""
    if folder_grid():
        remember_page()
        play_directory(how == "shuffled")
        return
    if how != "shuffled":
        play_first()
        return
    path = label("Container.FolderPath")
    if path.startswith((tag_music.SONGS, music.ALBUMS)):
        tagged_selection(shuffled=True)
        return
    files = listed()
    if files:
        queue_up(files, shuffled=True)
        return
    remember_page()
    play_directory(True)


def play_first():
    """As if OK was pressed on the first track: Kodi then queues the rows with the tags it has already read, and the queue opens at once."""
    if label("Container.FolderPath").startswith((tag_music.SONGS, music.ALBUMS)):
        tagged_selection()
        return
    row = next((row for row in music_rows() if not xbmc.getCondVisibility(f"Container({ROWS}).ListItemAbsolute({row}).IsFolder")), None)
    if row is None:
        play_directory(False)
        return
    press_row(row, label("System.CurrentControlID"))


def press_row(row, button):
    """OK on a row of the page, and the focus goes back to `button`. While an add-on looks up the address of its song a dialog would get the focus
    instead of the page, and one address may lead to the next."""
    kodi.call("Player.SetShuffle", {"playerid": PLAYER, "shuffle": False})
    remember_page()
    tell(starting="1")
    xbmc.executebuiltin(f"SetFocus({ROWS},{row},absolute)")
    end_filling()
    kodi.run("Action(Select)", LOOKUP_STEPS)
    for _ in range(ADDRESSES):
        if not kodi.wait_for(lambda: not dialog_seen(), LOOKUP_STEPS):
            break
        give_focus(button)
        if not dialog_seen():
            break
    kodi.home().clearProperty("lm.starting")


def play_all(value=""):
    """Every song in the current grouping in a random order."""
    path = label("Container.FolderPath")
    options = tag_music.options(path)
    numbers = None if any(kind in options for kind in tag_music.FILTERS) else library_numbers({"group": "tracks"})
    if numbers:
        queue_up([song_file(numbers[0])], shuffled=True, source=say()["music"], song_ids=numbers)
        return
    songs = tagged_songs(options if options.get("group") in tag_music.GROUPS else {"group": "tracks"}, pictures=False)
    queue_up([song["file"] for song in songs], shuffled=True, source=say()["music"], song_ids=[song["songid"] for song in songs])


def play_folder(how, slot):
    position = int(label(f"Container({ROWS}).Position") or 0)
    row = f"Container({ROWS}).ListItemNoWrap({int(slot) - position})"
    title = label(f"{row}.Label")
    if not title or title == ".." or not xbmc.getCondVisibility(f"{row}.IsFolder"):
        return
    path = label(f"{row}.FileNameAndPath")
    if not path:
        return
    folder = music.folder_of(path)
    if folder:
        play_whole_folder(title, folder, how)


def play_whole_folder(title, folder, how):
    remember_source(title, folder)
    open_music({"item": {"directory": folder, "recursive": True, "media": "music"}, "options": {"shuffled": how == "shuffled"}})


# the tree of the folders: its first level is the list of tiles, one more folder is read when it is opened

TREE_ROWS, TREE_TOP = 55, ""
TREE_BUTTONS = 5600  # Play of the row in slot n is 5600+n, its Shuffle 5610+n
TREE_CONTROLS = {str(TREE_ROWS), *map(str, range(TREE_BUTTONS, TREE_BUTTONS + 20))}
TREE_VIEWS = {"tiles": (516, "Skin.Reset(music_tree)"), "tree": (517, "Skin.SetBool(music_tree)")}
TREE_PROPERTIES = ["title", "artist", "album", "duration", "thumbnail", "art", "lastmodified"]
TREE_LOCK, TREE_WRITING = threading.Lock(), threading.Lock()
# key: what the folders were read for. stale: those read before that has changed. asked: those whose folder.jpg was looked for since. menu: the song whose menu was opened last.
TREE_STATE = {"expanded": set(), "children": {}, "loading": set(), "rows": [], "page": 1, "key": None, "stale": set(), "asked": set(), "pictures": {}, "menu": None}


def music_view(mode):
    if mode not in TREE_VIEWS:
        return
    button, setting = TREE_VIEWS[mode]
    xbmc.executebuiltin(setting)
    xbmc.executebuiltin("Container.Refresh")
    give_focus(button)


def hand_over(tiles):
    tell(mtree_first=json.dumps([[tile["label"], tile["path"], tile["cover"], tile.get("whole", "")] for tile in tiles]))
    xbmc.executebuiltin("NotifyAll(script.lexmedia,music_tree)")


def first_level():
    tiles = json.loads(kodi.home().getProperty("lm.mtree.first") or "[]")
    return [{"label": name, "file": path, "filetype": "directory", "cover": cover, "whole": whole} for name, path, cover, whole in tiles]


def show_pictures(monitor):
    """As on the tile, a folder.jpg that Kodi did not tell of comes before the cover of the only album. Looked for once the rows are there: a share answers slowly."""
    with TREE_LOCK:
        state = TREE_STATE
        wanted = [row["path"] for row in state["rows"] if row.get("folder") and not row["item"]["cover"] and not of_add_on(row["path"]) and row["path"] not in state["asked"]]
        state["asked"].update(wanted)
    found = {folder: kept_picture(folder) for folder in itertools.takewhile(lambda _: not monitor.abortRequested(), wanted)}
    with TREE_LOCK:
        others = any(picture != state["pictures"].get(folder, "") for folder, picture in found.items())
        state["pictures"].update(found)
    if others:
        write_music_tree()


def of_add_on(path):
    return path.startswith("plugin://")


def disk_name(folder):
    """Kodi labels a folder that holds one album with the name of the album. A joined folder is called as the first of its folders, and a web address is decoded."""
    first = next(iter(category_paths.roots([folder])), folder)
    title = music.path_title(first)
    return unquote(title) if "://" in first and not music.on_share(first) else title


def tree_folder(path):
    """The folders in this one, then its songs; None when Kodi could not open it. The addresses of an add-on tell neither a name nor an order, so all it
    lists stays as Kodi gives it."""
    answer = music_folder(path, TREE_PROPERTIES)
    if "limits" not in answer:
        return None
    entries = [{**entry, "cover": entry_cover(entry), "changed": entry.get("lastmodified", "")} for entry in answer.get("files", [])]
    inner = [entry for entry in entries if entry["filetype"] == "directory"]
    songs = [{**entry, "label": entry.get("title") or entry["label"]} for entry in entries if entry["filetype"] != "directory"]
    if of_add_on(path):
        return inner + songs
    inner = [{**entry, "label": disk_name(entry["file"])} for entry in inner if entry["file"].endswith(("/", "\\"))]
    inner = sorted((entry for entry in inner if not entry["label"].startswith(".")), key=lambda entry: entry["label"].casefold())
    songs = [entry for entry in songs if music.is_audio(entry["file"]) and not category_paths.file_name(entry["file"]).startswith(".")]
    return (music.arranged(inner, *music.sort_of(label("Skin.String(music_sort)")))
            + sorted(songs, key=lambda entry: natural(category_paths.file_name(entry["file"]))))


def show_music_tree():
    """Writes the rows, and reads the open folders that are still to be read, one after the other. The disk is never asked under the lock."""
    monitor = xbmc.Monitor()
    while not monitor.abortRequested():
        with TREE_LOCK:
            state = TREE_STATE
            path, loading = next_unread(state), state["loading"]
            if path:
                loading.add(path)
        write_music_tree()
        if not path:
            break
        entries = None
        try:
            entries = tree_folder(path)
        finally:
            keep_answer(path, entries, loading)
    show_pictures(monitor)


def next_unread(state):
    """What lies in a folder that is itself to be read again waits for that: it may be gone."""
    read = {place: entries for place, entries in state["children"].items() if place not in state["stale"] and (place in state["expanded"] or place == TREE_TOP)}
    return next((place for place in tree.folders(TREE_TOP, read) if place in state["expanded"] and place not in read and place not in state["loading"]), None)


def keep_answer(path, entries, loading):
    """An answer that was asked for before the last change is not taken: `loading` is another set since then. A folder that did not answer closes."""
    with TREE_LOCK:
        state = TREE_STATE
        loading.discard(path)
        if state["loading"] is not loading:
            return
        state["stale"].discard(path)
        closes = entries is None and path in state["expanded"]
        if entries is None:
            state["children"].pop(path, None)
            state["expanded"] = state["expanded"] - {path}
        else:
            first = {entry["file"] for entry in state["children"][TREE_TOP]}
            state["children"][path] = [entry for entry in entries if entry["file"] not in first]
        forget_gone(state)
    if closes:
        say_unreachable()


def forget_gone(state):
    there = {TREE_TOP, *tree.folders(TREE_TOP, state["children"])}
    state.update(children={place: entries for place, entries in state["children"].items() if place in there}, expanded=state["expanded"] & there)


def tree_shown(row):
    entry, shown = row["item"], tree.shown(row)
    if row["folder"]:
        return {**shown, "thumb": entry["cover"] or TREE_STATE["pictures"].get(row["path"]) or entry.get("whole", "")}
    seconds = int(entry.get("duration") or 0)
    return {**shown, "thumb": entry["cover"], "second": ", ".join(entry.get("artist") or []),
            "facts": playback.clock_text(seconds) if seconds else ""}


def write_music_tree(turn=0):
    """The next writing waits until Kodi has these rows and the selection is on its row again: the number of the selected row belongs to the rows Kodi has.
    `turn` is the page that "Load more" or "Back" leads to, which leads the focus itself."""
    with TREE_WRITING:
        with TREE_LOCK:
            state, was, before = TREE_STATE, selected_row(), TREE_STATE["page"]
            if turn == before:
                return
            path = state["rows"][was].get("path") if 0 <= was < len(state["rows"]) else None
            area_library.write_page("mtree", "music", state, tree.rows(TREE_TOP, state["expanded"], state["children"], state["loading"]), tree_shown, turn)
        if turn:
            area_library.focus_after_step(TREE_ROWS, state["rows"], turn > before)
            xbmc.executebuiltin("ClearProperty(lm.turning,home)")
        elif path:
            follow_row(path, was, state["rows"])


def selected_row():
    return int(label(f"Container({TREE_ROWS}).CurrentItem") or 0) - 1


def follow_row(path, was, rows):
    """The selection stays on its row when others have come or gone above it, wherever the focus is; of several with this path on the nearest."""
    at = tree.nearest(rows, path, was)
    if at != was and area_library.wait_for(f"Integer.IsEqual(Container({TREE_ROWS}).NumItems,{len(rows)})", area_library.ROWS_TAKEN):
        kodi.run(f"Control.Move({TREE_ROWS},{at - selected_row()})")


def music_tree(_=""):
    """Kodi has listed the first level anew. The open folders are read again only when something they depend on is not as it was."""
    if not TREE_STATE["rows"]:  # a large library takes a TV box seconds to tell of itself
        with TREE_LOCK:
            TREE_STATE["children"][TREE_TOP] = first_level()
        write_music_tree()
    stamp = music_names.stamp(kodi.call, music_scope())
    with TREE_LOCK:
        state, first = TREE_STATE, first_level()
        key = [entry["file"] for entry in first], label("Skin.String(music_sort)"), stamp
        state["children"][TREE_TOP] = first
        if key != state["key"]:
            forget_gone(state)
            state.update(key=key, stale=set(state["children"]) - {TREE_TOP}, loading=set(), asked=set())
    show_music_tree()


def know_tree_again():
    """A helper that starts anew, as after its update, has forgotten the rows that are still on screen."""
    if kodi.home().getProperty("lm.mtree.first") and xbmc.getCondVisibility("Skin.HasSetting(music_tree)"):
        music_tree()


def music_tree_ok(stamp):
    """A held key is stopped in `ok`, which presses the row."""
    row = area_library.pressed_row("mtree", "music", stamp)
    if row is None:
        return
    if row.get("turn"):
        write_music_tree(row["turn"])
        show_pictures(xbmc.Monitor())
    elif row["folder"]:
        with TREE_LOCK:
            TREE_STATE["expanded"] = tree.toggled(TREE_STATE["expanded"], row["path"])
        show_music_tree()
    else:
        play_tree_song(row)


def play_tree_song(row):
    """As OK on it in the page of its folder: all songs of the folder, from this one on. The folder may have been read again since the row was drawn."""
    path, folder = row["path"], row["within"]["path"]
    with TREE_LOCK:
        songs = [(place, entry["file"]) for place, entry in enumerate(TREE_STATE["children"].get(folder, [])) if entry["filetype"] != "directory"]
    same = [index for index, (_, file) in enumerate(songs) if file == path]
    if not same:
        return
    at = min(same, key=lambda one: abs(songs[one][0] - row["place"]))
    parts = numbered_songs([file for _, file in songs])
    files, numbers = zip(*itertools.chain(*parts))
    queue_up(list(files), first=sum(map(len, parts[:at])), source=row["within"]["name"], folder=folder if path.startswith(folder) else "", song_ids=list(numbers))


def numbered_songs(files):
    """[(file, its number in the library or 0), ...] for each file: one with a cue sheet holds several songs, which only their numbers tell apart."""
    known = {}
    for path, song in library_songs(files, ["file", "disc", "track"]):
        known.setdefault(path, []).append((song["disc"], song["track"], song["songid"]))
    return [[(file, number) for *_, number in sorted(known.get(os.path.normpath(file), [(0, 0, 0)]))] for file in files]


def music_tree_play(how, stamp):
    row = area_library.pressed_row("mtree", "music", stamp)
    if row and row.get("folder"):
        play_whole_folder(row["name"], row["path"], how)


def tree_menu(button):
    """The menu of the row, asked for on it or on one of its buttons."""
    place = "" if button == str(TREE_ROWS) else f"Position({int(button) % 10})"
    row = area_library.pressed_row("mtree", "music", label(f"Container({TREE_ROWS}).ListItem{place}.Property(stamp)"))
    if not row or row.get("turn"):
        return
    entry = row["item"]
    if row["folder"]:
        track_menu(button, "folder", row["path"], row["name"], cover=entry["cover"])
    else:
        TREE_STATE["menu"] = row
        track_menu(button, "track", row["path"], row["name"], artist=", ".join(entry.get("artist") or []),
                   album=entry.get("album", ""), cover=entry["cover"])


def track_menu(button, kind, file, title, row="", song="", artist="", album="", cover=""):
    tell(menu_row=row, menu_song=song, menu_file=file, menu_kind=kind, menu_title=title, menu_artist=artist, menu_album=album, menu_cover=cover,
         menu_folder="1" if kind != "track" else "", menu_button=button)
    tell(sheet="track", sheet_title=title)
    _, rows = music.sheet("track", say())
    kodi.show_sheet(SHEET, "sheet", rows, last=True)


def shuffle(value=""):
    """On: the playing or waiting song goes first and Kodi's shuffle mixes the others behind it. Off: Kodi brings the order back and keeps the song.
    While a station or a film plays Kodi shuffles nothing."""
    queue_has_come()
    alone = False
    while not (alone or WAITING["adding"]):
        alone = SESSION_LOCK.acquire(timeout=.02)
    try:
        at = goes_on_from()
        waits = at < 0 and queue_waits()
        if at < 0 and (xbmc.getCondVisibility("Player.HasMedia") if waits else not music_plays()):
            return
        if waits:
            at = waiting_now(queue_size())
        at = unmix(at) if mixed() else mix(at)
        if waits:
            mark_waiting(at)
        if alone:  # else the list that loads keeps the queue once it is whole
            keep("queue")
    finally:
        if alone:
            SESSION_LOCK.release()


def goes_on_from():
    """The place in the music queue that Kodi goes on from, -1 when the queue waits. Known also between two songs, when Kodi has no player for a moment."""
    return int(label("MusicPlayer.PlaylistPosition") or 0) - 1


def place_now():
    """The place of the song that plays, or of the one that waits."""
    at = goes_on_from()
    return at if at >= 0 else waiting_now(queue_size())


def mixed():
    return xbmc.getCondVisibility("Playlist.IsRandom(music)")


def carried(name, first=0, count=None):
    """What the songs in Kodi's queue carry under this name."""
    playlist, marks = xbmc.PlayList(xbmc.PLAYLIST_MUSIC), []
    with contextlib.suppress(RuntimeError):  # a phone has taken songs out meanwhile
        for place in range(playlist.size())[first:][:count]:
            marks.append(playlist[place].getProperty(name))
    return marks


def next_ones(first=0, count=None):
    """{place: number} of the songs that went in to play next while the queue was shuffled, the lowest number for the first of them. Each song carries its
    number in Kodi's queue, so it comes, moves and goes with it. One from before the last mixing was left by a phone that turned Shuffle off."""
    numbers = ((place, int(number)) for place, number in enumerate(carried(NEXT, first, count), first) if number)
    return {place: number for place, number in numbers if not -WAITING["mixed"] < number < 0}


def swap(pairs):
    if pairs:
        kodi.call_each("Playlist.Swap", [{"playlistid": QUEUE, "position1": first, "position2": second} for first, second in pairs])
        queue_size()  # Kodi swaps after its answer, but before it tells the size


def stand_next(near=0):
    """The songs that are to play next go right behind the one that plays or waits. When Kodi goes on to the next song just then, a swap takes that song along,
    so all goes back and is done anew. `near`: so many songs behind them keep their order. While the page of the queue is open Kodi reads it anew for every swap."""
    for _ in range(3):
        at, numbers = place_now(), next_ones()
        behind = range(at + 1, xbmc.PlayList(xbmc.PLAYLIST_MUSIC).size())
        wanted = sorted((place for place in numbers if place > at), key=numbers.get) + [place for place in behind if place not in numbers][:near]
        pairs = queue.swaps(dict(enumerate(wanted, at + 1)))
        if not pairs or not mixed():
            return
        swap(pairs)
        old = at + 1
        for first, second in pairs:
            old = queue.swapped_place(old, first, second)
        if goes_on_from() == old:
            swap(pairs[::-1])


def unmix(at):
    """Kodi brings the first order back, in which the songs that were to play next stand at the end. Those still to come go behind the song at `at`, which plays
    or waits. One of them that plays itself goes behind the song that was before them, or nothing would follow it. Tells the new place of the song."""
    playlist, numbers, clears = xbmc.PlayList(xbmc.PLAYLIST_MUSIC), next_ones(0, at + 1), WAITING["clears"]
    before = next((place for place in range(at, -1, -1) if place not in numbers), None)
    for place in numbers:
        if place < at:
            playlist[place].setProperty(NEXT, "")
    if before is not None:
        playlist[before].setProperty(NEXT, "0")
    kodi.call("Player.SetShuffle", {"playerid": PLAYER, "shuffle": False})
    if not wait_for(lambda: not mixed()):
        return at
    for turn in (1, 2):  # Kodi may go on to the next of them meanwhile
        here, after = goes_on_from(), next_ones()
        places = {number: place for place, number in after.items()}
        behind = places.get(0, -1) + 1
        here = here if here >= 0 else places.get(numbers.get(at, 0), behind)  # there when the music has just stopped
        if not after.get(here) or here <= behind:
            break
        if behind not in after:
            playlist[behind].setProperty(NEXT, str(turn))
        if goes_on_from() >= 0:
            playlist[here].setProperty(NEXT, "")
        swap([(behind, here)])
    for place in {here, behind - 1, *after} - {-1}:
        playlist[place].setProperty(NEXT, "")
    for place in (here, behind - 1):
        after.pop(place, None)
    if here + 1 in after:  # they stand there already, and Kodi may go on to the first of them at any time
        swap(queue.swaps(dict(enumerate(sorted(after, key=after.get), here + 1))))
        return here
    songs = {}
    for place, number in sorted(after.items(), reverse=True):
        song = playlist[place]
        if kodi.call("Playlist.Remove", {"playlistid": QUEUE, "position": place}) == "OK":  # not when it has just begun
            songs[number] = song
            here -= place < here
    queue_size()
    if goes_on_from() >= 0:
        here = goes_on_from()
    if WAITING["clears"] == clears:
        for place, number in enumerate(sorted(songs), here + 1):
            playlist.add(songs[number].getPath(), songs[number], place)
    return here


def mix(at=-1):
    """Kodi mixes the whole queue and goes on from wherever the playing song comes to stand. That one, or the one that waits at `at`, goes first, or the songs
    before it would never play."""
    WAITING["mixed"] = time.monotonic_ns()
    waiting = queue_songs()[at] if at >= 0 > goes_on_from() else None
    kodi.call("Player.SetShuffle", {"playerid": PLAYER, "shuffle": True})
    if wait_for(mixed):
        swap(queue.swaps({0: queue_songs().index(waiting) if waiting else max(0, goes_on_from())}))
    return 0


def repeat(value=""):
    kodi.call("Player.SetRepeat", {"playerid": PLAYER, "repeat": "cycle"})


def current_place():
    return kodi.call("Player.GetProperties", {"playerid": PLAYER, "properties": ["position"]}).get("position", 0)


def listen(name=""):
    """The station of the page. Kodi would open its full-screen picture for the one that already plays."""
    name = name or kodi.home().getProperty("lm.page.station")
    if name and name == current_station():
        if xbmc.getCondVisibility("Player.Paused"):
            xbmc.executebuiltin("PlayerControl(Play)")
        return
    entry = channel(name)
    if entry:
        keep()
        kodi.call("Player.Open", {"item": {"channelid": entry["channelid"]}})


def station_overrides():
    return library_folders.of_stations()


def native_music_files(folder, properties=None):
    return music_folder(folder, properties).get("files", [])


def music_folder(folder, properties=None):
    """Kodi's answer; without `limits` when it could not open the folder."""
    params = {"directory": folder, "media": "music"}
    if properties:
        params["properties"] = properties
    return kodi.call("Files.GetDirectory", params)


def station_page(name):
    return music.station_page(name, station_overrides(), station_roots(), native_music_files)


def open_folder(folder):
    """Kodi drops the playing screen from its history when Music lies below it, so Back has to know the way there."""
    tell(now_opened=folder if xbmc.getCondVisibility("Window.IsActive(musicplaylist)") else "")
    xbmc.executebuiltin(f"ActivateWindow(Music,{quoted(folder)},return)")


def mark_station(name, folder):
    """Tells the page that this folder is opened as the station's, not as one of the music library's, and what its header says from the first picture on."""
    tell(station_name=name, station_open=folder)


def open_station(name):
    folder = station_page(name)
    mark_station(name, folder)
    tell(music_files="")
    open_folder(folder)


def browse(title, current=""):
    return xbmcgui.Dialog().browse(0, title, "files", defaultt=current)


def choose_station_folder(name):
    overrides = station_overrides()
    chosen = browse(f"{say()['songs_folder']}: {name}", overrides.get(name) or music.songs_folder(name, overrides, station_roots(), native_music_files))
    if chosen and music.slash(chosen) != music.slash(overrides.get(name, "")):
        write_json("stations.json", {**overrides, name: music.slash(chosen)})
        reopen_station(name)


def forget_station_folder(name):
    overrides = station_overrides()
    if overrides.pop(name, None) is not None:
        write_json("stations.json", overrides)
        reopen_station(name)


def reopen_station(name):
    library_folders.publish(kodi.home().setProperty)
    folder = station_page(name)
    mark_station(name, folder)
    xbmc.executebuiltin(f"ReplaceWindow(Music,{quoted(folder)},return)")


def station_view():
    return ROWS if xbmc.getCondVisibility("Control.IsVisible(51)") else GRID


def switch_stations(view):
    """Whether the stations are shown in this view now."""
    xbmc.executebuiltin(f"Container.SetViewMode({view})")
    return wait_for(lambda: station_view() == view)


PREVIEW_LOCK = threading.Lock()


def radio_preview(value=""):
    station = "Container(51).ListItem.ChannelName"
    with PREVIEW_LOCK:
        if not xbmc.getCondVisibility("Window.IsActive(radiochannels) + Control.IsVisible(51)"):
            return
        name = label(station)
        picture = label("Container(51).ListItem.Art(thumb)") or label("Container(51).ListItem.ActualIcon")
        if name != label(station):
            return
        tell(radio_station=name, radio_blur="")
    if picture:
        background = blur(picture)
        with PREVIEW_LOCK:
            if name == label(station):
                tell(radio_blur=background)


def radio_back(value=""):
    if not xbmc.getCondVisibility("Window.IsActive(radiochannels)"):
        return
    view = station_view()
    if (label("System.CurrentControlID") == str(view) and not xbmc.getCondVisibility("Skin.HasSetting(no_quick_jumps)")
            and int(label(f"Container({view}).CurrentItem") or 0) > 1):
        xbmc.executebuiltin("SetFocus(523)" if view == ROWS else "SetFocus(520)")
    else:
        xbmc.executebuiltin("Action(Back)")


def radio_view(value):
    if not xbmc.getCondVisibility("Window.IsActive(radiochannels)"):
        return
    target = ROWS if value == "51" else GRID
    previous = station_view()
    index = max(0, int(label(f"Container({previous}).CurrentItem") or 1) - 1)
    if previous != target:
        if not switch_stations(target):
            return
        xbmc.executebuiltin("Skin.SetBool(radio_list)" if target == ROWS else "Skin.Reset(radio_list)")
    xbmc.executebuiltin(f"SetFocus({target},{index},absolute)")


def station_menu(slot):
    """The menu of a tile whose dots were pressed, by its place on the screen. Kodi opens its menu only for the tile with the focus."""
    if not xbmc.getCondVisibility(f"Window.IsActive(radiochannels) + Control.IsVisible({GRID})"):
        return
    index = int(label(f"Container({GRID}).CurrentItem") or 1) - 1 - int(label(f"Container({GRID}).Position") or 0) + int(slot)
    xbmc.executebuiltin(f"SetFocus({GRID},{index},absolute)")
    xbmc.executebuiltin("Action(ContextMenu)")


def about(value=""):
    """The page of the station whose menu was open, as station_page.py left it: the focus may be on another one by now."""
    if name := label("Window(home).Property(lm.station.asked)"):
        kodi.home().clearProperty("lm.station.asked")
        open_station(name)


def current_station():
    return label("MusicPlayer.ChannelName") if xbmc.getCondVisibility("PVR.IsPlayingRadio") else ""


def playing_folder():
    return "" if xbmc.getCondVisibility("PVR.IsPlayingRadio") else os.path.dirname(label("Player.FilenameAndPath"))


def visual_addons(**asked):
    found = kodi.call("Addons.GetAddons", {"type": VISUAL_TYPE, "properties": ["name", "path"], **asked}).get("addons", [])
    return sorted(found, key=lambda one: one["name"].casefold())


def visualisations(menu=False):
    """What Kodi can draw behind the playing song, which one it draws, and what its repositories have for this device. The menu only has to know that there is
    something to choose, so there they are asked only when nothing is installed."""
    addons = visual_addons(enabled=True)
    to_get = [] if menu and addons else visual_addons(installed=False)
    current = visual_set()
    path = next((one["path"] for one in addons if one["addonid"] == current), "")
    return {"title": xbmc.getLocalizedString(250), "current": current if path else "", "held": [(one["addonid"], one["name"]) for one in addons],
            "more": xbmc.getLocalizedString(21452), "to_get": [(one["addonid"], one["name"]) for one in to_get],
            "configure": xbmc.getLocalizedString(24020) if path and xbmcvfs.exists(music.slash(path) + "resources/settings.xml") else ""}


def visual_set():
    return kodi.call("Settings.GetSettingValue", {"setting": VISUAL}).get("value", "")


def dialog_seen():
    return xbmc.getCondVisibility("System.HasVisibleModalDialog")


def get_visual(addon):
    """Kodi asks whether to install it and shows its progress, with moments between them. It is asked without waiting for it: that would keep Python's lock,
    so the helper would hear nothing, and Kodi could not end, until the viewer has answered."""
    def installed():
        return xbmc.getCondVisibility(f"System.AddonIsEnabled({addon})")
    if not kodi.sheet_gone():
        return
    monitor = xbmc.Monitor()
    xbmc.executebuiltin(f"InstallAddon({addon})")
    while wait_for(lambda: installed() or dialog_seen()):
        if installed():
            draw_visual(addon)
            return
        if monitor.waitForAbort(DIALOG_STEP_S):
            return


def show_visual(addon):
    if addon != visual_set():  # the one that runs would begin anew
        draw_visual(addon)


def draw_visual(addon):
    """Kodi goes on drawing the old one when another is chosen. Hidden and shown again, the control on the page takes what is set. Both builtins would go to a
    dialog that is still fading out."""
    wait_for(lambda: not dialog_seen())
    kodi.call("Settings.SetSettingValue", {"setting": VISUAL, "value": addon})
    kodi.save_kodi()
    xbmc.executebuiltin(f"Control.SetHidden({VISUAL_CONTROL})")
    wait_for(lambda: not xbmc.getCondVisibility(f"Control.IsVisible({VISUAL_CONTROL})"))
    xbmc.executebuiltin(f"Control.SetVisible({VISUAL_CONTROL})")


def open_sheet(kind):
    """The sheet stays the same window when a row opens another kind."""
    name = current_station() if kind == "now" else kodi.home().getProperty("lm.sheet.station")
    if kind == "now" and not name:
        tell(sheet_title=label("MusicPlayer.Title"))
    tracks = kind == "more" and label("Container.FolderPath") == ALL_TRACKS
    if tracks:
        tell(menu_kind="page")
    tell(sheet=kind, sheet_station=name)
    wanted = (f"{label('Skin.String(radio_sort)') or 'name'},{'desc' if label('Skin.String(radio_order)') == 'descending' else 'asc'}"
              if kind == "radio_sort" else label("Skin.String(music_sort)"))
    tab = label("Skin.String(music_tab)")
    groups = held = ()
    if kind == "library":
        state, _ = library_list.now()
        held = libraries.shown(libraries.visible(state), state)
    if kind == "tab":
        groups = [(group, group_name(group)) for group in GROUP_LABELS]
        if tab != "playlists":
            tab = tag_music.options(label("Container.FolderPath")).get("group", "folders")
    title, rows = music.sheet(kind, say(), wanted, name,
                              int(label("Window(home).Property(lm.sleep.minutes)") or 0) if xbmc.getCondVisibility(f"System.HasAlarm({music.SLEEP_ALARM})") else 0,
                              held, tab=tab, groups=groups,
                              manage=label("$LOCALIZE[31280]") if kind == "more" else "", tracks=tracks, visuals=visualisations(kind == "now") if kind in ("now", "visual", "visual_more") else None,
                              current="radio" if xbmc.getCondVisibility("Window.IsActive(radiochannels) | !String.IsEmpty(Window(home).Property(lm.station.open))") else "music")
    if kind != "now" or name:
        tell(sheet_title=title)
    kodi.show_sheet(SHEET, "sheet", rows, last=kind != "radio_sort")


def open_menu(kind="row"):
    """The menu of the row under the focus, of the dots beside it, of a tile of the grid or of the folder the page shows."""
    button = label("System.CurrentControlID")
    if kind == "row" and (button == "52" or (button == str(GRID) and folder_grid())):
        xbmc.executebuiltin("Action(ContextMenu)")
        return
    if kind == "queue":
        if button not in {str(QUEUE_LIST), "813", "811", "812"}:
            return
        row = int(label(f"Container({QUEUE_LIST}).CurrentItem") or 1) - 1
        title = label(f"Container({QUEUE_LIST}).ListItem.Title") or label(f"Container({QUEUE_LIST}).ListItem.Label")
        tell(menu_button=button, sheet="queue", sheet_title=title)
        kodi.show_sheet(SHEET, "sheet", music.sheet("queue", say(), place=row)[1], last=True)
        return
    if kind == "station":
        name = kodi.home().getProperty("lm.page.station")
        if name:
            tell(menu_button=button, sheet="station", sheet_station=name, sheet_title=name)
            kodi.show_sheet(SHEET, "sheet", music.sheet("station", say(), station=name, override=name in station_overrides())[1], last=True)
        return
    if kind == "page":
        path = label("Container.FolderPath")
        if not path or kodi.home().getProperty("lm.page.station"):
            return
        title = tag_music.options(path).get("title", "") if path.startswith(music.ALBUMS) else kodi.home().getProperty("lm.page.title")
        entry = {"kind": "folder" if folder_grid() else "page", "file": music.folder_of(path), "title": title}
    elif button in TREE_CONTROLS:
        tree_menu(button)
        return
    elif xbmc.getCondVisibility(f"!String.IsEmpty(Container({GRID if button == str(GRID) else ROWS}).ListItem.Property(more))"):
        return
    elif button in {str(ROWS), *map(str, DOTS)}:
        folder = xbmc.getCondVisibility(f"Container({ROWS}).ListItem.IsFolder")
        entry = {"kind": "folder" if folder else "track", "file": label(f"Container({ROWS}).ListItem.FileNameAndPath"),
                 "title": label(f"Container({ROWS}).ListItem.Title") or label(f"Container({ROWS}).ListItem.Label")}
        if folder:
            entry["file"] = music.folder_of(entry["file"])
    elif button == str(GRID) and xbmc.getCondVisibility("String.StartsWith(Container.FolderPath,plugin://script.lexmedia/albums)"):
        tagged = label(f"Container({GRID}).ListItem.Property(tag_path)")
        entry = {"kind": "tagged" if tagged else "folder", "file": tagged or music.folder_of(label(f"Container({GRID}).ListItem.FolderPath")), "title": label(f"Container({GRID}).ListItem.Label")}
    else:
        return
    track_menu(button, entry["kind"], entry["file"], entry["title"], label(f"Container({ROWS}).CurrentItem"), label(f"Container({ROWS}).ListItem.DBID"),
               label(f"Container({ROWS}).ListItem.Artist"), label(f"Container({ROWS}).ListItem.Album"), label(f"Container({ROWS}).ListItem.Art(thumb)"))


def songs_below(folder):
    """The songs of a folder that Kodi's library does not know, folder by folder."""
    found = []
    for entry in native_music_files(music.slash(folder)):
        file = entry["file"]
        if entry.get("filetype") == "directory":
            found += songs_below(file) if file.endswith(("/", "\\")) and not entry["label"].startswith(".") else []
        elif music.is_audio(file):
            found.append({"file": file, "title": entry["label"]})
    return found


def menu_songs():
    """The songs of the menu that was opened. They are read once something is chosen there, so the menu opens at once in a large library."""
    home = kodi.home()
    kind = home.getProperty("lm.menu.kind")
    if kind == "page":
        return page_songs()
    if kind == "folder":
        folder = home.getProperty("lm.menu.file")
        inside = {"field": "path", "operator": "startswith", "value": sorted(tag_music.folders_of([music.slash(folder) + "song"]))}
        songs = [{**song, "artist": ", ".join(song.get("artist", [])), "cover": song.get("thumbnail", "")}
                 for song in tagged_songs({"group": "tracks"}, filter=inside) if (relative := tag_music.source_relative(song["file"], folder))
                 and not any(part.startswith(".") for part in relative)]
        return songs or songs_below(folder)
    if kind == "tagged":
        options = tag_music.options(home.getProperty("lm.menu.file"))
        return [{**song, "artist": ", ".join(song.get("artist", [])), "cover": song.get("thumbnail", "")} for song in tag_music.sorted_tracks(tagged_songs(options), "", "albums" in options)]
    number = home.getProperty("lm.menu.song")
    return [{**({"songid": int(number)} if number.isdigit() and int(number) else {}), "file": home.getProperty("lm.menu.file"), "title": home.getProperty("lm.menu.title"), "artist": home.getProperty("lm.menu.artist"),
             "album": home.getProperty("lm.menu.album"), "cover": home.getProperty("lm.menu.cover")}]


def shares_file(file):
    """Whether the library has several songs of this file, or does not find it by its folder and name."""
    rules = [{"field": "path", "operator": "is", "value": category_paths.file_folder(file)}, {"field": "filename", "operator": "is", "value": category_paths.file_name(file)}]
    found = kodi.call("AudioLibrary.GetSongs", {"properties": [], "filter": {"and": rules}, "limits": {"start": 0, "end": 1}})
    return found.get("limits", {}).get("total") != 1


def by_number(songs):
    """Kodi finds the part of a file with a cue sheet only by the number of its song. That takes longer, so many songs go in this way only if some share a file.
    It also mixes a shuffled queue anew, so there a single song goes in this way only if others of the library share its file."""
    return all(song.get("songid") for song in songs) and (
        len({song["file"] for song in songs}) < len(songs) or len(songs) == 1 and (not mixed() or shares_file(songs[0]["file"])))


def put(songs, position):
    if by_number(songs):
        into_queue([{"songid": song["songid"]} for song in songs], position)
    else:
        put_with_tags(songs, position)


def put_mixed(songs, at, after_current):
    """Into a shuffled queue whose song at `at` plays or waits. Only a song that goes in at the end gets a number of its own from Kodi, by which it brings the
    first order back: in the middle it would get the number of its place, which another song has too. So all go to the end, and swaps take them on from there."""
    playlist, places = xbmc.PlayList(xbmc.PLAYLIST_MUSIC), {}
    if by_number(songs):
        for place in range(playlist.size()):
            playlist[place].setProperty(HELD, str(place))
        wanted = [song["songid"] for song in songs]
        into_queue([{"songid": number} for number in wanted])
        numbers, held = [number for _, number in queue_songs()], carried(HELD)
        new = sorted((place for place, one in enumerate(held) if not one and numbers[place] in wanted), key=lambda place: wanted.index(numbers[place]))
        places = {place: held.index(str(place)) for place in range(at, at + NEAR) if str(place) in held}
        if not after_current:
            places.update(enumerate(new, len(numbers) - len(new)))
    else:
        size = playlist.size()
        put_with_tags(songs, None)
        new = range(size, playlist.size())
    if after_current:
        for number, place in enumerate(new, -time.monotonic_ns()):
            playlist[place].setProperty(NEXT, str(number))
    if mixed():
        swap(queue.swaps(places))
    stand_next(NEAR)


def put_with_tags(songs, position):
    """Kodi reads a tag only when a song is played, and a queue entry without one shows no title."""
    playlist = xbmc.PlayList(xbmc.PLAYLIST_MUSIC)
    for number, song in enumerate(songs):
        item = xbmcgui.ListItem(music.path_title(song["file"]), path=song["file"])
        info = {key: song[key] for key in ("title", "artist", "album") if song.get(key)}
        if info:
            tag = item.getMusicInfoTag()
            tag.setTitle(info.get("title", ""))
            tag.setArtist(info.get("artist", ""))
            tag.setAlbum(info.get("album", ""))
            if song.get("songid"):
                tag.setDbId(song["songid"], "song")
        if song.get("cover"):
            item.setArt({"thumb": song["cover"]})
        playlist.add(raw(song["file"]), item, -1 if position is None else position + number)


def park(songs, at, seconds=0, paused=True):
    """Seek before pausing because Kodi can resume playback during a seek."""
    with SESSION_LOCK:
        found = [song["file"] for song in songs][at:at + 1] if songs is not None else [file for file, _ in queue_songs(at, at + 1)]
        if at < 0 or not found:
            return
        open_at(songs, at, found[0], seconds, paused)


def seek(target):
    target = int(target)
    kodi.call("Player.Seek", {"playerid": PLAYER, "value": {"time": {"hours": target // 3600, "minutes": target // 60 % 60, "seconds": target % 60, "milliseconds": 0}}})


def open_at(songs, at, path, seconds, paused):
    WAITING["due"] = False
    muted = kodi.call("Application.GetProperties", {"properties": ["muted"]}).get("muted", False)
    kodi.call("Application.SetMute", {"mute": True})
    try:
        if songs is not None:
            remember_source()
            clear_queue()
            if all(song.keys() == {"file"} for song in songs):
                files, kept = [song["file"] for song in songs], read_session()
                with kept_queue_comes():
                    into_queue(queue_items(files, kept.numbers if kept and kept.files == files else ()))
                at = found_place(files, at)
                if at < 0:
                    xbmc.log("script.lexmedia: none of the kept songs is there", xbmc.LOGWARNING)
                    return
                (found, _), = queue_songs(at, at + 1)
                path, seconds = found, seconds if found == path else 0
            else:
                put(songs, None)
        request = {"item": {"playlistid": QUEUE, "position": at}}
        if songs is not None:
            request["options"] = {"shuffled": False}
        kodi.call("Player.Open", request)

        def arrived():
            if not xbmc.getCondVisibility("Player.HasAudio") or xbmc.getCondVisibility("PVR.IsPlayingRadio"):
                return False
            item = kodi.call("Player.GetItem", {"playerid": PLAYER, "properties": ["file"]}).get("item", {})
            return item.get("file") == path and current_place() == at

        def started():
            if not arrived():
                return False
            clock = kodi.call("Player.GetProperties", {"playerid": PLAYER, "properties": ["time"]}).get("time", {})
            return any(clock.values()) or xbmc.getCondVisibility("Player.Paused")

        if not kodi.wait_for(started, PLAY_STEPS):
            xbmc.log("script.lexmedia: music restore timed out waiting for the selected song", xbmc.LOGWARNING)
            return
        properties = kodi.call("Player.GetProperties", {"playerid": PLAYER, "properties": ["totaltime"]})
        target = int(playback.bookmark(seconds, playback.clock_seconds(properties.get("totaltime", {}))))
        if target and arrived():
            seek(target)
            kodi.wait_for(lambda: not arrived() or abs(playback.clock_seconds(kodi.call("Player.GetProperties", {"playerid": PLAYER, "properties": ["time"]}).get("time", {})) - target) <= 1, PLAY_STEPS)
        if not arrived():
            return
        if paused:
            kodi.call("Player.PlayPause", {"playerid": PLAYER, "play": False})
            if not kodi.wait_for(lambda: xbmc.getCondVisibility("Player.Paused") or not arrived(), PLAY_STEPS):
                xbmc.log("script.lexmedia: music restore could not pause the selected song", xbmc.LOGWARNING)
                return
        keep("queue")
    finally:
        kodi.call("Application.SetMute", {"mute": muted})


def music_plays():
    """A song has the player, sounding or paused; a station does not count."""
    return xbmc.getCondVisibility("Player.HasAudio") and not xbmc.getCondVisibility("PVR.IsPlayingRadio")


def queue_waits():
    """The music queue is there but not what plays: a station or a film does, or nothing."""
    return not music_plays() and int(label("Playlist.Length(music)") or 0) > 0


def mark_waiting(at):
    """The place of the waiting song, for the script from 0 and for the list on screen from 1."""
    tell(queue_at=str(at) if at >= 0 else "", queue_place=str(at + 1) if at >= 0 else "")


def queue_songs(start=0, end=None):
    """(file, number in the library) of every song or of those in these places: the songs of a cue sheet share a file."""
    part = {"limits": {"start": start, "end": end}} if end else {}
    items = kodi.call("Playlist.GetItems", {"playlistid": QUEUE, "properties": ["file"], **part}).get("items", [])
    return [(item.get("file", ""), item.get("id", 0)) for item in items]


def queued():
    return [file for file, _ in queue_songs()]


def found_place(files, at):
    """Where song `at` of these files stands in the queue they were just added to, or the next one that is there: Kodi leaves out files it does not find. -1 without any."""
    kodi.wait_for(lambda: label("Playlist.Length(music)") == str(len(files)), STATION_STEPS)
    there = queued()
    if there == files:
        return at
    return next((there.index(file) for file in files[at:] + files[:at] if file in there), -1)


def kept_place(kept):
    """Where the kept song stands in Kodi's queue, -1 without it: files that were not there at the start are missing from the queue. The same song in
    a queue that others began anew is not the one that waited."""
    if WAITING["changed"] == EMPTIED:
        return -1
    song = kept.files[kept.at], kept.numbers[kept.at] if kept.at < len(kept.numbers) else 0
    for place in dict.fromkeys((kept.first + kept.at, kept.at)):
        if queue_songs(place, place + 1) == [song]:
            return place
    songs = queue_songs()
    others = playback.others_in_file(kept)
    same = [place for place, (file, number) in enumerate(songs) if file == song[0] and number not in others]
    return min(same, key=lambda place: (songs[place] != song, abs(place - kept.first - kept.at)), default=-1)


def enqueue(songs, after_current):
    """Right after the current song or at the end, also at the end of a list that still goes into the queue. The part of it that Kodi looks for comes first."""
    if not songs:
        return
    queue_has_come()
    with SESSION_LOCK:
        late, size = WAITING["late"], queue_size()
        add_songs(songs, after_current)
        if not after_current:
            late.extend(file for file, _ in queue_songs(size, queue_size()))


def add_songs(songs, after_current):
    """With nothing playing the songs wait paused on the first, and under a station or a film in the queue alone. In a shuffled queue that a list still
    goes into Kodi mixes the songs at the end again with every part."""
    length = int(label("Playlist.Length(music)") or 0)
    at = goes_on_from() if length else -1
    waits = at < 0
    if waits:
        if not length and (music_plays() or not xbmc.getCondVisibility("Player.HasMedia")):
            park(songs, 0)
            keep("queue")
            return
        at = waiting_now(length) if length else 0
    if length and mixed():
        put_mixed(songs, at, after_current)
    else:
        put(songs, at + 1 if length and after_current else None)
    if waits:
        mark_waiting(at)
    keep("queue")


def queue_choice(what):
    kodi.sheet_gone()
    if what == "play":
        play_row()
    elif what.startswith("remove:"):
        remove_row(int(what.partition(":")[2]))
    else:
        enqueue(menu_songs(), what == "next")


def queue_clear(value=""):
    """Clear queue keeps the song that plays; Kodi's own button would stop the music."""
    if not music_plays():
        clear_queue()
        keep("queue")
        return
    with SESSION_LOCK:
        end_filling()
        length = int(label("Playlist.Length(music)") or 0)
        kodi.call_each("Playlist.Remove", [{"playlistid": QUEUE, "position": place} for place in queue.upcoming(length, current_place())])
        keep("queue")


def remove_row(row):
    """Kodi refuses to remove the song that plays, so the player moves on first and the old place goes after. A list that loads may mix the queue before that."""
    playlist, mark = xbmc.PlayList(xbmc.PLAYLIST_MUSIC), str(time.monotonic_ns())
    if not 0 <= row < playlist.size():
        return
    playlist[row].setProperty(GOES, mark)
    with SESSION_LOCK:
        if carried(GOES, row, 1) != [mark]:  # else no walk through the queue, which takes a while in a long one
            marks = carried(GOES)
            if mark not in marks:
                return
            row = marks.index(mark)
        length = playlist.size()
        if queue_waits():
            at = waiting_now(length)
            removing_waiting = row == at
            removed = kodi.call("Playlist.Remove", {"playlistid": QUEUE, "position": row})
            if removed == "OK":
                at = queue.remaining_place(length, row, at)
            mark_waiting(at)
            keep("queue", reset=removing_waiting and removed == "OK")
            return
        current = current_place()
        step = queue.after_removal(length, row, current)
        if step == "stop":
            kodi.call("Player.Stop", {"playerid": PLAYER})
            kodi.call("Playlist.Clear", {"playlistid": QUEUE})
            keep("queue")
            return
        if step:
            paused = xbmc.getCondVisibility("Player.Paused")
            kodi.call("Player.GoTo", {"playerid": PLAYER, "to": current + 1 if step == "next" else current - 1})
            if not wait_for(lambda: current_place() != current):
                return
            if paused and xbmc.getCondVisibility("Player.Paused"):
                kodi.call("Player.PlayPause", {"playerid": PLAYER, "play": True})
        kodi.call("Playlist.Remove", {"playlistid": QUEUE, "position": row})
        keep("queue")


def queue_remove(button="50"):
    length = int(label("Playlist.Length(music)") or 0)
    row = int(label(f"Container({QUEUE_LIST}).CurrentItem") or 0) - 1
    if not 0 <= row < length:
        return
    remove_row(row)
    left = int(label("Playlist.Length(music)") or 0)
    if left == length:
        return
    if not left:
        stays = xbmc.getCondVisibility("PVR.IsPlayingRadio | !String.IsEmpty(Window(home).Property(lm.last))")
        give_focus("911" if stays and not xbmc.getCondVisibility("Skin.HasSetting(queue_beside)") else "704")
        return
    if not wait_for(lambda: int(label(f"Container({QUEUE_LIST}).NumItems") or 0) == left):
        return
    step = min(row, left - 1) - (int(label(f"Container({QUEUE_LIST}).CurrentItem") or 1) - 1)
    if step:
        xbmc.executebuiltin(f"Control.Move({QUEUE_LIST},{step})")
    if button != str(QUEUE_LIST):
        give_focus(button)


def follow_song(value=""):
    """The queue beside the cover goes to the song that plays or waits. Not when the pointer has taken it away from the song before: a key that leaves it for Play lets go of that one, and Shuffle does."""
    place, size = label("Window(home).Property(lm.queue.place)" if queue_waits() else "Playlist.Position(music)"), label("Playlist.Length(music)")
    song, before = int(place or 0) - 1, int(label("Window(home).Property(lm.queue.followed)") or 0) - 1
    if song >= int(label(f"Container({QUEUE_LIST}).NumItems") or 0):
        return
    tell(queue_followed=place, queue_counted=size)
    if song == before:  # Kodi lays the list out anew with every part of the songs that comes, so it is put right once, after the last
        if xbmc.Monitor().waitForAbort(QUEUE_RESTS_S) or label("Playlist.Length(music)") != size or label("Window(home).Property(lm.queue.followed)") != place:
            return
    if xbmc.getCondVisibility("System.HasActiveModalDialog"):  # Kodi would ask and move the list of that one, which has the same number
        tell(queue_counted="")
        return
    selected, row, length = (int(label(f"Container({QUEUE_LIST}).{name}") or 0) for name in ("CurrentItem", "Position", "NumItems"))
    seen = range(selected - 1 - row, selected - 1 - row + QUEUE_ROWS)
    if song < 0 or before >= 0 and before not in seen and song not in seen or xbmc.getCondVisibility("ControlGroup(7100).HasFocus"):
        return
    for step in queue.to_second_row(song, selected - 1, seen.start, length, QUEUE_ROWS):
        xbmc.executebuiltin(f"Control.Move({QUEUE_LIST},{step})")


def move_row(delta, button="50"):
    length = int(label("Playlist.Length(music)") or 0)
    row = int(label(f"Container({QUEUE_LIST}).CurrentItem") or 0) - 1
    target = row + int(delta)
    if 0 <= row < length and 0 <= target < length:
        waits = queue_waits()
        at = waiting_now(length) if waits else None
        xbmc.executebuiltin("Action(MoveItemUp)" if target < row else "Action(MoveItemDown)", True)
        if int(label(f"Container({QUEUE_LIST}).CurrentItem") or 0) != target + 1:
            return
        if waits:
            mark_waiting(queue.swapped_place(at, row, target))
        keep("queue")
        row = target
    if button != "50":
        give_focus("812" if row == 0 else "811" if row == length - 1 else button)


def park_last(value=""):
    """The queue ran out by itself: its last song stays, paused at its start."""
    length = int(label("Playlist.Length(music)") or 0)
    if not length or xbmc.getCondVisibility("PVR.IsPlayingRadio"):
        return
    tell(parking="1")
    try:
        park(None, length - 1)
    finally:
        kodi.home().clearProperty("lm.parking")


def ok(value=""):
    area_library.once(select_row)


BACK_REPEAT_GAP = 0.21
LAST_MUSIC_BACK = None


def music_back(value=""):
    global LAST_MUSIC_BACK
    now = time.monotonic()
    previous, LAST_MUSIC_BACK = LAST_MUSIC_BACK, now
    if previous is not None and now - previous <= BACK_REPEAT_GAP:
        return
    path = label("Container.FolderPath")
    options = tag_music.options(path)
    button = int(label("System.CurrentControlID") or 0)
    if button == TREE_ROWS and xbmc.getCondVisibility(f"!Skin.HasSetting(no_quick_jumps) + Integer.IsGreater(Container({TREE_ROWS}).CurrentItem,1)"):
        xbmc.executebuiltin(f"SetFocus({TREE_ROWS},0,absolute)")
        return
    quick = button == ROWS and xbmc.getCondVisibility("!Skin.HasSetting(no_quick_jumps) + Integer.IsGreater(Container(51).CurrentItem,1)"
                                                      " + String.IsEmpty(Container(51).ListItemNoWrap(-1).Property(back))")
    root = set(options) == {"group"} and options["group"] in tag_music.GROUPS
    folder = (path and not path.startswith("plugin://") and path != kodi.home().getProperty("lm.station.open")
              and not kodi.home().getProperty("lm.music.files")) or (path.startswith(music.ALBUMS) and "path" in options)
    page_back = (button < 8000 or button == 9980) and not quick
    if page_back and path and path == kodi.home().getProperty("lm.now.opened"):
        kodi.home().clearProperty("lm.now.opened")
        if xbmc.getCondVisibility("Player.HasAudio"):
            xbmc.executebuiltin("ActivateWindow(MusicPlaylist)")
            return
    if folder and button != 52 and page_back:
        xbmc.executebuiltin("Action(ParentDir)")
        return
    xbmc.executebuiltin("Action(PreviousMenu)" if root and page_back else "Action(Back)")


def library_numbers(options):
    """The numbers of all songs of such a list in its order. Asking for their files too takes four times as long."""
    question = library_question(options)
    if question is None:
        return None
    method, rows, asked = question
    # Kodi leaves out songs without an artist only when the artist is asked too, as for the rows.
    return [song["songid"] for song in kodi.call(method, {"properties": ["artistid"], **asked}).get(rows, [])]


def song_file(number):
    return kodi.call("AudioLibrary.GetSongDetails", {"songid": number, "properties": ["file"]}).get("songdetails", {}).get("file", "")


def tagged_selection(number=None, shuffled=False):
    """A page shows part of the list; the queue takes all of it in the same order, from the song of this number on. Its path does not tell which
    song it is: Kodi keeps one for each part of a file with a cue sheet."""
    path = label("Container.FolderPath")
    options, part, source = tag_music.options(path), shows_part(), ""
    if path.startswith(music.ALBUMS):
        options, part, source = {**options, "group": "tracks"}, True, options.get("title", "")
    numbers = library_numbers(options) if part else None
    if numbers:
        files = [song_file(numbers[0])]
    else:
        entries = [(song["file"], song["songid"]) for song in sorted_tagged(options)] if part else [(path, dbid) for _, path, dbid in audio_rows()]
        files, numbers = [path for path, _ in entries], [dbid for _, dbid in entries]
    if not numbers or number is not None and number not in numbers:
        return False
    queue_up(files, first=0 if number is None else numbers.index(number), shuffled=shuffled, song_ids=numbers, source=source)
    return True


def select_row():
    """OK on a song plays from that row in order; Kodi would keep the shuffle on. Select is posted, not awaited: a call that waits for Kodi
    keeps Python's lock, and a folder Kodi cannot open sends it back to the album list, which needs Python to load."""
    control = label("System.CurrentControlID")
    if control in (str(GRID), str(ROWS)) and xbmc.getCondVisibility("ListItem.IsParentFolder"):
        xbmc.executebuiltin("Action(ParentDir)")
        return
    if control == str(GRID) and label(f"Container({GRID}).ListItem.Property(tag_path)"):
        xbmc.executebuiltin("Action(Select)")
        return
    if control == str(ROWS) and label(f"Container({ROWS}).ListItem.Property(more)"):
        xbmc.executebuiltin("Action(Select)")
        return
    if control == str(ROWS) and label("Container.FolderPath").startswith(tag_music.SONGS):
        number = label(f"Container({ROWS}).ListItem.DBID")
        if not number.isdigit() or not tagged_selection(int(number)):
            end_filling()
            xbmc.executebuiltin("Action(Select)")
        return
    native_grid = control == str(GRID) and folder_grid()
    song = (control == str(ROWS) or native_grid) and not xbmc.getCondVisibility(f"Container({control}).ListItem.IsFolder")
    if song and xbmc.getCondVisibility("Playlist.IsRandom(music)"):
        if xbmc.getCondVisibility("Player.HasAudio"):
            kodi.call("Player.SetShuffle", {"playerid": PLAYER, "shuffle": False})
        else:
            xbmc.executebuiltin("PlayerControl(RandomOff)")
    if song:
        remember_page(label(f"Container({control}).ListItem.FileNameAndPath"))
        end_filling()
    if control == str(GRID):
        tell(opening=network_source(label(f"Container({GRID}).ListItem.FolderPath")))
    xbmc.executebuiltin("Action(Select)")


def play_row():
    home = kodi.home()
    if home.getProperty("lm.menu.kind") == "page":
        play_first()
        return
    if home.getProperty("lm.menu.kind") == "tagged":
        songs = menu_songs()
        queue_up([song["file"] for song in songs], source=home.getProperty("lm.menu.title"), song_ids=[song["songid"] for song in songs])
        return
    if home.getProperty("lm.menu.folder"):
        play_whole_folder(home.getProperty("lm.menu.title"), home.getProperty("lm.menu.file"), "ordered")
        return
    if home.getProperty("lm.menu.button") in TREE_CONTROLS:
        play_tree_song(TREE_STATE["menu"])
        return
    if label("Container.FolderPath").startswith(tag_music.SONGS):
        number = home.getProperty("lm.menu.song")
        if number.isdigit():
            tagged_selection(int(number))
        return
    row = int(home.getProperty("lm.menu.row") or 1) - 1 + first_music_item(ROWS)
    press_row(row, home.getProperty("lm.menu.button") or ROWS)


def rearrange(**change):
    field, descending = music.sort_of(label("Skin.String(music_sort)"))
    field, descending = change.get("field", field), change.get("descending", descending)
    order = f"{field},{'desc' if descending else 'asc'}"
    xbmc.executebuiltin(f'Skin.SetString(music_sort,"{order}")')
    later = to_first_page(tag_music.options(label("Container.FolderPath")))
    tracks = label("Container.FolderPath").startswith(tag_music.SONGS)
    if later and tracks:
        xbmc.executebuiltin(f"SetFocus({ROWS},1,absolute)")
    xbmc.executebuiltin("Container.Refresh")
    if tracks:
        give_focus(SORT_CHIPS[field])
        return
    wait_for(lambda: label(f"Container({GRID}).ListItemAbsolute({first_music_item(GRID)}).Property(order)") == order)
    if not xbmc.getCondVisibility(f"Control.IsVisible({TREE_ROWS})"):
        xbmc.executebuiltin(f"SetFocus({GRID},0,absolute)")
    give_focus(SORT_CHIPS[field])


def radio_sort_apply(value=""):
    """The skin's choice (Title when there is none) is the truth; Kodi's list is brought to it. Ids and names from Kodi's channel window: Name 46 / 551, Number 47 / 549, Last played 41 / 568."""
    method, text = RADIO_SORTS.get(label("Skin.String(radio_sort)"), RADIO_SORTS["name"])
    wanted_name = xbmc.getLocalizedString(text)
    descending = label("Skin.String(radio_order)") == "descending"
    if not wait_for(lambda: xbmc.getCondVisibility("Window.IsActive(radiochannels)") and int(label(f"Container({station_view()}).NumItems") or 0) > 0):
        return
    view = ROWS if xbmc.getCondVisibility("Skin.HasSetting(radio_list)") else GRID
    if view != station_view():
        switch_stations(view)
    if label("Container.SortMethod") != wanted_name:
        xbmc.executebuiltin(f"Container.SetSortMethod({method})")
        wait_for(lambda: label("Container.SortMethod") == wanted_name)
    if descending != xbmc.getCondVisibility("Container.SortDirection(descending)"):
        xbmc.executebuiltin("Container.SetSortDirection")
        wait_for(lambda: descending == xbmc.getCondVisibility("Container.SortDirection(descending)"))


def radio_choose(field="", descending=None):
    if field:
        xbmc.executebuiltin(f"Skin.SetString(radio_sort,{field})", True)
    if descending is not None:
        xbmc.executebuiltin("Skin.SetString(radio_order,descending)" if descending else "Skin.Reset(radio_order)", True)
    radio_sort_apply()
    xbmc.executebuiltin(f"SetFocus({station_view()},0,absolute)")
    give_focus(522)


def music_tab(name):
    """The window is opened anew at the list of the tab, in its own place: Kodi then takes that list for the window's first one, and the
    Back key leaves Music from it with any key map. Container.Update would put addresses above it that show a list without the tabs."""
    path = tag_music.address(name) if name in tag_music.GROUPS else music.ALBUMS
    if name == "playlists":
        area_library.playlists_tab("music")
        xbmc.executebuiltin("Skin.SetString(music_tab,playlists)")
    else:
        xbmc.executebuiltin("Skin.Reset(music_tab)")
    if label("Container.FolderPath").rstrip("/") != path:
        to_first_page(tag_music.options(path))
        tell(music_tab_chosen="1")
        xbmc.executebuiltin(f'ReplaceWindow(Music,"{path}",return)')
        if not wait_for(lambda: label("Container.FolderPath").rstrip("/") == path):
            return
    give_focus(TAB)


def music_tab_sync(value=""):
    area_library.playlists_tab("music")


def sleep_timer(minutes):
    with video_sleep.lock:
        video_sleep.cancel()
        xbmc.executebuiltin(f"CancelAlarm({music.SLEEP_ALARM},true)", True)
        if int(minutes):
            token = uuid.uuid4().hex
            kodi.home().setProperty("lm.sleep.token", token)
            kodi.home().setProperty("lm.sleep.minutes", str(int(minutes)))
            kodi.home().setProperty("lm.sleep.until", str(time.time() + int(minutes) * 60))
            xbmc.executebuiltin(music.sleep_alarm(int(minutes), token), True)
        else:
            kodi.home().clearProperty("lm.sleep.token")
            kodi.home().clearProperty("lm.sleep.minutes")
            kodi.home().clearProperty("lm.sleep.until")


def sleep_end(value=""):
    """The timer ran out: what plays is paused, never toggled."""
    with video_sleep.lock:
        if video_sleep.active() or (value and value != kodi.home().getProperty("lm.sleep.token")):
            return
        active = kodi.call("Player.GetActivePlayers", {})
        if active:
            kodi.call("Player.PlayPause", {"playerid": active[0]["playerid"], "play": False})
        kodi.home().clearProperty("lm.sleep.token")
        kodi.home().clearProperty("lm.sleep.minutes")
        kodi.home().clearProperty("lm.sleep.until")


def music_wait(value=""):
    """A station or a film plays or nothing does: the place of the waiting queue is the one the session kept. A station that starts looks like music for a moment."""
    kodi.wait_for(lambda: not music_plays(), STATION_STEPS)
    with SESSION_LOCK:
        if music_plays():
            return
        mark_waiting(waiting_now(int(label("Playlist.Length(music)") or 0)) if queue_waits() else -1)
    if kodi.wait_for(music_plays, STATION_STEPS):  # only the pause between two songs
        return
    tell(queue_followed="")
    with SESSION_LOCK:
        WAITING["due"] = not music_plays()


def heard_all():
    """Whether the helper has heard all that Kodi told until now. Kodi passes on every word in its order, so one of the helper's own comes after them."""
    WAITING["asked"] += 1
    kodi.call("JSONRPC.NotifyAll", {"sender": MARK, "message": "heard", "data": WAITING["asked"]})
    return kodi.wait_for(lambda: WAITING["heard"] == WAITING["asked"], WAIT_STEPS)


def mark_heard(number):
    WAITING["heard"] = number


def queue_grew():
    """Kodi tells of every song that comes."""
    WAITING["told"] += 1
    queue_changed(CHANGED)


def queue_changed(how):
    with ECHOES_LOCK:
        WAITING["changed"] = max(WAITING["changed"], how)
        WAITING["words"] += 1


@contextlib.contextmanager
def kept_queue_comes():
    """The helper puts the kept queue into Kodi's. Kodi adds the songs in turn with its commands, so the word `loaded` comes after all that it tells of
    them, however long that takes."""
    with ECHOES_LOCK:
        WAITING["loading"] += 1
    try:
        yield
    finally:
        xbmc.executebuiltin(f"NotifyAll({MARK},loaded)")


def queue_loaded():
    """What Kodi told of until now was the kept queue on its way back, unless others emptied that. Files of a disk that is not there stay in the kept one."""
    with ECHOES_LOCK:
        WAITING["loading"] = max(0, WAITING["loading"] - 1)  # a service before this one may have left its word
        if WAITING["changed"] == CHANGED:
            WAITING["changed"] = 0


def queue_cleared():
    """Kodi tells of every queue with songs that was emptied, so of the ones emptied by the helper too."""
    with ECHOES_LOCK:
        ours = WAITING["echoes"] > 0
        WAITING["echoes"] -= ours
    length, WAITING["told"] = WAITING["told"], 0
    if not ours:
        another_queue()
        WAITING["ended"].append(length)
        queue_changed(EMPTIED)


def take_changed():
    """What Kodi has told of until now. What it tells of later may be missing in what is read then, so it counts anew."""
    with ECHOES_LOCK:
        changed, WAITING["changed"] = WAITING["changed"], 0
    return changed


def changed_by_others():
    return (WAITING["changed"] == EMPTIED or WAITING["changed"] and not WAITING["loading"]) and queue_waits()


def queue_told(value=""):
    """Others changed the queue that waits, so it is kept as it stands now. An emptied one is not: the kept queue comes back with Play."""
    with SESSION_LOCK:
        if changed_by_others():
            changed = take_changed()
            mark_waiting(0 if changed == EMPTIED else waiting_now(queue_size()))
            keep("queue", changed=changed)


def another_queue():
    """What is played after this is another queue, even with the same songs in it."""
    WAITING.update(due=False, cleared=True, clears=WAITING["clears"] + 1)


def clear_queue():
    with SESSION_LOCK:
        another_queue()
        size = queue_size()
        with ECHOES_LOCK:
            WAITING["echoes"] += size > 0
        WAITING["changed"] = 0
        kodi.call("Playlist.Clear", {"playlistid": QUEUE})


def goes_on(kept, files, at, seconds, length):
    """The waiting song starts again: from where it stopped, also when Kodi's own OK or a phone started it from the beginning. One that had all but ended does not."""
    due, cleared = WAITING["due"], WAITING["cleared"]
    WAITING["due"] = WAITING["cleared"] = False
    if not due or cleared or not kept or (kept.files, kept.at) != (files, at) or seconds >= kept.seconds or 0 < length <= kept.seconds + playback.SESSION_INTERVAL + 1:
        return False
    seek(kept.seconds)
    return True


def waiting_place(length):
    value = kodi.home().getProperty("lm.queue.at")
    return min(int(value) if value.isdigit() else 0, length - 1)


def waiting_now(length):
    """Where the kept song stands now, for a phone may have changed the queue. When it took that song out, the next one is in its place, and a queue
    that others began anew waits with its first."""
    if WAITING["changed"] == EMPTIED:
        return 0
    kept = read_session()
    place = kept_place(kept) if kept else -1
    return place if place >= 0 else waiting_place(length)


def queue_has_come():
    """Right after the start the kept queue is still on its way into Kodi's: what is pressed meanwhile waits for it."""
    kodi.wait_for(lambda: not WAITING["coming"], PLAY_STEPS)


def resume_waiting(value=""):
    queue_has_come()
    with SESSION_LOCK:
        length = int(label("Playlist.Length(music)") or 0)
        at = int(value) if value else waiting_place(length)
        if not 0 <= at < length:
            return
        kept = read_session()
        park(None, at, kept.seconds if kept and kept_place(kept) == at else 0, paused=False)


def resume(step=""):
    """Play, Previous or Next of the bar while there is no player. A second press waits for the first and finds one. OK in Music has gone
    through area_library.once already, which would take this for its repeat."""
    queue_has_come()
    with SESSION_LOCK:
        resume_last(int(step or 0))


def resume_last(step):
    if xbmc.getCondVisibility("Player.HasMedia"):
        return
    last = read_last()
    if last.get("kind") == "radio":
        listen(last["station"])
        kodi.wait_for(lambda: xbmc.getCondVisibility("Player.HasMedia"), STATION_STEPS)
        return
    heard_all()
    queue_told()
    length, kept = int(label("Playlist.Length(music)") or 0), read_session()
    here = kept_place(kept) if kept else waiting_place(length)
    if length and here >= 0:
        place = here + step
        resume_waiting(str(place % length if xbmc.getCondVisibility("Playlist.IsRepeat(music)") else place))
    elif kept:  # the disk with the music was not there at the start
        park([{"file": name} for name in kept.files], kept.at, kept.seconds, paused=False)


def queue_select(value=""):
    area_library.once(select_queue_row)


def select_queue_row():
    if label("System.CurrentControlID") == str(QUEUE_LIST) and not music_plays():
        row = int(label(f"Container({QUEUE_LIST}).CurrentItem") or 0) - 1
        if row >= 0:
            resume_waiting(str(row))
            return
    xbmc.executebuiltin("Action(Select)")


def pick(value=""):
    choice = label(f"Container({SHEET_LIST}).ListItem.Property(choice)")
    what, _, value = choice.partition(":")
    name = kodi.home().getProperty("lm.sheet.station")
    if what == "open":
        open_sheet(value)
        return
    xbmc.executebuiltin(f"Dialog.Close({SHEET})", True)
    {"run": lambda: xbmc.executebuiltin(value), "way": lambda: rearrange(descending=value == "desc"), "sort": lambda: rearrange(field=value),
     "radio": lambda: radio_choose(descending=value == "desc"), "radio_by": lambda: radio_choose(field=value), "tab": lambda: music_tab(value),
     "sleep": lambda: sleep_timer(value), "page": lambda: open_station(name),
     "folder": lambda: open_folder(music.slash(playing_folder())),
     "info": song_info, "queue": lambda: queue_choice(value), "visual": lambda: show_visual(value), "visual_get": lambda: get_visual(value), "visual_settings": visual_settings,
     "station": lambda: choose_station_folder(name) if value == "folder" else forget_station_folder(name)}[what]()


def now_layout(name):
    """Kodi chooses the includes of a window as it loads. The playing screen cannot take its own place, but window 1150 does and gives it back."""
    if xbmc.getCondVisibility("Skin.HasSetting(queue_beside)") == (name == "beside"):
        return
    xbmc.executebuiltin("Skin.SetBool(queue_beside)" if name == "beside" else "Skin.Reset(queue_beside)")
    tell(now_layout=name)
    xbmc.executebuiltin("ReplaceWindow(1150)")


def visual_settings():
    if kodi.sheet_gone():
        xbmc.executebuiltin(f"Addon.Default.OpenSettings({VISUAL_TYPE})")


def song_info():
    """Kodi's own information about the playing song; Action(Info) is lost while the sheet closes and knows no song outside a list.
    Kodi opens it only for an item with a music tag, which asking for the tag creates; a song outside the library has none. One of the library
    stays as it is: the tracks of an album in one file differ in their number alone."""
    player = xbmc.Player()
    try:
        song = player.getPlayingItem()
        if song.getMusicInfoTag().getDbId() <= 0 and not song.getPath().startswith("plugin://"):
            song = xbmcgui.ListItem(song.getLabel(), path=player.getPlayingFile())
            song.getMusicInfoTag()
    except RuntimeError:  # the music has just ended
        return
    xbmcgui.Dialog().info(song)


def refresh(value=""):
    """Kodi scans the music folders, and at the end of a scan it loads the open list again by itself."""
    TREE_STATE["key"] = None
    if not scan():
        xbmc.executebuiltin("Container.Refresh")


def scan():
    """Kodi looks for new music in the chosen folders, one after the other, or in all that its library already has. A scan that runs already goes on alone.
    Returns whether a scan runs now."""
    if same_list.scan_runs():
        return True
    roots, directory = library_folders.selected("music"), label("Skin.String(music_root)")
    if scan_selected_music(roots, 0) if roots else ask_for_scan({"directory": music.slash(directory)} if directory else {}):
        return True
    forget_scans()
    return False


def ask_for_scan(where):
    """The file of the scan is there before it: a short one is over before Kodi tells of its start."""
    same_list.scan_begun()
    SCAN_ASKED.set()
    return kodi.call("AudioLibrary.Scan", {**where, "showdialogs": False}) == "OK"


def scan_selection_key(roots):
    return hashlib.sha256(json.dumps(roots).encode()).hexdigest()


def scan_selected_music(roots, start):
    """Kodi says OK to a scan even when it cannot open its database, and never begins it. No other folder is asked for then: that would stop a scan that is only late."""
    key = scan_selection_key(roots)
    for index in range(start, len(roots)):
        kodi.home().setProperty(NEXT_SCAN, f"{key}:{index + 1}:{uuid.uuid4().hex}")
        if ask_for_scan({"directory": roots[index]}):
            return kodi.wait_for(lambda: not SCAN_ASKED.is_set()) or same_list.scan_runs()
    return False


def scan_begun():
    SCAN_ASKED.clear()
    SCAN_RUNS.set()
    same_list.scan_begun()


def clean_begun():
    SCAN_RUNS.set()


def scan_ended():
    SCAN_RUNS.clear()


def forget_scans():
    kodi.home().clearProperty(NEXT_SCAN)
    same_list.scan_forgotten()


def scan_of_before():
    """At the start of the service. Kodi begins the scan of its own start before that, and tells the service of its end alone."""
    forget_scans()
    if same_list.scan_runs():
        scan_begun()


def music_scanned():
    """Whether another scan runs or follows. The next chosen folder waits until the open list is loaded, or its scan could end within that load, see same_list."""
    home, monitor = kodi.home(), xbmc.Monitor()
    pending = home.getProperty(NEXT_SCAN)
    # Kodi tells of the end first, and a scan asked for before that only stops the old one. After a clean it swallows one until the database is compacted.
    kodi.wait_for(lambda: not same_list.scan_runs(), PUT_AWAY_STEPS)
    load_anew()
    if monitor.abortRequested():
        return True
    with NEXT_FOLDER:
        if SCAN_RUNS.is_set() or home.getProperty(NEXT_SCAN) != pending:  # somebody else scans or cleans, or Refresh was pressed again
            return True
        key, position, _ = pending.split(":") if pending else ("", "", "")
        roots = library_folders.selected("music")
        if pending and key == scan_selection_key(roots) and scan_selected_music(roots, int(position)):
            return True
        home.clearProperty(NEXT_SCAN)
        return False


def load_anew(_=""):
    """The service has seen the end of the scan, or a list asks: the open one is loaded once more if it shows what was before, see same_list.
    Kodi drops a Container.Refresh during a load, and at the end of a scan it has loads of its own to come."""
    with LOADS:
        if same_list.told() is None:
            return
        before = None
        while before != (runs := same_list.scan_runs()):
            before = runs
            if not loads_over(at_once=runs):
                return
        old = same_list.told() == same_list.OLD
        if not runs:
            same_list.scan_forgotten()
        elif old:
            same_list.tell(same_list.FRESH)
        if old and xbmc.getCondVisibility("Window.IsActive(music)"):
            xbmc.executebuiltin("Container.Refresh")
            loads_over()


def loads_over(at_once=False):
    if not at_once:
        xbmc.Monitor().waitForAbort(LOADS_BEGIN_S)
    return kodi.wait_for(lambda: not xbmc.getCondVisibility("Window.IsActive(busydialog)"), LOADS_STEPS)


def now(value=""):
    """Once per track while the playing screen or the queue is open: the blurred cover behind it and where the track comes from."""
    last = read_last() if xbmc.getCondVisibility("!Player.HasMedia") else {}
    if last:
        path, source, picture = "idle", last.get("source") or last.get("station"), last["cover"]
    else:
        path, folder, name = label("Player.FilenameAndPath"), playing_folder(), current_station()
        source = name or folder and (kept_source(path) or music.path_title(folder))
        picture = label("Player.Art(thumb)") or label("Player.Icon")
    tell(now_path=path, now_source=say()["from"].format(source) if source else "", now_blur=blur(picture) if picture.startswith("image://") or os.path.isabs(picture) else "")


def kept_source(path, files=()):
    """Where the queue was loaded from, while the playing song belongs to that queue. A click plays a folder without telling the script.
    `files`: a part of the queue that is known already."""
    source, folder, song = (kodi.home().getProperty(f"lm.now.from{part}") for part in ("", ".folder", ".song"))
    if not source or folder and not path.startswith(music.slash(folder)):
        return ""
    wanted = {path, song or path}
    return source if wanted <= set(files) or wanted <= set(queued()) else ""


def session_file():
    return data_file("session.json")


def place_file():
    return data_file("place.json")


def last_file():
    return data_file("last.json")


def read_last():
    """What was heard last, a song of the kept queue or a station; empty when there is nothing."""
    return read_json("last.json")


def write_last(**last):
    if last != read_last():
        profile_files.replace_contents(last_file(), as_json(json.dumps(last, ensure_ascii=False)))
        if kodi.home().getProperty("lm.now.path") == "idle":
            kodi.home().clearProperty("lm.now.path")
    publish_last()


def publish_last():
    """The bar without a player reads these, for Kodi's own labels are empty then."""
    last = read_last()
    if last.get("kind") == "radio":
        tell(last_title=last["station"], last_artist="", last_cover=last["cover"], last_line=xbmc.getLocalizedString(31411),
             last_time="", last_left="", last_percent="0", last="radio")
        return
    kept = read_session() if last else None
    if not kept:
        forget_last()
        return
    seconds, length = int(kept.seconds), int(last["length"])
    source = say()["from"].format(last["source"]) if last["source"] else ""
    tell(last_title=last["title"], last_artist=last["artist"], last_cover=last["cover"],
         last_line=" · ".join(part for part in (last["artist"], source, playback.clock_text(seconds)) if part),
         last_time=playback.clock_text(seconds), last_left=f"–{playback.clock_text(length - seconds)}" if length > seconds else "",
         last_percent=str(100 * seconds // length if length else 0), last="music")


def forget_last():
    last_file().unlink(missing_ok=True)
    kodi.home().clearProperty("lm.last")


COVER_SECONDS = 15  # a cover that Kodi has not found by then is not looked for every five seconds


def remember_playing(seconds, length, files):
    path, title = label("Player.FilenameAndPath"), label("MusicPlayer.Title") or label("Player.Title")
    last = read_last()
    if (last.get("file"), last.get("title"), last.get("length")) == (path, title, length) and (last["cover"] or seconds > COVER_SECONDS):
        publish_last()
        return
    folder = playing_folder()
    write_last(kind="music", file=path, title=title, artist=label("MusicPlayer.Artist"), cover=label("Player.Art(thumb)") or folder_picture(folder),
               source=kept_source(path, files) or music.path_title(folder), length=length)


def remember_waiting(at):
    """The song at this place of a queue that waits without a player: it was moved to, or the one before it was removed."""
    found = kodi.call("Playlist.GetItems", {"playlistid": QUEUE, "properties": ["title", "artist", "thumbnail", "file", "duration"], "limits": {"start": at, "end": at + 1}}).get("items", [])
    if not found:
        return
    song, folder = found[0], os.path.dirname(found[0]["file"])
    last = read_last()
    if last.get("file") == song["file"] and song.get("title") in (None, "", last["title"]):  # it has its cover already; the songs of a cue sheet share a file
        publish_last()
        return
    write_last(kind="music", file=song["file"], title=song.get("title") or song.get("label") or music.path_title(song["file"]), artist=", ".join(song.get("artist", [])),
               cover=song.get("thumbnail") or folder_picture(folder), source=kept_source(song["file"]) or music.path_title(folder), length=song.get("duration", 0))


def keep_station(value=""):
    with SESSION_LOCK:
        name = current_station()
        if name:
            write_last(kind="radio", station=name, cover=label("Player.Art(thumb)") or label("Player.Icon"))


def close(value=""):
    """Close in the bar: what plays stops, and the queue, the song and the station are forgotten until something is played anew."""
    with SESSION_LOCK:
        if xbmc.getCondVisibility("Player.HasAudio"):
            kodi.call("Player.Stop", {"playerid": PLAYER})
            kodi.wait_for(lambda: not xbmc.getCondVisibility("Player.HasAudio"))
        clear_queue()
        remember_source()
        music_forget()
        forget_last()


def stamp(file):
    found = file.stat()
    return str(file), found.st_mtime_ns, found.st_size


def read_session():
    """The kept queue. It is asked for many times in a row, so the files are read again only when they have changed."""
    with SESSION_LOCK:
        try:
            if SESSION["stamp"] != session_stamp():
                place = profile_files.file_contents(place_file()) or b""
                found = playback.restored(session_file().read_text(encoding="utf-8"), place.decode("utf-8", "replace"))
                kept = found and playback.only(found, music.session_safe)
                if found and not kept:
                    music_forget()
                    return None
                if kept != found:
                    write_session(kept)
                else:
                    SESSION.update(stamp=session_stamp(), kept=kept)
        except OSError:
            return None
        return SESSION["kept"]


def session_stamp():
    return stamp(session_file()), place_file().exists() and stamp(place_file())


def write_session(kept, before=None):
    """The queue is written when it is another one than `before`, else only the place in it. It has the place too and a name of its own, so it is whole
    without the file of the place, and a place kept in another queue does not count."""
    if before and before.queue and kept == before._replace(at=kept.at, seconds=kept.seconds):
        profile_files.replace_contents(place_file(), playback.place(kept).encode())
    else:
        kept = kept._replace(queue=uuid.uuid4().hex)
        profile_files.replace_contents(session_file(), as_json(playback.session(kept)))
    SESSION.update(stamp=session_stamp(), kept=kept)


def keep(value="", reset=False, changed=None):
    """The queue and its current place, for the next start."""
    with SESSION_LOCK:
        plays = music_plays()
        if value != "queue" and not plays:
            return
        if changed is None:
            changed = take_changed()
        if not keep_now(value, reset or changed == EMPTIED, plays) and changed:
            queue_changed(changed)


def keep_now(value, reset, plays):
    """Whether the queue is kept as it stands, or there is nothing to keep. Not while Kodi goes from one song to another or plays one outside the queue."""
    with SESSION_LOCK:
        path = label("Player.FilenameAndPath")
        size, position = label("Playlist.Length(music)"), label("Playlist.Position(music)")
        length = int(size or 0)
        first = playback.window(length, int(position or 1) - 1 if plays else waiting_place(length))
        result = kodi.call("Playlist.GetItems", {"playlistid": QUEUE, "properties": ["file"], "limits": {"start": first, "end": first + playback.QUEUE_MAX}})
        if "items" not in result and result.get("limits", {}).get("total") != 0:
            return False
        items = [item for item in result.get("items", []) if item.get("file")]
        files, numbers = [item["file"] for item in items], [item.get("id", 0) for item in items]
        if not files and value == "queue":  # the song that was stopped with it may still seem to play
            queue_gone()
            return True
        kept = read_session()
        seconds = 0
        if not plays:
            at = waiting_place(length) - first
            if not reset and kept and 0 <= at < len(files) and kept.files[kept.at] == files[at] and numbers[at] not in playback.others_in_file(kept):
                seconds = kept.seconds
        else:
            properties = kodi.call("Player.GetProperties", {"playerid": PLAYER, "properties": ["position", "time", "totaltime"]})
            at = properties.get("position", -1) - first
            total = playback.clock_seconds(properties.get("totaltime", {}))
            seconds = playback.bookmark(playback.clock_seconds(properties.get("time", {})), total)
            if xbmc.getCondVisibility("PVR.IsPlayingRadio") or label("Player.FilenameAndPath") != path:
                return False
        if not files and music.is_audio(path):
            files, numbers, at = [path], [], 0
        if not files:
            queue_gone()
            return True
        now_kept = playback.only(playback.Kept(files, at, seconds, numbers if any(numbers) else [], first, kept.queue if kept else ""), music.session_safe)
        if not now_kept:
            music_forget()
            if plays:
                forget_last()
            return True
        if not plays and at >= 0:
            mark_waiting(now_kept.first + now_kept.at)
        if 0 <= at < len(files):
            itself = music.session_safe(files[at])
            if plays and (files[at] != path or itself and goes_on(kept, now_kept.files, now_kept.at, seconds, total)):
                return False
            if kept != now_kept:
                write_session(now_kept, kept)
            if plays and itself:
                remember_playing(seconds, total, files)
            elif plays or not xbmc.getCondVisibility("PVR.IsPlayingRadio") and read_last().get("kind") != "radio":
                remember_waiting(now_kept.first + now_kept.at)
        if plays:
            tell(session=path, session_length=size, session_position=position, session_seconds=str(seconds), session_next=str(seconds + playback.SESSION_INTERVAL))
        return not plays or 0 <= at < len(files)


def queue_gone():
    music_forget()
    mark_waiting(-1)


def music_forget():
    """The queue is gone, and the song that was heard last with it."""
    with SESSION_LOCK:
        if read_last().get("kind") == "music":
            forget_last()
        session_file().unlink(missing_ok=True)
        place_file().unlink(missing_ok=True)
        kodi.home().clearProperty("lm.session")
        kodi.home().clearProperty("lm.session.length")
        kodi.home().clearProperty("lm.session.position")
        kodi.home().clearProperty("lm.session.seconds")
        kodi.home().clearProperty("lm.session.next")


def bring_back(kept):
    """The kept queue into Kodi's, without playing. What was kept stays as it is while its song or none is there: the disk with the music may come later.
    Kodi looks up every item before it adds them, so they go in small parts, and other music played meanwhile ends it. A film or a station does not."""
    clears = WAITING["clears"]
    if queue_waits() or music_plays():
        return
    WAITING.update(coming=True, ended=[])
    try:
        with kept_queue_comes():
            items = queue_items(kept.files, kept.numbers)
            for start in range(0, len(items), FIRST_BATCH):
                with SESSION_LOCK:
                    if WAITING["clears"] != clears or not kodi.wait_for(lambda: not music_plays(), STATION_STEPS):  # a station that starts looks like music
                        return
                    add_part(items[start:start + FIRST_BATCH], clears, queue_size())
        with SESSION_LOCK:
            if WAITING["clears"] == clears and not music_plays():
                put_in_place(kept)
    finally:
        WAITING["coming"] = False


def put_in_place(kept):
    place = found_place(kept.files, kept.at)
    if place < 0:
        return
    mark_waiting(place)
    if queue_songs(place, place + 1)[0][0] != kept.files[kept.at]:  # the song has gone, so the next one waits
        keep("queue", reset=True)
    last = read_last()
    if not last:
        remember_waiting(place)
    elif last.get("source"):
        remember_source(last["source"], song=last["file"])


def resume_session():
    """At the start of the service: the last queue waits for Play in the bar; with the setting on it comes back paused, unless a station was heard last."""
    session_file().with_suffix(".tmp").unlink(missing_ok=True)
    kept = read_session()
    publish_last()
    if not xbmc.getCondVisibility("Skin.HasSetting(resume_music)") or read_last().get("kind") == "radio":
        if kept:
            bring_back(kept)
        xbmc.log("script.lexmedia: music session restore disabled", xbmc.LOGINFO)
        return
    if xbmc.getCondVisibility("Player.HasMedia"):
        xbmc.log("script.lexmedia: music session restore skipped during playback", xbmc.LOGINFO)
        return
    if kept is None:
        xbmc.log("script.lexmedia: no saved music session to restore", xbmc.LOGINFO)
        return
    xbmc.log("script.lexmedia: restoring saved music session", xbmc.LOGINFO)
    park([{"file": name} for name in kept.files], kept.at, kept.seconds)


def blur(picture):
    folder = Path(xbmcvfs.translatePath(DATA)) / "blurs"
    file = folder / f"{hashlib.sha1(as_json(picture)).hexdigest()}.png"
    if not file.exists():
        try:
            made = music.blurred(kodi.read(picture))
        except (OSError, ValueError, ImportError):
            return ""
        folder.mkdir(parents=True, exist_ok=True)
        for old in sorted(folder.glob("*.png"), key=lambda entry: entry.stat().st_mtime)[:-BLURS]:
            old.unlink(missing_ok=True)
        file.write_bytes(made)
    return str(file)


PAGES = {"albums": albums_page, "tagtracks": tagged_tracks, "station": station_list, "turn": turn}
def channels_builtin(window, folder):
    if not xbmc.getCondVisibility("Skin.HasSetting(radio_favourites)"):
        return f"ActivateWindow({window})"
    return startup.channels_window(window, startup.channel_groups(folder, xbmcvfs.listdir(folder)[0]), xbmc.getLocalizedString(FAVOURITES_TEXT))


def radio_builtin():
    return channels_builtin("RadioChannels", RADIO_GROUPS)


def radio(value=""):
    kodi.open_window(radio_builtin())


SWITCH_CHIPS = {"music": ("music", "511"), "radio": ("radiochannels", "521")}
def switch(name):
    """A library chosen in the library sheet. For Music or Radio the window opens with the focus on its library chip, where the sheet was opened from."""
    if name not in SWITCH_CHIPS:
        area_library.opened(name)
        return
    window, chip = SWITCH_CHIPS[name]
    xbmc.executebuiltin(radio_builtin() if name == "radio" else f"ActivateWindow(Music,{music.ALBUMS},return)")
    area_library.settle_on(window, chip)


COMMANDS = {"music_restore": restore, "folder_covers": cover_folders, "radio": radio, "switch": switch, "radio_sort_apply": radio_sort_apply,"music_page": page, "music_play": play, "music_all": play_all, "music_shuffle": shuffle, "music_listen": listen, "music_about": about,
            "music_sheet": open_sheet, "music_menu": open_menu, "music_pick": pick, "music_now": now, "music_keep": keep,
            "radio_view": radio_view, "radio_back": radio_back, "radio_preview": radio_preview, "station_menu": station_menu,
            "music_refresh": refresh, "music_load_anew": load_anew, "music_tab_sync": music_tab_sync, "music_wait": music_wait, "sleep_end": sleep_end,
            "music_close": close, "music_resume": resume, "music_repeat": repeat, "music_station": keep_station,
            "queue_clear": queue_clear, "queue_move": move_row, "queue_remove": queue_remove, "queue_follow": follow_song, "now_layout": now_layout, "music_park": park_last, "music_ok": ok, "music_back": music_back,
            "queue_select": queue_select, "queue_told": queue_told, "music_resume_waiting": resume_waiting, "music_folder_play": play_folder,
            "music_view": music_view, "music_tree": music_tree, "music_tree_ok": music_tree_ok, "music_tree_play": music_tree_play}
