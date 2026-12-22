"""Rare libraries, devices and queries of the music search. Not here, because Kodi cannot give them: the same song number twice (it is the
primary key), and an error because a scan has locked the library (Kodi waits for the lock, so the answer only comes late)."""
import errno
import ntpath
from pathlib import Path
from types import SimpleNamespace

import pytest

from fake_kodi_library import CHANGES, FakeKodi
from test_kodi_skin_search_visibility import area, menu  # noqa: F401
from test_music_names import SCOPE, names, song  # noqa: F401

from lexmedia import music_names, profile_files, tag_music

HEBREW = "שיר 42 ירוק"
REAL_FILE = profile_files.NamedTemporaryFile


def shown(area, kind):  # noqa: F811
    """The names of a kind on screen."""
    return [area.props[f"r.{row}.name"] for row in range(area.module.search.ROWS) if area.props.get(f"r.{row}.kind") == kind]


def searched(area, typed):  # noqa: F811
    area.field[0] = typed
    area.module.find()
    assert area.props["q.done"] == typed
    return shown(area, "song")


# the library

@pytest.mark.parametrize("changes", [{}, dict.fromkeys(CHANGES, "")], ids=["empty", "never scanned"])
def test_a_library_without_songs_has_a_file_that_is_kept(area, changes):  # noqa: F811
    area.library.songs = []
    area.library.changes.update(changes)
    area.module.find("open")
    area.module.build_names()
    area.module.find("open")
    assert area.builtins == [area.module.BUILD_NAMES] and area.module.NAMES_READY
    assert not {"artists", "albums", "songs"} & set(area.props["q.kinds"].split())


@pytest.mark.parametrize("part, songs, albums, artists", [
    ({"title": ""}, [], [1], [1]), ({"album": "", "albumid": 0}, [1], [], [1]), ({"artist": [""], "artistid": [1]}, [1], [1], []),
    ({"title": "", "album": "", "albumid": 0, "artist": [""], "artistid": [1]}, [], [], []), ({"artist": [], "artistid": []}, [], [], []),
    ({"title": "???"}, [1], [1], [1]), ({"title": "🎈"}, [1], [1], [1])],
    ids=["no title", "no album", "no artist", "nothing", "not even an empty artist", "signs", "emoji"])
@pytest.mark.parametrize("ready", [True, False], ids=["file", "kodi"])
def test_a_song_with_a_part_missing_is_found_by_the_others(area, ready, part, songs, albums, artists):  # noqa: F811
    """A row without a name would be an empty line on screen. Without a file Kodi looks for songs by title only. Kodi neither shows nor plays
    a song that has no artist at all, not even an empty one."""
    module = area.module
    area.library.songs = [{**song(1, "Owl Kettle", "Owl Foxes", "Owl Album", albumid=1, number=1), **part}, song(2, "Teapot")]
    if ready:
        module.build_names()
    assert module.NAMES_READY == ready
    area.field[0] = "owl"
    results = module.found_for("owl")
    found = {kind: [item[module.DETAILS[kind][1]] for item in results[kind]] for kind in module.MUSIC}
    if not ready and part.get("title"):
        songs = []
    assert (found["songs"], found["albums"], found["artists"]) == (songs, albums, artists)


def test_several_artists_and_equal_names(names):  # noqa: F811
    duet = {**song(1, "Kettle", albumid=1, album="Greatest"), "artist": ["Paper Foxes", "The Owls"], "artistid": [11, 12]}
    names.write([duet, song(2, "Teapot", "The Owls", "Greatest", number=22, albumid=2)])
    assert names.find("owls") == {"songs": [1, 2], "albums": [1, 2], "artists": [12, 22]}
    assert names.find("foxes owls kettle")["songs"] == [1] and names.find("greatest")["albums"] == [1, 2]


