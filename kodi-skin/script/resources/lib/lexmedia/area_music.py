"""Music, radio, what is playing and the queue."""
import hashlib
import json
import os
import random
import threading
import time
import uuid
from pathlib import Path

import xbmc
import xbmcgui
import xbmcvfs

from .profile_files import replace_contents

from . import area_library, kodi, library_folders, music, playback, queue, startup, tag_music, video_sleep, wrap
from .text import quoted

PLAYER = 0
QUEUE = 0
BATCH = 250
FIRST_BATCH = 50
SORT_CHIPS = {"name": 513, "date": 510}
GRID, ROWS, SHEET, SHEET_LIST, QUEUE_LIST = 50, 51, 1152, 50, 50
DOTS = range(5311, 5321)
WAIT_STEPS, WAIT_STEP_MS = 60, 50
DATA = "special://profile/addon_data/script.lexmedia/"
BLURS = 40
PLAY_STEPS = 200
LISTEN = 604
RADIO_GROUPS = "pvr://channels/radio/"
RADIO_SORTS = {"name": (46, 551), "number": (47, 549), "played": (41, 568)}
PAGE_SONGS = []
SESSION_LOCK = threading.RLock()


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
        if label("System.CurrentControlID") == str(control):
            return True
        xbmc.executebuiltin(f"SetFocus({control})", True)
        return False
    wait_for(there)


def tags(file):
    """(artist, whether a picture is inside). Kodi reads no tags for a script; without mutagen a tile counts its tracks and shows the folder's picture or none."""
    try:
        import mutagen
    except ImportError:
        return "", False
    try:
        easy, plain = mutagen.File(file, easy=True) or {}, mutagen.File(file)
    except (mutagen.MutagenError, OSError, ValueError):
        return "", False
    names = (plain.tags or {}).keys() if plain is not None else ()
    return (easy.get("albumartist") or easy.get("artist") or [""])[0], bool(getattr(plain, "pictures", None)) or any(name.startswith(("APIC", "covr")) for name in names)


class Albums:
    """What the tags say of each folder, kept with the folder's time so that only a changed one is read again."""
    def __init__(self, access=None):
        self.access = access if access is not None else local_music_access()
        self.file = Path(xbmcvfs.translatePath(DATA)) / "albums.json"
        try:
            self.known = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.known = {}
        self.changed = False

    def entry(self, files):
        if not files:
            return "", ""
        folder = os.path.dirname(files[0])
        if not self.access.allowed(folder) or not all(self.access.allowed(file) for file in files):
            return "", ""
        stamp = music.file_stamp(folder, self.access)
        if self.known.get(folder, [None])[0] != stamp:
            self.known[folder], self.changed = [stamp, *music.album(files, lambda file: tags(file) if self.access.allowed(file) else ("", False))], True
        return self.known[folder][1:]

    def artist(self, files):
        return self.entry(files)[0]

    def picture(self, files):
        return self.entry(files)[1]

    def save(self):
        if self.changed and self.access.active():
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(json.dumps(self.known, ensure_ascii=False), encoding="utf-8")


def data_file(name):
    return Path(xbmcvfs.translatePath(DATA)) / name


