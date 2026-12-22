"""The file with the names of the music library that the search reads."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from fake_kodi_library import FakeKodi
from test_kodi_skin_search_visibility import area, menu  # noqa: F401
from test_search_spellings import ROWS, TITLES, without_accents

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))

from lexmedia import music_names, search, tag_music  # noqa: E402

SCOPE = (("/media/music/",), ())


def song(songid, title, artist="Nobody", album="", file="", number=None, albumid=None):
    return {"songid": songid, "title": title, "artist": [artist], "artistid": [number or songid], "album": album, "albumid": albumid or songid,
            "file": file or f"/media/music/{songid:06}.mp3", "thumbnail": ""}


@pytest.fixture
def names(tmp_path, monkeypatch):
    """Writes the file for these songs, read by threes, and searches it."""
    monkeypatch.setattr(tag_music, "BLOCK", 3)
    path = tmp_path / music_names.FILE

    def write(songs, scope=SCOPE):
        library = FakeKodi(songs=songs)
        stamp = music_names.stamp(library.call, scope)
        assert music_names.build(path, stamp, tag_music.song_blocks(library.call, music_names.FIELDS), scope)
        assert music_names.current(path, stamp)
        return library

    return SimpleNamespace(path=path, write=write, find=lambda typed: music_names.find(path, typed, lambda: False))


@pytest.fixture(scope="module")
def spelled(tmp_path_factory):
    path = tmp_path_factory.mktemp("names") / music_names.FILE
    library = FakeKodi(songs=[song(number, title, artist) for number, (_, title, artist) in enumerate(ROWS, 1)])
    assert music_names.build(path, music_names.stamp(library.call, SCOPE), tag_music.song_blocks(library.call, music_names.FIELDS), SCOPE)
    return path


TOGETHER = {"artist and title": lambda title, artist: f"{artist} {title}", "title and artist": lambda title, artist: f"{title} {artist}".lower(),
            "artist and title without accents": lambda title, artist: without_accents(f"{artist} {title}").lower()}


@pytest.mark.parametrize("variant", [*TITLES, *TOGETHER])
def test_a_song_is_found_however_it_is_typed(spelled, variant):
    missed = []
    for number, (script, title, artist) in enumerate(ROWS, 1):
        typed = TOGETHER[variant](title, artist) if variant in TOGETHER else TITLES[variant](title)
        if number not in music_names.find(spelled, typed, lambda: False)["songs"][:8]:
            missed.append((script, typed))
    assert missed == []


def test_words_from_different_songs_do_not_match(names):
    names.write([song(1, "Green Kettle", "The Foxes"), song(2, "Blue Teapot", "The Owls")])
    assert names.find("green owls")["songs"] == []
    assert names.find("owls blue")["songs"] == [2]
    assert names.find("fox kettle")["songs"] == [1]


def test_numbers_of_the_file_are_no_text(names):
    names.write([song(777, "Kettle"), song(5, "777"), song(6, "Route 777")])
    assert names.find("777")["songs"] == [5, 6]


def test_the_song_spelled_as_typed_comes_first_even_after_many_others(names):
    names.write([*(song(number, "KETTLE") for number in range(1, 300)), song(300, "Kettle"), song(301, "Kettle Blues"), song(302, "My Kettle")])
    found = names.find("Kettle")["songs"]
    assert found[:3] == [300, 1, 2] and len(found) == search.ROWS


def test_the_whole_title_comes_first_among_hundreds_that_begin_with_it(names):
    names.write([*(song(number, f"Kettledrum {number}") for number in range(1, 300)), song(300, "kettle"), song(301, "Kettledrum")])
    assert names.find("Kettle")["songs"][:3] == [300, 1, 2]


def test_a_better_title_is_found_after_enough_others(names, monkeypatch):
    monkeypatch.setattr(music_names, "CHUNK", 200)
    names.write([song(1, "Teapot"), *(song(number, f"Over{number} kettle", "Owls", file=f"/media/music/{999 - number}.mp3") for number in range(2, 102)),
                 song(102, "The Teakettle"), song(103, "Kettledrum"), song(104, "Kettle"), *(song(number, "Teapot") for number in range(105, 140))])
    assert names.find("kettle")["songs"][:5] == [104, 103, 2, 3, 4]
    assert names.find("owls kettle")["songs"] == [*range(2, 50)]


def test_results_are_the_same_whatever_the_chunks_are(names, monkeypatch):
    names.write([song(number, title, artist, album=f"Album {title}") for number, (_, title, artist) in enumerate(ROWS, 1)])
    queries = ("a", "ö", "2", "velvet", "the paper foxes", "蓝", "no such name", *(title for _, title, _ in ROWS[::17]))
    whole = [names.find(typed) for typed in queries]
    monkeypatch.setattr(music_names, "CHUNK", 90)
    assert [names.find(typed) for typed in queries] == whole
    query = search.asked("a")
    ranked = sorted((score, number) for number, (_, title, artist) in enumerate(ROWS, 1)
                    if (score := search.rank(query, search.simplified(title), False, search.simplified(artist))) is not None)
    assert whole[0]["songs"] == [number for _, number in ranked[:search.ROWS]]


def test_only_what_the_music_lists_show_is_in_the_file(names):
    scope = (("/media/music/",), ("/media/books/",))
    names.write([song(1, "Cat one", "Cat Band", "Cat LP", number=1, albumid=1), song(2, "Cat book", "Cat Reader", "Cat Tales", "/media/books/2.mp3"),
                 song(3, "Cat hidden", "Cat Ghost", "Cat Trash", "/media/music/.trash/3.mp3"), song(4, "Cat stream", "Cat Server", "Cat Cloud", "http://server/4"),
                 song(5, "Cat one again", "Cat Copy", "Cat Double", "/media/music/000001.mp3"), song(6, "Cat single", "Cat Band", "", number=1)], scope)
    assert names.find("cat") == {"songs": [1, 4, 6], "albums": [1, 4], "artists": [1, 4]}


def test_the_same_path_counts_once_across_blocks(names):
    names.write([song(number, f"Cat {number}", file="/media/music/same.mp3" if number in (1, 8) else "") for number in range(1, 9)])
    assert names.find("cat")["songs"] == [1, 2, 3, 4, 5, 6, 7]


def test_a_play_does_not_change_the_stamp_but_a_new_song_or_another_selection_does(names):
    library = names.write([song(1, "Cat")])
    library.changes["songsmodified"] = "2026-02-02 10:00:00"
    assert music_names.current(names.path, music_names.stamp(library.call, SCOPE))
    assert not music_names.current(names.path, music_names.stamp(library.call, (("/media/other/",), ("/media/music/",))))
    library.changes["librarylastupdated"] = "2026-02-02 10:00:00"
    assert not music_names.current(names.path, music_names.stamp(library.call, SCOPE))
    library.changes["librarylastupdated"] = "2026-01-01 10:00:00"
    library.songs = [*library.songs, song(2, "Dog")]
    assert not music_names.current(names.path, music_names.stamp(library.call, SCOPE))


def test_no_file_without_an_answer_from_kodi(names):
    names.write([song(1, "Cat")])
    assert music_names.stamp(lambda method, params: {}, SCOPE) == b""
    assert not music_names.current(names.path, b"")


@pytest.mark.parametrize("damage", [lambda content: b"", lambda content: content[:-5], lambda content: content[:-9] + bytes(9), lambda content: b"{" + content])
def test_a_damaged_file_is_not_current(names, damage):
    library = names.write([song(1, "Cat"), song(2, "Dog")])
    names.path.write_bytes(damage(names.path.read_bytes()))
    assert not music_names.current(names.path, music_names.stamp(library.call, SCOPE))


def test_an_unfinished_file_is_not_kept(names):
    library = names.write([song(number, "Cat") for number in range(1, 10)])
    before = names.path.read_bytes()
    blocks = tag_music.song_blocks(library.call, music_names.FIELDS)
    assert not music_names.build(names.path, music_names.stamp(library.call, SCOPE), iter([next(blocks)]), SCOPE)
    assert names.path.read_bytes() == before and list(names.path.parent.iterdir()) == [names.path]


def test_what_a_killed_kodi_left_behind_is_removed(names):
    names.path.with_name(f"{names.path.name}.x1y2z3").write_bytes(b"left")
    names.write([song(1, "Cat")])
    assert list(names.path.parent.iterdir()) == [names.path]


def test_the_search_of_the_file_ends_when_the_text_changes(names, monkeypatch):
    names.write([song(number, f"Cat {number}") for number in range(1, 200)])
    monkeypatch.setattr(music_names, "CHUNK", 100)
    asked = []
    assert music_names.find(names.path, "cat", lambda: asked.append(1) or len(asked) > 3) is None
    assert len(asked) == 4


def asked_for_songs(area):  # noqa: F811
    return [params for method, params in area.asked if method == "AudioLibrary.GetSongs" and params["properties"] == music_names.FIELDS and "limits" in params]


def test_the_file_is_written_when_search_opens_and_not_again_after_a_play(area):  # noqa: F811
    module = area.module
    module.find("open")
    assert area.builtins == ["NotifyAll(script.lexmedia,music_names)"] and not asked_for_songs(area)
    module.build_names()
    assert len(asked_for_songs(area)) == 1
    area.builtins.clear()
    area.library.changes["songsmodified"] = "2026-03-03 10:00:00"
    module.find("open")
    module.build_names()
    assert not area.builtins and len(asked_for_songs(area)) == 1


def test_hidden_music_writes_no_file(area):  # noqa: F811
    area.hidden.add("hide_music")
    area.module.find("open")
    assert not area.builtins and not [method for method in area.calls if method.startswith("AudioLibrary.")]


def test_the_results_are_shown_once_more_when_the_file_is_ready(area, monkeypatch):  # noqa: F811
    """The focus stays where it is, and so does the chosen chip."""
    module = area.module
    area.library.songs = [*area.library.songs, {**area.library.songs[0], "songid": 9, "title": "Night", "file": "/media/music/9.mp3"}]
    area.field[0] = "cat stevens"
    module.find()
    assert area.props["q.kinds"] == "artists"
    module.only("artists")
    area.builtins.clear()
    shown = []
    show = module.show_results
    monkeypatch.setattr(module, "show_results", lambda raw, reuse=False: (None if reuse else shown.append(raw)) or show(raw, reuse))
    module.build_names()
    assert shown == ["cat stevens"] and area.props["q.only"] == "artists" and not area.builtins
    assert area.props["q.kinds"] == "artists albums songs"
    module.show_names()
    assert shown == ["cat stevens"]
    module.only("songs")
    assert [area.props[f"r.{row}.name"] for row in range(2)] == ["Cat song", "Night"]
    assert area.props["r.0.where"] == "Cat Stevens • Cat album • Music"


def test_results_under_a_menu_are_shown_once_more_after_it_closed(area, menu, monkeypatch):  # noqa: F811
    module = area.module
    menu.clear()
    module.find()
    menu.add("System.HasVisibleModalDialog")
    before, waits = module.SEARCH_CACHE[0], []

    def wait(seconds):
        waits.append(seconds)
        if len(waits) > 3:
            menu.clear()

    monkeypatch.setattr(module, "NAMES_READY", True)
    monkeypatch.setattr(module.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=wait))
    module.music_names.build(module.names_file(), b'{"songs": 0}\n', iter([]), SCOPE)
    module.show_names()
    assert len(waits) == 4 and module.SEARCH_CACHE[0] != before


def test_the_reading_waits_for_a_video_and_ends_with_kodi(area, monkeypatch):  # noqa: F811
    module = area.module
    playing, waits, given = [True, True, False, False, False], [], []
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: condition == "Player.HasVideo" and playing.pop(0))

    def wait(seconds):
        waits.append((seconds, len(given)))
        return len(waits) == 5

    monkeypatch.setattr(module.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=wait))
    for block in module.unhurried(iter(["one", "two", "three"])):
        given.append(block)
    assert given == ["one", "two"]
    assert waits == [(module.NAMES_VIDEO_PAUSE_S, 0), (module.NAMES_VIDEO_PAUSE_S, 0), (module.NAMES_PAUSE_S, 0), (module.NAMES_PAUSE_S, 1), (module.NAMES_PAUSE_S, 2)]


def test_a_stop_while_writing_leaves_no_file_and_the_search_goes_on(area, monkeypatch):  # noqa: F811
    module = area.module
    monkeypatch.setattr(module.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=lambda seconds: True))
    module.build_names()
    assert not module.names_file().exists() and not module.NAMES_READY and not module.NAMES_LOCK.locked()
    module.find()
    assert "songs" in area.props["q.kinds"].split()


def test_the_file_is_written_by_one_thread_at_a_time(area):  # noqa: F811
    with area.module.NAMES_LOCK:
        area.module.build_names()
    assert not area.module.names_file().exists() and not area.calls


def test_without_write_access_kodi_filters_the_music(area, monkeypatch):  # noqa: F811
    module = area.module

    def refused(*_, **__):
        raise PermissionError

    monkeypatch.setattr(module.music_names, "replace_contents", refused)
    module.build_names()
    module.find("open")
    assert not module.NAMES_READY and "songs" in area.props["q.kinds"].split()


def test_a_file_that_breaks_while_open_is_dropped_and_kodi_filters_the_music(area):  # noqa: F811
    module = area.module
    module.build_names()
    assert module.NAMES_READY
    head, _, body = module.names_file().read_bytes().partition(b"\n")
    module.names_file().write_bytes(head + b"\n" + body.replace(b"s", b"?"))
    module.find()
    assert not module.names_file().exists() and "songs" in area.props["q.kinds"].split()


def test_a_query_of_signs_is_left_to_kodi(area):  # noqa: F811
    module = area.module
    area.library.songs = [{**area.library.songs[0], "title": "+"}, {**area.library.songs[0], "songid": 9, "title": "Plus", "file": "/media/music/9.mp3"}]
    module.build_names()
    area.field[0] = "+"
    module.find()
    assert [area.props[f"r.{row}.name"] for row in range(2)] == ["+", ""]


def test_a_song_removed_after_the_file_was_written_is_left_out(area):  # noqa: F811
    module = area.module
    area.library.songs = [{**area.library.songs[0], "songid": number, "title": f"Cat {number}", "file": f"/media/music/{number}.mp3"} for number in range(1, 20)]
    module.build_names()
    del area.library.songs[1]
    module.find()
    module.only("songs")
    assert [area.props[f"r.{row}.name"] for row in range(3)] == ["Cat 1", "Cat 3", "Cat 4"]