def test_an_artist_with_very_many_songs_is_one_result(names, monkeypatch):  # noqa: F811
    monkeypatch.setattr(tag_music, "BLOCK", 5000)
    names.write([song(number, f"Kettle {number}", "The Owls", "Teapots", number=7, albumid=number // 5000) for number in range(5000, 25000)])
    assert names.find("owls")["artists"] == [7] and names.find("teapots")["albums"] == [1, 2, 3, 4]
    assert names.find("kettle 24999")["songs"] == [24999]


@pytest.mark.parametrize("title, typed", [
    ("Green\tKettle", "green kettle"), ("Green\r\nKettle\n", "green kettle"), ("Green\0Kettle", "green kettle"), ("Green\x07\x1f\x7f\x85Kettle", "green kettle"),
    ("Green \udcff\ud800 Kettle", "green kettle"), ("Kettle " + "very " * 2000 + "green", "kettle very"), ("k" * 10000, "K" * 1000),
    (HEBREW, HEBREW), (HEBREW, HEBREW[4:]), (f"\u202b{HEBREW}\u202c", HEBREW)],
    ids=["tab", "newline", "NUL", "control", "surrogates", "long", "one long word", "right to left", "its end", "marked right to left"])
def test_any_letters_go_into_the_file_and_back(names, title, typed):  # noqa: F811
    """Kodi hands over tags that are not valid UTF-8 as lone surrogates."""
    names.write([song(1, "Teapot", title, title), song(2, title), song(3, "Teapot")])
    assert names.find(typed) == {"songs": [2, 1], "albums": [1], "artists": [1]}
    assert names.find("teapot")["songs"] == [1, 3]


@pytest.mark.parametrize("songs, meanwhile, found, whole", [
    (9, lambda library: library.songs.extend(song(number, f"Cat {number}") for number in (10, 11)), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], True),
    (9, lambda library: library.songs.__delitem__(slice(0, 2)), [1, 2, 3, 6, 7, 8, 9], True),
    (9, lambda library: library.songs.clear(), [1, 2, 3], True),
    (9, lambda library: setattr(library, "call", lambda method, params: {}), None, False)], ids=["grows", "shrinks", "is emptied", "fails"])
def test_a_library_that_changes_while_it_is_read_is_read_again_next_time(area, monkeypatch, songs, meanwhile, found, whole):  # noqa: F811
    module, library = area.module, area.library
    monkeypatch.setattr(tag_music, "BLOCK", 3)
    library.songs = [song(number, f"Cat {number}") for number in range(1, songs + 1)]
    answer = library.call

    def answers(blocks):
        yield next(blocks)
        meanwhile(library)
        yield from blocks

    with monkeypatch.context() as during:
        during.setattr(module, "unhurried", answers)
        module.build_names()
    library.call = answer
    assert module.names_file().exists() == whole
    assert not found or music_names.find(module.names_file(), "cat", lambda: False)["songs"] == found
    module.find("open")
    assert area.builtins == [module.BUILD_NAMES]
    module.build_names()
    assert module.check_names()
    assert music_names.find(module.names_file(), "cat", lambda: False)["songs"] == [one["songid"] for one in library.songs]


MUSIC, BOOKS, SHARE = "/media/music/", "/media/books/", "smb://someone:secret@nas/music/"
WINDOWS_MUSIC, WINDOWS_BOOKS = "C:\\Music\\", "\\\\nas\\books\\"


@pytest.mark.parametrize("scope, files, kept", [
    (((), ()), ["http://server/1", f"{MUSIC}2.mp3"], [1, 2]),
    (((), (MUSIC, BOOKS)), [f"{MUSIC}1.mp3", f"{BOOKS}2.mp3", "http://server/3", "plugin://plugin.video.server/4"], [3, 4]),
    (((SHARE,), ()), [f"{SHARE}1.mp3", f"{SHARE}.trash/2.mp3", "smb://nas/music/3.mp3"], [1, 3]),
    (((MUSIC,), (SHARE,)), [f"{SHARE}1.mp3", f"{MUSIC}2.mp3"], [2]),
    (((WINDOWS_MUSIC,), (WINDOWS_BOOKS,)), ["C:\\Music\\1.mp3", "C:/Music/2.mp3", "c:\\music\\3.mp3", "C:\\Music\\.trash\\4.mp3", "C:/Music/.trash/5.mp3",
                                            "\\\\nas\\books\\6.mp3", "//nas/books/7.mp3", "D:\\8.mp3"], [1, 2, 3, 8])],
    ids=["no source", "every source left out", "login", "source with a login left out", "Windows"])
def test_the_file_has_the_songs_of_the_chosen_folders(names, monkeypatch, scope, files, kept):  # noqa: F811
    if scope[0] == (WINDOWS_MUSIC,):
        monkeypatch.setattr(tag_music, "os", SimpleNamespace(path=ntpath, sep="\\", pardir=".."))
    names.write([song(number, "Cat", file=file) for number, file in enumerate(files, 1)], scope)
    assert names.find("cat")["songs"] == kept
    assert b"secret" not in names.path.read_bytes()


# the device

def test_the_profile_folder_can_have_any_name(area, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(area.module.xbmcvfs, "translatePath", lambda path: f"{tmp_path}/Профиль Ünï [1] 音楽/addon data/")
    area.module.build_names()
    area.module.build_names()
    assert area.module.NAMES_READY and searched(area, "cat") == ["Cat song"]
    assert [path.name for path in tmp_path.rglob("*") if path.is_file()] == [music_names.FILE]


@pytest.mark.parametrize("content", [
    lambda whole: b"", lambda whole: bytes(len(whole)), lambda whole: whole[:len(whole) // 2], lambda whole: whole[:whole.index(b"\n") + 1],
    lambda whole: b"1" + whole[1:], lambda whole: b'{"format": 1, "songs": 1}\ns8:0000\tcat song\tcat\n.\n'],
    ids=["empty", "zeros", "half", "first line only", "older format", "format of the first builds"])
def test_a_file_spoiled_by_a_power_cut_is_built_again(area, content):  # noqa: F811
    module = area.module
    module.build_names()
    whole = module.names_file().read_bytes()
    module.names_file().write_bytes(content(whole))
    module.find("open")
    assert not module.NAMES_READY and area.builtins == [module.BUILD_NAMES] and shown(area, "song") == ["Cat song"]
    module.build_names()
    assert module.names_file().read_bytes() == whole and module.NAMES_READY


def test_a_folder_in_the_place_of_the_file_only_leaves_the_search_to_kodi(area):  # noqa: F811
    """Nothing makes such a folder, so it is not removed."""
    area.module.names_file().mkdir()
    for _ in range(3):
        area.module.find("open")
        area.module.build_names()
    assert searched(area, "cat song") == ["Cat song"] and not area.module.NAMES_READY
    assert list(area.module.names_file().parent.iterdir()) == [area.module.names_file()]


class Full:
    """A file on a disk that is full after the first piece."""

    def __init__(self, file):
        self.file, self.name, self.pieces = file, file.name, 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.file.close()

    def write(self, piece):
        self.pieces += 1
        if self.pieces > 1:
            raise OSError(errno.ENOSPC, "No space left on device")
        self.file.write(piece)


def refused(*_, **__):
    raise PermissionError(errno.EACCES, "Permission denied")


@pytest.mark.parametrize("older", [True, False], ids=["with an older file", "without a file"])
@pytest.mark.parametrize("temporary", [lambda **asked: Full(REAL_FILE(**asked)), refused], ids=["disk full", "no right to write"])
def test_a_file_that_cannot_be_written_leaves_nothing_behind(area, monkeypatch, temporary, older):  # noqa: F811
    module = area.module
    if older:
        module.build_names()
        area.library.changes["songslastadded"] = "2026-05-05 10:00:00"
    monkeypatch.setattr(profile_files, "NamedTemporaryFile", temporary)
    for _ in range(5):
        module.find("open")
        module.build_names()
        assert module.NAMES_READY == older and not module.NAMES_LOCK.locked()
    assert searched(area, "cat song") == ["Cat song"]
    assert [path.name for path in module.names_file().parent.iterdir()] == [music_names.FILE] * older


def test_a_file_that_cannot_be_read_leaves_the_search_to_kodi(area, monkeypatch):  # noqa: F811
    module = area.module
    module.build_names()
    monkeypatch.setattr(Path, "open", refused)
    module.find("open")
    assert not module.NAMES_READY and searched(area, "cat song") == ["Cat song"]
    assert area.builtins == [module.BUILD_NAMES]


@pytest.mark.parametrize("playing, waits", [("Player.HasAudio", 0), ("Player.HasVideo", 1)])
def test_only_a_video_stops_the_building(area, monkeypatch, playing, waits):  # noqa: F811
    module, over, paused = area.module, [playing], []
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: condition in over)
    monkeypatch.setattr(module.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=lambda seconds: seconds == module.NAMES_VIDEO_PAUSE_S and (paused.append(1) or over.clear())))
    module.build_names()
    assert module.NAMES_READY and len(paused) == waits


def test_a_file_finished_under_another_skin_is_only_kept(area, monkeypatch):  # noqa: F811
    """With another skin, or in another profile, the search window is closed. A change of the profile ends the script like Kodi itself does."""
    module = area.module
    module.find()
    shown_before = dict(area.props)
    monkeypatch.setattr(module, "search_open", lambda: False)
    module.build_names()
    assert module.NAMES_READY and area.props == shown_before and not area.builtins


# the query

TITLES = ["100% Kettle", "Kettle's \"Blue\" Side", "Kettle_One", "Back\\Slash", "[Live] *Star*", "Room 42", "蓝", "蓝色", "ネコ", "🎈", "Teapot (Part 2)"]


@pytest.mark.parametrize("ready", [True, False], ids=["file", "kodi"])
@pytest.mark.parametrize("typed, found", [
    ("   ", []), ("k" * 1000, []), ("Ж" * 1000, []), ("%", TITLES[:1]), ("_", ["Kettle_One"]), ("'", ["Kettle's \"Blue\" Side"]), ('"', ["Kettle's \"Blue\" Side"]),
    ("\\", ["Back\\Slash"]), ("[", ["[Live] *Star*"]), ("*", ["[Live] *Star*"]), ("(", TITLES[-1:]), ("%%", []), ("' OR 1=1 --", []), ("Room 42 ", ["Room 42"]),
    ("蓝", ["蓝", "蓝色"]), ("ネ", ["ネコ"]), ("🎈", ["🎈"]), ("[Live] *Star*", ["[Live] *Star*"])])
def test_unusual_queries_find_what_they_say(area, ready, typed, found):  # noqa: F811
    area.library.songs = [song(number, title) for number, title in enumerate(TITLES, 1)]
    if ready:
        area.module.build_names()
    assert searched(area, typed) == found


@pytest.mark.parametrize("typed, found", [("room\t42", ["Room 42"]), ("４２", ["Room 42"]), ("ＲＯＯＭ ４２", ["Room 42"]), ("live star", ["[Live] *Star*"])])
def test_the_file_also_finds_other_ways_to_write(area, typed, found):  # noqa: F811
    area.library.songs = [song(number, title) for number, title in enumerate(TITLES, 1)]
    area.module.build_names()
    assert searched(area, typed) == found


@pytest.mark.parametrize("ready", [True, False], ids=["file", "kodi"])
@pytest.mark.parametrize("texts", [["c", "ca", "cat", "ca", "cat"], ["cat", "cats", "cat"], ["cat", ""], ["cat", "", "cat"], ["cat ", "cat"], ["", "cat", "song"]])
def test_the_last_text_is_the_one_shown(area, monkeypatch, texts, ready):  # noqa: F811
    """The text changes every time the search looks at it, asks Kodi or rests."""
    module = area.module
    if ready:
        module.build_names()
    left = [*texts]
    area.field[0] = left.pop(0)

    def type_on(*_):
        if left:
            area.field[0] = left.pop(0)

    monkeypatch.setattr(module.xbmc, "sleep", type_on)
    described = module.described
    monkeypatch.setattr(module, "described", lambda *asked: type_on() or described(*asked))
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: condition == "Window.IsActive(1107)" or condition == module.SEARCH_TIMER and bool(left))
    module.find()
    assert area.props["q.done"] == texts[-1] and shown(area, "song") == (["Cat song"] if texts[-1] else [])


def test_a_field_cleared_while_the_file_is_built_stays_empty(area):  # noqa: F811
    module = area.module
    searched(area, "cat")
    searched(area, "")
    module.build_names()
    assert module.NAMES_READY and area.props["q.done"] == "" and not area.props["r.0.name"]


@pytest.mark.parametrize("kind", ["song", "episode", "movie", "tvshow", "artist", "album", "channel"])
def test_ok_on_an_item_that_has_just_gone_does_no_harm(area, monkeypatch, kind):  # noqa: F811
    module = area.module
    module.find()
    row = next(row for row in range(module.search.ROWS) if area.props[f"r.{row}.kind"] == kind)
    for items in (area.library.songs, area.library.stations, *area.library.video.values()):
        items.clear()
    monkeypatch.setattr(module.kodi, "ask", lambda method, params: (area.library.call(method, params), "Invalid params."))
    monkeypatch.setattr(module, "give_focus", lambda page, focus: None)
    monkeypatch.setattr(module, "focused", lambda: [1000, 0])
    module.result(str(row))
    assert not [command for command in area.builtins if command.startswith("PlayMedia")]
    assert kind not in ("movie", "tvshow") or area.props["p.failed"]


def crowd(area):  # noqa: F811
    """Sixty items of every kind, all with "Cat" in their name."""
    library = area.library
    first = {kind: items[0] for kind, items in library.video.items()}
    for kind, field in (("Movie", "movieid"), ("TVShow", "tvshowid"), ("Episode", "episodeid")):
        library.video[kind][:] = [{**first[kind], field: number, "title": f"Cat {kind} {number}", "cast": [{"name": f"Cat Person {kind} {number}"}]} for number in range(1, 61)]
    library.stations[:] = [{"channelid": number, "label": f"Cat FM {number}"} for number in range(1, 61)]
    library.songs[:] = [song(number, f"Cat Song {number}", f"Cat Band {number}", f"Cat Album {number}") for number in range(1, 61)]


@pytest.mark.parametrize("ready", [True, False], ids=["file", "kodi"])
def test_very_many_hits_in_every_kind_fill_the_rows_and_no_more(area, ready):  # noqa: F811
    module = area.module
    crowd(area)
    if ready:
        module.build_names()
    module.find()
    assert area.props["q.kinds"].split() == list(module.search.KINDS)
    rows = [area.props[f"r.{row}.kind"] for row in range(module.search.ROWS)]
    assert all(rows) and f"r.{module.search.ROWS}.kind" not in area.props
    for kind in module.search.KINDS:
        module.only(kind)
        assert len({area.props[f"r.{row}.name"] for row in range(module.search.ROWS)} - {""}) == module.search.ROWS


def test_a_chosen_chip_without_hits_for_the_next_text_gives_way_to_all(area):  # noqa: F811
    module = area.module
    module.find()
    module.only("songs")
    assert area.props["q.only"] == "songs"
    searched(area, "cat movie")
    assert area.props["q.only"] == "" and area.props["r.0.name"] == "Cat movie"