def read_json(name):
    try:
        return json.loads(data_file(name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_json(name, value):
    data_file(name).parent.mkdir(parents=True, exist_ok=True)
    data_file(name).write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def music_roots():
    selected = library_folders.selected("music")
    if selected:
        return selected
    chosen = label("Skin.String(music_root)")
    sources = [] if chosen else kodi.call("Files.GetSources", {"media": "music"}).get("sources", [])
    return music.source_roots(chosen, sources)


def configured_local_music_roots():
    return music.local_roots(music_roots())


def local_music_grant():
    grant = read_json("local-music-scan.json")
    if not grant:
        return {}
    roots = configured_local_music_roots()
    if not isinstance(grant, dict) or grant.get("roots") != list(roots) or not roots or not grant.get("token"):
        disable_local_music_scan()
        return {}
    return grant


def local_music_scan_enabled():
    return bool(local_music_grant())


def enable_local_music_scan(roots):
    if not roots or tuple(roots) != configured_local_music_roots():
        return False
    file = data_file("local-music-scan.json")
    grant = json.dumps({"roots": list(roots), "token": uuid.uuid4().hex}).encode("utf-8")
    return replace_contents(file, grant, verify=lambda: tuple(roots) == configured_local_music_roots())


def disable_local_music_scan():
    data_file("local-music-scan.json").unlink(missing_ok=True)


def local_music_scan_key():
    return local_music_grant().get("token", "")


def local_music_access(cancelled=lambda: False):
    grant = local_music_grant()
    if not grant:
        return music.NO_ACCESS
    roots = tuple(grant["roots"])
    monitor = xbmc.Monitor()
    last_verified = time.monotonic()

    def active(force=False):
        nonlocal last_verified
        if cancelled() or monitor.abortRequested() or read_json("local-music-scan.json") != grant:
            return False
        now = time.monotonic()
        if force or now - last_verified >= 0.25:
            if configured_local_music_roots() != roots:
                if read_json("local-music-scan.json") == grant:
                    disable_local_music_scan()
                return False
            last_verified = now
        return True

    return music.LocalAccess(roots, active, lambda: active(force=True))


def station_roots():
    selected = library_folders.selected("radio")
    if selected:
        return selected
    chosen = label("Skin.String(station_songs)")
    return music.roots_of(chosen, () if chosen else music_roots())


def local_covers(tiles):
    return [tile["cover"] for tile in tiles if os.path.isabs(tile["cover"])]


def drop_replaced_textures(covers):
    """Kodi keeps a picture by its path, so a folder.jpg that was replaced would show the old one until the cache forgets it. The record keeps the time each picture had when it was listed."""
    access = local_music_access()
    stamps = {file: music.file_stamp(file, access) for file in covers if access.allowed(file)}
    if not stamps or not access.verify():
        return False
    known = read_json("covers.json")
    replaced = music.changed_covers(known, stamps, stamps.get)
    for file in replaced:
        for texture in kodi.call("Textures.GetTextures", {"filter": {"field": "url", "operator": "is", "value": file}}).get("textures", []):
            kodi.call("Textures.RemoveTexture", {"textureid": texture["textureid"]})
    if any(known.get(file) != stamp for file, stamp in stamps.items()):
        write_json("covers.json", {**known, **stamps})
    return bool(replaced)


def native_folder_tile(folder, entry=None, subtitle=""):
    entry = entry or {}
    art = entry.get("art") or {}
    return {"label": music.path_title(folder), "path": music.slash(folder),
            "cover": art.get("thumb") or entry.get("thumbnail") or "", "subtitle": subtitle, "added": 0}


def native_root_tiles(roots):
    rows = []
    for root in roots:
        if not music.local_roots((root,)):
            rows.append(native_folder_tile(root))
            continue
        parent = os.path.normpath(root)
        folders, first, count = [], None, 0
        for entry in native_music_files(music.slash(root), ["art", "thumbnail"]):
            path = entry.get("file", "").rstrip("/\\")
            if (not path or os.path.dirname(path) != parent or path != os.path.normpath(path)
                    or os.path.basename(path).startswith(".")):
                continue
            if entry.get("filetype") == "directory":
                folders.append(native_folder_tile(path, entry))
            elif entry.get("filetype") == "file" and music.is_audio(path):
                count += 1
                first = first or entry
        if count:
            rows.append(native_folder_tile(root, first, "" if folders else music.counted(count, say(), "tracks")))
        elif not folders:
            rows.append(native_folder_tile(root))
        rows.extend(folders)
    return sorted(rows, key=lambda row: row["label"].casefold())


def albums_tiles(folder, albums, native=False):
    access = albums.access
    if folder:
        return music.nested_tiles(folder, say(), albums, access)
    roots = music_roots()
    if native and not access.active():
        return native_root_tiles(roots)
    return music.root_tiles(say(), albums, roots, access)


def album_card(tile, order, heading, density, face):
    item = xbmcgui.ListItem(tile["label"], tile["subtitle"], path=tile["path"])
    item.setArt({"thumb": tile["cover"], "icon": "lexmedia/clear.png"})
    item.setProperty("subtitle", tile["subtitle"])
    lines = wrap.cut(face, tile["label"], 14, music.CARD_WIDTHS[density], music.TITLE_LINES[density], 1.015)[0]
    item.setProperty("title", "[CR]".join(lines))
    item.setProperty("two", "true" if len(lines) > 1 else "")
    item.setProperty("order", order)
    item.setProperty("heading", heading)
    if tile.get("tag_path"):
        item.setProperty("tag_path", tile["tag_path"])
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
        xbmcgui.Dialog().notification(label("$LOCALIZE[257]"), label("$LOCALIZE[15301]"), xbmcgui.NOTIFICATION_ERROR, 5000)


def albums_page(options):
    if options.get("group") in tag_music.GROUPS:
        return tagged_grid(options)
    folder, albums = options.get("path", ""), Albums()
    if not folder:
        warn_unreachable()
    if folder and not albums.access.allowed(folder):
        return []
    tiles = albums_tiles(folder, albums, native=not options.get("group"))
    albums.save()
    drop_replaced_textures(local_covers(tiles))
    rows, density, face = [], int(label("Skin.String(density)") or 1), wrap.faces()["Regular"]
    order = options.get("sort") or label("Skin.String(music_sort)")
    for tile in music.arranged(tiles, *music.sort_of(order)):
        rows.append(album_card(tile, order, music.path_title(folder), density, face))
    return rows


GROUP_LABELS = {"folders": 31227, "artists": 133, "albums": 31258, "tracks": 31259, "genres": 31223}


def group_name(group):
    return label(f"$LOCALIZE[{GROUP_LABELS[group]}]")


def tagged_songs(options):
    params = {"properties": tag_music.fields(options), "limits": {"start": 0, "end": 1000}}
    for group, field in (("albums", "albumid"), ("artists", "artistid"), ("genres", "genreid")):
        if options.get(group, "").isdigit():
            params["filter"] = {field: int(options[group])}
            break
    songs = []
    while True:
        result = kodi.call("AudioLibrary.GetSongs", params)
        songs.extend(result.get("songs", []))
        end = result.get("limits", {}).get("end", 0)
        if not end or end >= result["limits"]["total"] or end <= params["limits"]["start"]:
            break
        params["limits"] = {"start": end, "end": end + 1000}
    return tag_music.selected(tag_music.scoped_songs(songs, music_roots()), options)


def tagged_grid(options):
    group = options["group"]
    songs, words = tagged_songs(options), say()
    order = label("Skin.String(music_sort)")
    density, face = int(label("Skin.String(density)") or 1), wrap.faces()["Regular"]
    entries = tag_music.entries(songs, group)
    field, descending = music.sort_of(order)
    if field == "date":
        entries.sort(key=lambda row: max(song.get("dateadded", "") for song in row[2]))
    if descending:
        entries.reverse()
    rows = []
    def card(path, name, subtitle, tracks):
        tile = {"label": name, "subtitle": subtitle, "path": path, "tag_path": path,
                "cover": next((song["thumbnail"] for song in tracks if song.get("thumbnail")), "")}
        rows.append(album_card(tile, order, options.get("title", ""), density, face))
    filters = {kind: options[kind] for kind in ("artists", "albums", "genres") if kind in options}
    if group == "albums" and "artists" in filters and songs:
        path = tag_music.address("tracks", **filters, title=options.get("title", ""))
        card(path, group_name("tracks"), music.counted(len(songs), words, "tracks"), songs)
    for key, name, tracks in entries:
        target = "albums" if group == "artists" else "tracks"
        path = tag_music.address(target, **{**filters, group: key}, title=name)
        subtitle = ", ".join(tracks[0].get("albumartist", [])) if group == "albums" else music.counted(len(tracks), words, "tracks")
        card(path, name, subtitle, tracks)
    return rows


def tagged_tracks(options):
    songs = tag_music.sorted_tracks(tagged_songs(options), label("Skin.String(music_sort)"), "albums" in options)
    rows = []
    for song in songs:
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
        item.setArt({"thumb": song.get("thumbnail", "")})
        item.setProperty("IsPlayable", "true")
        rows.append((song["file"], item, False))
    return rows


def newest(count):
    """The cards of the row on home."""
    albums = Albums()
    if not albums.access.active():
        songs = tagged_songs({"group": "albums"})
        entries = tag_music.entries(songs, "albums")
        entries.sort(key=lambda row: max(song.get("dateadded", "") for song in row[2]), reverse=True)
        return [{"label": name, "subtitle": ", ".join(tracks[0].get("albumartist", [])),
                 "thumb": next((song["thumbnail"] for song in tracks if song.get("thumbnail")), ""),
                 "path": tag_music.address("tracks", albums=key, title=name)} for key, name, tracks in entries[:count]]
    tiles = music.arranged(music.root_tiles(say(), albums, music_roots(), albums.access), *music.sort_of("date,desc"))[:count]
    albums.save()
    return [{"label": tile["label"], "subtitle": tile["subtitle"], "thumb": tile["cover"], "path": tile["path"]} for tile in tiles]


def station_list(options):
    """The page of a station without recordings has no rows; its header comes from `page`."""
    return []


def channel(name):
    found = kodi.call("PVR.GetChannels", {"channelgroupid": "allradio", "properties": ["thumbnail", "broadcastnow"]}).get("channels", [])
    return next((entry for entry in found if entry["label"] == name), {})


def page(value=""):
    """What the head of a folder's page says."""
    path, words = label("Container.FolderPath"), say()
    if not path:
        return
    if path.startswith(tag_music.SONGS):
        options = tag_music.options(path)
        heading = options.get("title") or group_name("tracks")
        wait_for(lambda: label("Container.FolderPath") != path or label(f"Container({ROWS}).NumItems") not in ("", "0"))
        if label("Container.FolderPath") != path:
            return
        first = f"Container({ROWS}).ListItemAbsolute({music_rows().start})"
        artist = label(f"{first}.Artist") if "albums" in options else ""
        cover = label(f"{first}.Art(thumb)") if "albums" in options else ""
        facts = music.facts("", int(label(f"Container({ROWS}).NumItems") or 0), label("Container.TotalTime"), words)
        tell(page_path=path, page_title=heading, page_station="", page_artist=artist, page_facts=facts, page_cover=cover, page_text="", page_songs="", page_collection="", left_music=path)
        return
    opened = kodi.home().getProperty("lm.station.open")
    station = music.station_of(path, station_overrides(), station_roots()) if path == opened or path.startswith(music.STATION) else ""
    entry = channel(station) if station else {}
    tell(**{f"left_{'radio' if station else 'music'}": path})
    if not station and folder_grid():
        give_focus(GRID)
        tell(page_path=path, page_title=music.path_title(path), page_station="", page_facts="", page_cover="",
             page_songs="", page_artist="", page_text="", page_collection="")
        return
    folder = xbmcvfs.translatePath(path)
    albums = Albums()
    direct = albums.access.allowed(folder)
    tracks, folders = music.contents(folder, albums.access) if direct else ([], [])
    files = [os.path.join(folder, name) for name in tracks]
    native_page = not direct and not path.startswith("plugin://")
    if native_page:
        wait_for(lambda: label("Container.FolderPath") != path or label(f"Container({ROWS}).NumItems") not in ("", "0"))
        if label("Container.FolderPath") != path:
            return
    native = listed_songs() if native_page else []
    native_folders = native_page and any(xbmc.getCondVisibility(f"Container({ROWS}).ListItemAbsolute({row}).IsFolder")
                                         for row in music_rows())
    artists = {song["artist"] for song in native}
    artist = "" if station else (albums.artist(files) if direct else (artists.pop() if len(artists) == 1 else ""))
    collection = bool(tracks and not station and not artist)
    tell(page_path=path, page_title=station or music.path_title(path), page_station=station, page_facts="", page_artist=artist,
         page_collection="1" if collection else "",
         page_songs="1" if station and (music.has_songs(tracks, folders) or native or native_folders) else "",
         page_text=entry.get("broadcastnow", {}).get("plot", "") if station else "",
         page_cover=entry.get("thumbnail") or (music.cover(folder, tracks, folders, albums.picture, albums.access) if direct else next((song["cover"] for song in native if song["cover"]), "")))
    albums.save()
    if station and not music.has_songs(tracks, folders) and not native and not native_folders:
        give_focus(LISTEN)
        return
    wait_for(lambda: label("Container.FolderPath") != path or not tracks or label(f"Container({ROWS}).NumItems") not in ("", "0"))
    if label("Container.FolderPath") != path:
        return
    tell(page_facts=music.facts("" if station or collection else label(f"Container({ROWS}).ListItemAbsolute({music_rows().start}).Year"), len(tracks) if direct else len(native), label("Container.TotalTime"), words))


def restore(owner=""):
    """Music or Radio picked from another destination shows the folder or the station page it was left on, its head written anew."""
    path = kodi.home().getProperty(f"lm.left.{owner}")
    tell(page_path="", music_files="")
    if owner == "radio":
        tell(station_open=path)
    chain = music.folder_chain(path, music_roots()) if owner == "music" and path and not path.startswith("plugin://") else []
    if not chain:
        xbmc.executebuiltin(f"ActivateWindow(Music,{quoted(path)},return)")
        return
    xbmc.executebuiltin(f'ActivateWindow(Music,"{music.ALBUMS}",return)')
    shown = music.ALBUMS
    for folder in chain:
        if not wait_for(lambda: xbmc.getCondVisibility("Window.IsActive(music)") and label("Container.FolderPath").rstrip("/") == shown.rstrip("/")):
            return
        xbmc.executebuiltin(f"Container.Update({quoted(folder)})")
        shown = folder
    wait_for(lambda: label("Container.FolderPath").rstrip("/") == shown.rstrip("/"))


def remember_source(title):
    kodi.home().setProperty("lm.now.from", title)


def queue_up(files, shuffled=False, source="", first=0, song_ids=None):
    """The first songs play while the rest is added. Something else that was played meanwhile keeps its queue."""
    if not files:
        return
    items = [{"songid": song_id} for song_id in song_ids] if song_ids is not None else queue_items(files)
    first = random.randrange(len(items)) if shuffled else first
    if xbmc.getCondVisibility("Player.HasAudio"):
        kodi.call("Player.Stop", {"playerid": PLAYER})
    kodi.call("Playlist.Clear", {"playlistid": QUEUE})
    added = FIRST_BATCH
    while added <= first:
        added += BATCH
    kodi.call("Playlist.Add", {"playlistid": QUEUE, "item": items[:added]})
    remember_source(source or kodi.home().getProperty("lm.page.title"))
    kodi.call("Player.Open", {"item": {"playlistid": QUEUE, "position": first}, "options": {"shuffled": False, **playback.shuffle_options(xbmc.getCondVisibility("Skin.HasSetting(shuffle_from_start)"))}})
    if shuffled:
        kodi.call("Player.SetShuffle", {"playerid": PLAYER, "shuffle": True})
        wait_for(lambda: xbmc.getCondVisibility("Playlist.IsRandom(music)"))
    token = os.urandom(8).hex()
    kodi.home().setProperty("lm.queue", token)
    for start in range(added, len(items), BATCH):
        grown = wait_for(lambda: label("Playlist.Length(music)") == str(start))
        if not grown or kodi.home().getProperty("lm.queue") != token:
            return
        kodi.call("Playlist.Add", {"playlistid": QUEUE, "item": items[start:start + BATCH]})
    keep("queue")


def queue_items(files):
    # Kodi adds both a library song and a raw item for an indexed file through Playlist.Add.
    indexed = kodi.call("AudioLibrary.GetSongs", {"properties": ["file"]}).get("songs", []) if xbmc.getCondVisibility("Library.HasContent(music)") else []
    by_path = {os.path.normpath(song["file"]): song["songid"] for song in indexed if song.get("file") and song.get("songid")}
    return [{"songid": by_path[os.path.normpath(file)]} if os.path.normpath(file) in by_path else {"file": file} for file in files]


def first_music_item(container):
    return int(label(f"Container({container}).ListItemAbsolute(0).Label") == "..")


def music_rows():
    """Kodi excludes the optional parent from NumItems but includes it in absolute positions."""
    first = first_music_item(ROWS)
    rows = int(label(f"Container({ROWS}).NumItems") or 0)
    return range(first, first + rows)


def audio_rows():
    tagged = label("Container.FolderPath").startswith(tag_music.SONGS)
    for row in music_rows():
        at = f"Container({ROWS}).ListItemAbsolute({row})"
        file = label(f"{at}.FileNameAndPath")
        if tagged:
            dbid = label(f"{at}.DBID")
            if file and dbid.isdigit() and int(dbid) > 0:
                yield at, file, int(dbid)
        elif music.is_audio(file):
            yield at, file, None


def listed_songs():
    """The tracks of the page as they stand in it, with the tags the list has read; Kodi would put a folder's files in an order of its own."""
    return [{"file": file, "title": label(f"{at}.Title"), "artist": label(f"{at}.Artist"), "album": label(f"{at}.Album"), "cover": label(f"{at}.Art(thumb)"), **({"songid": dbid} if dbid else {})} for at, file, dbid in audio_rows()]


def listed():
    return [file for _, file, _ in audio_rows()]


def folder_grid():
    return xbmc.getCondVisibility("Control.IsVisible(50) + Container.HasFolders") and not label("Container.FolderPath").startswith("plugin://")


def play_directory(shuffled):
    options = {"shuffled": shuffled}
    if shuffled:
        options.update(playback.shuffle_options(xbmc.getCondVisibility("Skin.HasSetting(shuffle_from_start)")))
    kodi.call("Player.Open", {"item": {"directory": label("Container.FolderPath"), "recursive": True, "media": "music"}, "options": options})


def play(how=""):
    """The folder on screen, in its order or shuffled: the queue is the page's list in page order, the shuffle mode of the queue does the mixing."""
    if folder_grid():
        remember_source(kodi.home().getProperty("lm.page.title"))
        play_directory(how == "shuffled")
        return
    if how != "shuffled":
        play_first()
        return
    path = label("Container.FolderPath")
    if path.startswith(tag_music.SONGS):
        tagged_selection(shuffled=True)
        return
    files = listed()
    if not files and not path.startswith("plugin://"):
        tracks = music.contents(xbmcvfs.translatePath(path), local_music_access())[0]
        files = [os.path.join(xbmcvfs.translatePath(path), name) for name in tracks]
    if files:
        queue_up(files, shuffled=True)
        return
    remember_source(kodi.home().getProperty("lm.page.title"))
    play_directory(True)


def play_first():
    """As if OK was pressed on the first track: Kodi then queues the rows with the tags it has already read, and the queue opens at once."""
    if label("Container.FolderPath").startswith(tag_music.SONGS):
        tagged_selection()
        return
    row = next((row for row in music_rows() if not xbmc.getCondVisibility(f"Container({ROWS}).ListItemAbsolute({row}).IsFolder")), None)
    if row is None:
        play_directory(False)
        return
    kodi.call("Player.SetShuffle", {"playerid": PLAYER, "shuffle": False})
    button = label("System.CurrentControlID")
    remember_source(kodi.home().getProperty("lm.page.title"))
    tell(starting="1")
    xbmc.executebuiltin(f"SetFocus({ROWS},{row},absolute)", True)
    xbmc.executebuiltin("Action(Select)", True)
    give_focus(button)
    kodi.home().clearProperty("lm.starting")


def play_all(value=""):
    """Every song in the current grouping in a random order."""
    path = label("Container.FolderPath")
    options = tag_music.options(path)
    if options.get("group") not in tag_music.GROUPS:
        access = local_music_access()
        if access.active():
            queue_up(music.own_songs(music_roots(), access), shuffled=True, source=say()["music"])
            return
        options = {"group": "tracks"}
    songs = tagged_songs(options)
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
        access = local_music_access()
        if access.allowed(folder):
            queue_up(music.folder_songs(folder, access), shuffled=how == "shuffled", source=title)
        else:
            remember_source(title)
            kodi.call("Player.Open", {"item": {"directory": folder, "recursive": True, "media": "music"}, "options": {"shuffled": how == "shuffled"}})


def shuffle(value=""):
    """On: the playing song goes first and Kodi's shuffle mixes the others behind it. Off: Kodi brings the order back and keeps the song."""
    if xbmc.getCondVisibility("Playlist.IsRandom(music)"):
        kodi.call("Player.SetShuffle", {"playerid": PLAYER, "shuffle": False})
        wait_for(lambda: not xbmc.getCondVisibility("Playlist.IsRandom(music)"))
        keep("queue")
        return
    kodi.call("Player.SetShuffle", {"playerid": PLAYER, "shuffle": True})
    wait_for(lambda: xbmc.getCondVisibility("Playlist.IsRandom(music)"))
    at = current_place()
    if at > 0:
        kodi.call("Playlist.Swap", {"playlistid": QUEUE, "position1": 0, "position2": at})
    keep("queue")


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
    return read_json("stations.json")


def native_music_files(folder, properties=None):
    params = {"directory": folder, "media": "music"}
    if properties:
        params["properties"] = properties
    result = kodi.call("Files.GetDirectory", params)
    return result.get("files", [])


def station_page(name):
    return music.station_page(name, station_overrides(), station_roots(), local_music_access(), native_music_files)


def open_station(name):
    """The marker tells the page that this folder is opened as the station's, not as one of the music library's."""
    folder = station_page(name)
    tell(station_open=folder, music_files="")
    xbmc.executebuiltin(f"ActivateWindow(Music,{quoted(folder)},return)")


def browse(title, current=""):
    return xbmcgui.Dialog().browse(0, title, "files", defaultt=current)


def choose_station_folder(name):
    overrides = station_overrides()
    chosen = browse(f"{say()['songs_folder']}: {name}", overrides.get(name) or music.songs_folder(name, overrides, station_roots(), local_music_access(), native_music_files))
    if chosen and music.slash(chosen) != music.slash(overrides.get(name, "")):
        write_json("stations.json", {**overrides, name: music.slash(chosen)})
        reopen_station(name)


def forget_station_folder(name):
    overrides = station_overrides()
    if overrides.pop(name, None) is not None:
        write_json("stations.json", overrides)
        reopen_station(name)


def reopen_station(name):
    folder = station_page(name)
    tell(station_open=folder)
    xbmc.executebuiltin(f"ReplaceWindow(Music,{quoted(folder)},return)")


def station_view():
    return ROWS if xbmc.getCondVisibility("Control.IsVisible(51)") else GRID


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
        xbmc.executebuiltin(f"Container.SetViewMode({target})", True)
        if not wait_for(lambda: station_view() == target):
            return
        xbmc.executebuiltin("Skin.SetBool(radio_list)" if target == ROWS else "Skin.Reset(radio_list)", True)
    xbmc.executebuiltin(f"SetFocus({target},{index},absolute)")


def about(value=""):
    """The page of the station that was focused in the list."""
    if name := label(f"Container({station_view()}).ListItem.ChannelName"):
        open_station(name)


def current_station():
    return label("MusicPlayer.ChannelName") if xbmc.getCondVisibility("PVR.IsPlayingRadio") else ""


def playing_folder():
    return "" if xbmc.getCondVisibility("PVR.IsPlayingRadio") else os.path.dirname(label("Player.FilenameAndPath"))


def open_sheet(kind):
    """The sheet stays the same window when a row opens another kind."""
    name = current_station() if kind == "now" else kodi.home().getProperty("lm.sheet.station")
    if kind == "now" and not name:
        tell(sheet_title=label("MusicPlayer.Title"))
    tell(sheet=kind, sheet_station=name)
    wanted = (f"{label('Skin.String(radio_sort)') or 'name'},{'desc' if label('Skin.String(radio_order)') == 'descending' else 'asc'}"
              if kind == "radio_sort" else label("Skin.String(music_sort)"))
    tab = label("Skin.String(music_tab)")
    groups = ()
    if kind == "tab":
        groups = [(group, group_name(group)) for group in GROUP_LABELS]
        if tab != "playlists":
            tab = tag_music.options(label("Container.FolderPath")).get("group", "folders")
    title, rows = music.sheet(kind, say(), wanted, name,
                              int(label("Window(home).Property(lm.sleep.minutes)") or 0) if xbmc.getCondVisibility(f"System.HasAlarm({music.SLEEP_ALARM})") else 0,
                              lambda flag: xbmc.getCondVisibility(f"Skin.HasSetting({flag})"), label("Skin.String(library_order)"), tab=tab, groups=groups,
                              manage=label("$LOCALIZE[31280]") if kind == "more" else "",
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
        if button not in {str(QUEUE_LIST), "811", "812"}:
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
        entry = {"kind": "page", "file": music.folder_of(path), "title": kodi.home().getProperty("lm.page.title")}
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
    tell(menu_row=label(f"Container({ROWS}).CurrentItem"), menu_file=entry["file"], menu_kind=entry["kind"],
         menu_title=entry["title"], menu_artist=label(f"Container({ROWS}).ListItem.Artist"), menu_album=label(f"Container({ROWS}).ListItem.Album"), menu_cover=label(f"Container({ROWS}).ListItem.Art(thumb)"),
         menu_folder="1" if entry["kind"] != "track" else "", menu_button=button)
    PAGE_SONGS[:] = listed_songs() if entry["kind"] == "page" else []
    tell(sheet="track", sheet_title=entry["title"])
    _, rows = music.sheet("track", say())
    kodi.show_sheet(SHEET, "sheet", rows, last=True)


def menu_songs():
    home = kodi.home()
    kind = home.getProperty("lm.menu.kind")
    if kind == "page":
        return list(PAGE_SONGS)
    if kind == "folder":
        folder = home.getProperty("lm.menu.file")
        access = local_music_access()
        if access.allowed(folder):
            songs = [{"file": file, **file_tags(file, access)} for file in music.folder_songs(folder, access)]
            return songs if access.active() else []
        return [{**song, "artist": ", ".join(song.get("artist", [])), "cover": song.get("thumbnail", "")}
                for song in tagged_songs({"group": "tracks"}) if (relative := tag_music.source_relative(song["file"], folder))
                and not any(part.startswith(".") for part in relative)]
    if kind == "tagged":
        options = tag_music.options(home.getProperty("lm.menu.file"))
        return [{**song, "artist": ", ".join(song.get("artist", [])), "cover": song.get("thumbnail", "")} for song in tag_music.sorted_tracks(tagged_songs(options), "", "albums" in options)]
    return [{"file": home.getProperty("lm.menu.file"), "title": home.getProperty("lm.menu.title"), "artist": home.getProperty("lm.menu.artist"),
             "album": home.getProperty("lm.menu.album"), "cover": home.getProperty("lm.menu.cover")}]


def file_tags(file, access=music.NO_ACCESS):
    """What the file's own tags say; without mutagen or a readable tag the song enters the queue untagged."""
    if not access.allowed(file):
        return {}
    try:
        import mutagen
    except ImportError:
        return {}
    try:
        found = mutagen.File(file, easy=True) or {}
    except (mutagen.MutagenError, OSError, ValueError):
        return {}
    return {**{key: (found.get(key) or [""])[0] for key in ("title", "artist", "album")}, "cover": music.embedded(file)}


def put(songs, position):
    """Songs into the queue with the tags that are known: Kodi reads a tag only when a song is played, and a queue entry without one shows no title."""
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
        playlist.add(song["file"], item, -1 if position is None else position + number)


def park(songs, at, seconds=0, paused=True):
    """Seek before pausing because Kodi can resume playback during a seek."""
    with SESSION_LOCK:
        files = [song["file"] for song in songs] if songs is not None else queued()
        if not 0 <= at < len(files):
            return
        open_at(songs, at, files[at], seconds, paused)


def open_at(songs, at, path, seconds, paused):
    muted = kodi.call("Application.GetProperties", {"properties": ["muted"]}).get("muted", False)
    kodi.call("Application.SetMute", {"mute": True})
    try:
        if songs is not None:
            kodi.home().clearProperty("lm.now.from")
            kodi.call("Playlist.Clear", {"playlistid": QUEUE})
            if all(song.keys() == {"file"} for song in songs):
                kodi.call("Playlist.Add", {"playlistid": QUEUE, "item": queue_items([song["file"] for song in songs])})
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
            kodi.call("Player.Seek", {"playerid": PLAYER, "value": {"time": {"hours": target // 3600, "minutes": target // 60 % 60, "seconds": target % 60, "milliseconds": 0}}})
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


def queued():
    items = kodi.call("Playlist.GetItems", {"playlistid": QUEUE, "properties": ["file"]}).get("items", [])
    return [item.get("file", "") for item in items]


def enqueue(songs, after_current):
    """Right after the current song or at the end; with nothing playing the songs wait paused on the first."""
    if not songs:
        return
    files = [song["file"] for song in songs]
    if xbmc.getCondVisibility("PVR.IsPlayingRadio"):
        waiting = int(label("Playlist.Length(music)") or 0)
        at = label("Window(home).Property(lm.queue.at)")
        if not waiting:
            put(songs, None)
            kodi.home().setProperty("lm.queue.at", "0")
        elif after_current and at.isdigit():
            put(songs, int(at) + 1)
        else:
            put(songs, None)
        keep("queue")
        return
    if not xbmc.getCondVisibility("Player.HasAudio") or label("Playlist.Length(music)") in ("", "0"):
        park(songs, 0)
        keep("queue")
        return
    at = kodi.call("Player.GetProperties", {"playerid": PLAYER, "properties": ["position"]}).get("position", 0)
    shuffled = xbmc.getCondVisibility("Playlist.IsRandom(music)")
    before = queued() if shuffled else []
    put(songs, at + 1 if after_current else None)
    if shuffled:
        wanted = queue.inserted(before, at + 1, files) if after_current else before + files
        for first, second in queue.swaps(queued(), wanted):
            kodi.call("Playlist.Swap", {"playlistid": QUEUE, "position1": first, "position2": second})
    keep("queue")


def queue_choice(what):
    if what == "play":
        play_row()
    elif what.startswith("remove:"):
        remove_row(int(what.partition(":")[2]))
    else:
        enqueue(menu_songs(), what == "next")


def queue_clear(value=""):
    """Clear queue keeps the song that plays; Kodi's own button would stop the music."""
    length = int(label("Playlist.Length(music)") or 0)
    if xbmc.getCondVisibility("PVR.IsPlayingRadio") or not xbmc.getCondVisibility("Player.HasAudio"):
        kodi.call("Playlist.Clear", {"playlistid": QUEUE})
        keep("queue")
        return
    for place in queue.upcoming(length, current_place()):
        kodi.call("Playlist.Remove", {"playlistid": QUEUE, "position": place})
    keep("queue")


def remove_row(row):
    """Kodi refuses to remove the song that plays, so the player moves on first and the old place goes after."""
    length = int(label("Playlist.Length(music)") or 0)
    if not 0 <= row < length:
        return
    if xbmc.getCondVisibility("PVR.IsPlayingRadio"):
        at = waiting_place(length)
        removing_waiting = row == at
        removed = kodi.call("Playlist.Remove", {"playlistid": QUEUE, "position": row})
        if removed == "OK":
            at = queue.remaining_place(length, row, at)
            tell(queue_at=str(at) if at >= 0 else "")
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


def move_row(delta, button="50"):
    length = int(label("Playlist.Length(music)") or 0)
    row = int(label(f"Container({QUEUE_LIST}).CurrentItem") or 0) - 1
    target = row + int(delta)
    if 0 <= row < length and 0 <= target < length:
        radio = xbmc.getCondVisibility("PVR.IsPlayingRadio")
        at = waiting_place(length) if radio else None
        xbmc.executebuiltin("Action(MoveItemUp)" if target < row else "Action(MoveItemDown)", True)
        if int(label(f"Container({QUEUE_LIST}).CurrentItem") or 0) != target + 1:
            return
        if radio:
            tell(queue_at=str(queue.swapped_place(at, row, target)))
        keep("queue")
        row = target
    if button != "50":
        give_focus("812" if row == 0 else "811" if row == length - 1 else button)


def park_last(value=""):
    """The queue has run out: the last song stays, paused at its start."""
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
    quick = button == ROWS and xbmc.getCondVisibility("!Skin.HasSetting(no_quick_jumps) + Integer.IsGreater(Container(51).CurrentItem,1)")
    root = set(options) == {"group"} and options["group"] in tag_music.GROUPS
    folder = (path and not path.startswith("plugin://") and path != kodi.home().getProperty("lm.station.open")
              and not kodi.home().getProperty("lm.music.files")) or (path.startswith(music.ALBUMS) and "path" in options)
    page_back = (button < 8000 or button == 9980) and not quick
    if folder and button != 52 and page_back:
        xbmc.executebuiltin("Action(ParentDir)")
        return
    xbmc.executebuiltin("Action(PreviousMenu)" if root and page_back else "Action(Back)")


def tagged_selection(file="", shuffled=False):
    entries = [(path, dbid) for _, path, dbid in audio_rows()]
    files = [path for path, _ in entries]
    if not files or file and file not in files:
        return False
    queue_up(files, first=files.index(file) if file else 0, shuffled=shuffled, song_ids=[dbid for _, dbid in entries])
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
    if control == str(ROWS) and label("Container.FolderPath").startswith(tag_music.SONGS):
        if not tagged_selection(label(f"Container({ROWS}).ListItem.FileNameAndPath")):
            xbmc.executebuiltin("Action(Select)")
        return
    native_grid = control == str(GRID) and folder_grid()
    song = (control == str(ROWS) or native_grid) and not xbmc.getCondVisibility(f"Container({control}).ListItem.IsFolder")
    if song and xbmc.getCondVisibility("Playlist.IsRandom(music)"):
        if xbmc.getCondVisibility("Player.HasAudio"):
            kodi.call("Player.SetShuffle", {"playerid": PLAYER, "shuffle": False})
        else:
            xbmc.executebuiltin("PlayerControl(RandomOff)", True)
    if control == str(ROWS) or song:
        remember_source(kodi.home().getProperty("lm.page.title"))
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
        remember_source(home.getProperty("lm.menu.title"))
        kodi.call("Player.Open", {"item": {"directory": home.getProperty("lm.menu.file"), "recursive": True, "media": "music"}, "options": {"shuffled": False}})
        return
    row = int(home.getProperty("lm.menu.row") or 1) - 1
    if label("Container.FolderPath").startswith(tag_music.SONGS):
        tagged_selection(home.getProperty("lm.menu.file"))
        return
    kodi.call("Player.SetShuffle", {"playerid": PLAYER, "shuffle": False})
    remember_source(home.getProperty("lm.page.title"))
    tell(starting="1")
    xbmc.executebuiltin(f"SetFocus({ROWS},{row},absolute)", True)
    xbmc.executebuiltin("Action(Select)", True)
    give_focus(home.getProperty("lm.menu.button") or ROWS)
    home.clearProperty("lm.starting")


def rearrange(**change):
    field, descending = music.sort_of(label("Skin.String(music_sort)"))
    field, descending = change.get("field", field), change.get("descending", descending)
    order = f"{field},{'desc' if descending else 'asc'}"
    xbmc.executebuiltin(f'Skin.SetString(music_sort,"{order}")', True)
    xbmc.executebuiltin("Container.Refresh")
    if label("Container.FolderPath").startswith(tag_music.SONGS):
        give_focus(SORT_CHIPS[field])
        return
    wait_for(lambda: label(f"Container({GRID}).ListItemAbsolute({first_music_item(GRID)}).Property(order)") == order)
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
        xbmc.executebuiltin(f"Container.SetViewMode({view})", True)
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
    path = tag_music.address(name) if name in tag_music.GROUPS else music.ALBUMS
    if name == "playlists":
        area_library.playlists_tab("music")
        xbmc.executebuiltin("Skin.SetString(music_tab,playlists)", True)
    else:
        xbmc.executebuiltin("Skin.Reset(music_tab)", True)
    if label("Container.FolderPath").rstrip("/") != path:
        xbmc.executebuiltin(f'Container.Update("{path}",replace)')
        if not wait_for(lambda: label("Container.FolderPath").rstrip("/") == path):
            return
    give_focus(512)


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
    """A station started: the place of the waiting queue is the one the session kept."""
    with SESSION_LOCK:
        if not xbmc.getCondVisibility("PVR.IsPlayingRadio"):
            return
        kept = read_session()
        waiting = int(label("Playlist.Length(music)") or 0)
        at = kept[1] if kept and kept[1] < waiting else 0
        kodi.home().setProperty("lm.queue.at", str(at) if waiting else "")


def waiting_place(length):
    value = kodi.home().getProperty("lm.queue.at")
    return min(int(value) if value.isdigit() else 0, length - 1)


def resume_waiting(value=""):
    with SESSION_LOCK:
        files = queued()
        at = int(value) if value else waiting_place(len(files))
        if not 0 <= at < len(files):
            return
        kept = read_session()
        seconds = kept[2] if kept and kept[1] == at and kept[0][at] == files[at] else 0
        park(None, at, seconds, paused=False)


def queue_select(value=""):
    area_library.once(select_queue_row)


def select_queue_row():
    if label("System.CurrentControlID") == str(QUEUE_LIST) and (xbmc.getCondVisibility("PVR.IsPlayingRadio") or not xbmc.getCondVisibility("Player.HasAudio")):
        row = int(label(f"Container({QUEUE_LIST}).CurrentItem") or 0) - 1
        if row >= 0:
            resume_waiting(str(row))
            return
    xbmc.executebuiltin("Action(Select)", True)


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
     "folder": lambda: xbmc.executebuiltin(f"ActivateWindow(Music,{quoted(music.slash(playing_folder()))},return)"),
     "queue": lambda: queue_choice(value),
     "station": lambda: choose_station_folder(name) if value == "folder" else forget_station_folder(name),
     "refresh": refresh}[what]()


def refresh():
    """Kodi keeps a loaded picture while a card uses it, so a replaced folder.jpg shows only after the skin has let go of it."""
    path = label("Container.FolderPath")
    group = tag_music.options(path).get("group")
    tagged = group in tag_music.GROUPS
    if tagged:
        kodi.home().setProperty("lm.music.refresh", path)
    if not xbmc.getCondVisibility("Library.IsScanningMusic"):
        roots = library_folders.selected("music")
        if roots:
            if not tagged:
                kodi.home().setProperty("lm.music.refresh", "pending")
            if not scan_selected_music(roots, 0):
                music_scanned()
        else:
            directory = label("Skin.String(music_root)")
            params = {"directory": music.slash(directory), "showdialogs": False} if directory else {"showdialogs": False}
            started = kodi.call("AudioLibrary.Scan", params)
            if tagged and started != "OK":
                music_scanned()
    if tagged:
        return
    if path.startswith(music.ALBUMS) and not group and drop_replaced_textures(local_covers(albums_tiles(music.folder_of(path), Albums()))):
        xbmc.executebuiltin("ReloadSkin()")
        return
    xbmc.executebuiltin("Container.Refresh")


def scan_selection_key(roots):
    return hashlib.sha256(json.dumps(roots).encode()).hexdigest()


def scan_selected_music(roots, start):
    home = kodi.home()
    key = scan_selection_key(roots)
    for index in range(start, len(roots)):
        home.setProperty("lm.music.scan.next", f"{key}:{index + 1}")
        if kodi.call("AudioLibrary.Scan", {"directory": roots[index], "showdialogs": False}) == "OK":
            return True
    home.clearProperty("lm.music.scan.next")
    return False


def music_scanned(value=""):
    home = kodi.home()
    pending = home.getProperty("lm.music.scan.next")
    home.clearProperty("lm.music.scan.next")
    if pending:
        key, _, position = pending.partition(":")
        roots = library_folders.selected("music")
        if position.isdigit() and key == scan_selection_key(roots) and scan_selected_music(roots, int(position)):
            return
    path = home.getProperty("lm.music.refresh")
    home.clearProperty("lm.music.refresh")
    if path and path == label("Container.FolderPath") and xbmc.getCondVisibility("Window.IsActive(music)"):
        xbmc.executebuiltin("Container.Refresh")


def now(value=""):
    """Once per track while the playing screen or the queue is open: the blurred cover behind it and where the track comes from."""
    path, folder, name = label("Player.FilenameAndPath"), playing_folder(), current_station()
    picture = label("Player.Art(thumb)") or label("Player.Icon")
    if not picture.startswith("image://") and not os.path.isabs(picture):
        picture = music.cover(folder, access=local_music_access()) if folder else ""
    named = name or kept_source(path) or music.path_title(folder)
    tell(now_path=path, now_source=say()["from"].format(named) if name or folder else "", now_blur=blur(picture) if picture else "")


def kept_source(path):
    """Where the queue was loaded from, while the playing song belongs to that queue."""
    source = kodi.home().getProperty("lm.now.from")
    return source if source and path in queued() else ""


def session_file():
    return Path(xbmcvfs.translatePath(DATA)) / "session.json"


def read_session():
    try:
        kept = playback.restored(session_file().read_text(encoding="utf-8"))
    except OSError:
        return None
    if kept and not all(music.session_safe(name) for name in kept[0]):
        music_forget()
        return None
    return kept


def keep(value="", reset=False):
    """The queue and its current place, for the next start."""
    with SESSION_LOCK:
        radio = xbmc.getCondVisibility("PVR.IsPlayingRadio")
        audio = xbmc.getCondVisibility("Player.HasAudio")
        if value != "queue" and (radio or not audio):
            return
        path = label("Player.FilenameAndPath")
        size, position = label("Playlist.Length(music)"), label("Playlist.Position(music)")
        length = int(size or 0)
        result = kodi.call("Playlist.GetItems", {"playlistid": QUEUE, "properties": ["file"], "limits": {"start": 0, "end": playback.QUEUE_MAX}})
        if "items" not in result and result.get("limits", {}).get("total") != 0:
            return
        items = result.get("items", [])
        files = [item["file"] for item in items if item.get("file")]
        if not all(music.session_safe(name) for name in files) or audio and not radio and not music.session_safe(path):
            music_forget()
            return
        kept = read_session()
        seconds = 0
        if radio or not audio:
            at = waiting_place(length)
            if not reset and kept and 0 <= at < len(files) and kept[0][kept[1]] == files[at]:
                seconds = kept[2]
        else:
            properties = kodi.call("Player.GetProperties", {"playerid": PLAYER, "properties": ["position", "time", "totaltime"]})
            at = properties.get("position", -1)
            seconds = playback.bookmark(playback.clock_seconds(properties.get("time", {})), playback.clock_seconds(properties.get("totaltime", {})))
            if xbmc.getCondVisibility("PVR.IsPlayingRadio") or label("Player.FilenameAndPath") != path:
                return
        if not files and value != "queue" and music.is_audio(path):
            files, at = [path], 0
        if not files:
            music_forget()
            kodi.home().clearProperty("lm.queue.at")
            return
        if radio and at >= 0:
            tell(queue_at=str(at))
        if 0 <= at < len(files):
            if audio and not radio and files[at] != path:
                return
            if kept != (files, at, seconds):
                file = session_file()
                file.parent.mkdir(parents=True, exist_ok=True)
                temporary = file.with_suffix(".tmp")
                temporary.write_text(playback.session(files, at, seconds), encoding="utf-8")
                temporary.replace(file)
        if audio and not radio:
            tell(session=path, session_length=size, session_position=position, session_seconds=str(seconds), session_next=str(seconds + playback.SESSION_INTERVAL))


def music_forget(value=""):
    """Close in the bar: the stopped queue is not brought back at the next start."""
    with SESSION_LOCK:
        file = session_file()
        file.unlink(missing_ok=True)
        file.with_suffix(".tmp").unlink(missing_ok=True)
        kodi.home().clearProperty("lm.session")
        kodi.home().clearProperty("lm.session.length")
        kodi.home().clearProperty("lm.session.position")
        kodi.home().clearProperty("lm.session.seconds")
        kodi.home().clearProperty("lm.session.next")


def resume_session():
    """At the start of the service: the last queue comes back paused, unless something plays or the setting is off."""
    session_file().with_suffix(".tmp").unlink(missing_ok=True)
    kept = read_session()
    if not xbmc.getCondVisibility("Skin.HasSetting(resume_music)"):
        xbmc.log("script.lexmedia: music session restore disabled", xbmc.LOGINFO)
        return
    if xbmc.getCondVisibility("Player.HasMedia"):
        xbmc.log("script.lexmedia: music session restore skipped during playback", xbmc.LOGINFO)
        return
    if kept is None:
        xbmc.log("script.lexmedia: no saved music session to restore", xbmc.LOGINFO)
        return
    files, at, seconds = kept
    xbmc.log("script.lexmedia: restoring saved music session", xbmc.LOGINFO)
    park([{"file": name} for name in files], at, seconds)


def blur(picture):
    folder = Path(xbmcvfs.translatePath(DATA)) / "blurs"
    file = folder / f"{hashlib.sha1(picture.encode()).hexdigest()}.png"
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


PAGES = {"albums": albums_page, "tagtracks": tagged_tracks, "station": station_list}
def radio_builtin():
    wanted = xbmc.getCondVisibility("Skin.HasSetting(radio_favourites)")
    groups = startup.channel_groups(RADIO_GROUPS, xbmcvfs.listdir(RADIO_GROUPS)[0]) if wanted else []
    return startup.channels_window("RadioChannels", groups, wanted)


def radio(value=""):
    xbmc.executebuiltin(radio_builtin())


SWITCH_CHIPS = {"music": ("music", "511"), "radio": ("radiochannels", "521")}
def switch(name):
    """Music or Radio chosen in the library sheet: the window opens with the focus on its library chip, where the sheet was opened from."""
    window, chip = SWITCH_CHIPS[name]
    xbmc.executebuiltin(radio_builtin() if name == "radio" else f"ActivateWindow(Music,{music.ALBUMS},return)")
    area_library.settle_on(window, chip)


COMMANDS = {"music_restore": restore, "radio": radio, "switch": switch, "radio_sort_apply": radio_sort_apply,"music_page": page, "music_play": play, "music_all": play_all, "music_shuffle": shuffle, "music_listen": listen, "music_about": about,
            "music_sheet": open_sheet, "music_menu": open_menu, "music_pick": pick, "music_now": now, "music_keep": keep, "music_scanned": music_scanned,
            "radio_view": radio_view, "radio_back": radio_back, "radio_preview": radio_preview,
            "music_tab_sync": music_tab_sync, "music_wait": music_wait, "sleep_end": sleep_end, "music_forget": music_forget,
            "queue_clear": queue_clear, "queue_move": move_row, "music_park": park_last, "music_ok": ok, "music_back": music_back,
            "queue_select": queue_select, "music_resume_waiting": resume_waiting, "music_folder_play": play_folder}
