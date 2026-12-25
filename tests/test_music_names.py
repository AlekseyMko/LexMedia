"""The file with the names of the music library that the search reads."""
import contextlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from fake_kodi_library import CHANGES, SCOPE, FakeKodi, shown, song
from test_search_spellings import ROWS, TITLES, without_accents

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))

from lexmedia import music_names, search, tag_music  # noqa: E402

OTHER_SCOPE = (("/media/other/",), ("/media/music/",))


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


def test_numbers_of_the_file_are_no_text(names, monkeypatch):
    """They are not even looked at: digits would match every line of a large library."""
    names.write([song(777, "Kettle"), song(5, "777"), song(6, "Route 777"), *(song(number, "Owl") for number in range(1000, 1200))])
    ranked = []
    monkeypatch.setattr(search, "rank", lambda query, name, *rest, rank=search.rank: ranked.append(name) or rank(query, name, *rest))
    assert names.find("777")["songs"] == [5, 6] and names.find("1")["songs"] == []
    assert ranked == ["777", "route 777"]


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
                 song(6, "Cat single", "Cat Band", "", number=1)], scope)
    assert names.find("cat") == {"songs": [1, 4, 6], "albums": [1, 4], "artists": [1, 4]}


def test_every_track_of_an_album_in_one_file_is_found(names):
    """Kodi gives the tracks of a CUE sheet the path of its only audio file."""
    names.write([song(number, f"Cat {number}", file="/media/music/album.flac") for number in range(1, 9)])
    assert names.find("cat")["songs"] == [1, 2, 3, 4, 5, 6, 7, 8]


def test_songs_without_an_artist_do_not_keep_the_file_from_being_finished(names):
    names.write([{**song(number, f"Cat {number}"), **({"artist": [], "artistid": []} if number in (2, 8, 9) else {})} for number in range(1, 10)])
    assert names.find("cat")["songs"] == [1, 3, 4, 5, 6, 7]


def test_a_play_does_not_make_the_file_old(names):
    library = names.write([song(1, "Cat")])
    library.changes["songsmodified"] = "2026-02-02 10:00:00"
    assert music_names.usable(names.path, SCOPE) == music_names.stamp(library.call, SCOPE)


@pytest.mark.parametrize("date", ["2026-02-02 10:00:00", "1970-01-01 00:00:10", ""])
@pytest.mark.parametrize("change", CHANGES)
def test_every_other_change_of_the_library_makes_it_old(names, change, date):
    """Later or earlier does not matter: boxes without a battery start in 1970."""
    library = names.write([song(1, "Cat")])
    library.changes[change] = date
    assert music_names.stamp(library.call, SCOPE) != music_names.usable(names.path, SCOPE) != b""


def test_another_number_of_songs_makes_it_old(names):
    library = names.write([song(1, "Cat")])
    library.songs = [*library.songs, song(2, "Dog")]
    assert music_names.stamp(library.call, SCOPE) != music_names.usable(names.path, SCOPE) != b""


def test_a_file_of_another_selection_or_format_is_not_used(names, monkeypatch):
    names.write([song(1, "Cat")])
    assert not music_names.usable(names.path, OTHER_SCOPE)
    monkeypatch.setattr(music_names, "FORMAT", music_names.FORMAT + 1)
    assert not music_names.usable(names.path, SCOPE)


def test_a_file_is_used_and_not_written_again_while_kodi_does_not_answer(area, monkeypatch):
    module, library = area.module, area.library
    module.build_names()
    before, names = module.names_file().read_bytes(), area.names()
    answer = library.call
    monkeypatch.setattr(library, "call", lambda method, params: {} if method == "AudioLibrary.GetProperties" else answer(method, params))
    area.field[0] = "cat whiskerton"
    module.find("open")
    module.build_names()
    assert shown(area, "song") == ["Cat song"] and area.names() == names != b""
    assert module.names_file().read_bytes() == before


@pytest.mark.parametrize("end", [iter, lambda answers: iter([*answers, {}]), lambda answers: iter([])], ids=["stopped", "failed", "nothing read"])
def test_an_unfinished_file_is_not_kept(names, end):
    library = names.write([song(number, "Cat") for number in range(1, 10)])
    before = names.path.read_bytes()
    blocks = tag_music.song_blocks(library.call, music_names.FIELDS)
    assert not music_names.build(names.path, music_names.stamp(library.call, SCOPE), end([next(blocks), next(blocks)]), SCOPE)
    assert names.path.read_bytes() == before and list(names.path.parent.iterdir()) == [names.path]


def test_what_a_killed_kodi_left_behind_is_removed(names):
    names.path.with_name(f"{names.path.name}.x1y2z3").write_bytes(b"left")
    names.write([song(1, "Cat")])
    assert list(names.path.parent.iterdir()) == [names.path]


def test_the_search_of_the_file_ends_when_the_text_changes(names, monkeypatch):
    """Asking Kodi for the text takes its lock, so it is asked by time and not for every piece."""
    names.write([song(number, f"Cat {number}") for number in range(1, 200)])
    monkeypatch.setattr(music_names, "CHUNK", 100)
    clock, asked = iter(range(0, 10**6, 30)), []
    monkeypatch.setattr(music_names, "monotonic", lambda: next(clock) / 1000)
    assert music_names.find(names.path, "cat", lambda: asked.append(next(clock)) or len(asked) > 3) is None
    assert len(asked) == 4 and all(later - earlier >= music_names.LOOK_EVERY_S * 1000 for earlier, later in zip(asked, asked[1:]))


def asked_for_songs(area):
    return [params for method, params in area.asked if method == "AudioLibrary.GetSongs" and params["properties"] == music_names.FIELDS and "filter" not in params]


def test_the_file_is_written_when_search_opens_and_not_again_after_a_play(area):
    """The library is compared in the thread of the build: until Kodi has answered, the search of the first letters would wait."""
    module = area.module
    module.find("open")
    assert area.builtins == [module.BUILD_NAMES] and not asked_for_songs(area)
    module.build_names()
    assert len(asked_for_songs(area)) == 1
    area.library.changes["songsmodified"] = "2026-03-03 10:00:00"
    area.calls.clear()
    module.find("open")
    assert "AudioLibrary.GetProperties" not in area.calls and len(asked_for_songs(area)) == 1
    module.build_names()
    assert len(asked_for_songs(area)) == 1


def test_hidden_music_writes_no_file(area):
    area.hidden.add("hide_music")
    area.module.find("open")
    assert not area.builtins and not [method for method in area.calls if method.startswith("AudioLibrary.")]


def test_the_results_are_shown_once_more_when_the_file_is_ready(area, monkeypatch):
    """The focus stays where it is, and so does the chosen chip."""
    module = area.module
    area.library.songs = [*area.library.songs, {**area.library.songs[0], "songid": 9, "title": "Night", "file": "/media/music/9.mp3"}]
    area.field[0] = "cat whiskerton"
    module.find()
    assert area.props["q.kinds"] == "artists"
    module.only("artists")
    area.builtins.clear()
    shown = []
    show = module.show_results
    monkeypatch.setattr(module, "show_results", lambda raw, reuse=False: (None if reuse else shown.append(raw)) or show(raw, reuse))
    module.build_names()
    assert shown == ["cat whiskerton"] and area.props["q.only"] == "artists" and not area.builtins
    assert area.props["q.kinds"] == "artists albums songs"
    module.only("songs")
    assert [area.props[f"r.{row}.name"] for row in range(2)] == ["Cat song", "Night"]
    assert area.props["r.0.where"] == "Cat Whiskerton • Cat album • Music"


@pytest.fixture
def shown_again(area, menu, monkeypatch):
    """What `show_names` does when the first file is ready after the search has shown "cat": `wait` runs at each of its pauses and ends the
    looking after `most` of them."""
    module, waits, shown = area.module, [], []
    menu.clear()
    module.find()
    assert module.write_names()
    show = module.show_results
    monkeypatch.setattr(module, "show_results", lambda raw, reuse=False: shown.append((raw, len(waits), module.SEARCH_LOCK.locked())) or show(raw, reuse))

    def run(wait, most=10):
        monkeypatch.setattr(module.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=lambda seconds: waits.append(seconds) or wait(len(waits)) or len(waits) == most))
        module.show_names()
        return shown, len(waits)

    return run


@pytest.mark.parametrize("over", ["System.HasVisibleModalDialog", "ControlGroup(5100).HasFocus"])
def test_results_under_a_menu_or_with_the_focus_are_shown_once_more_when_it_is_gone(menu, shown_again, over):
    """OK on a row that has just become another one would open something the person did not choose."""
    menu.add(over)
    assert shown_again(lambda waits: waits == 4 and menu.clear()) == ([("cat", 4, True)], 4)


def test_results_with_the_focus_stay_until_other_text_is_searched(area, menu, shown_again):
    """That search already looks into the new file, so nothing is left to show once more."""
    menu.add("ControlGroup(5100).HasFocus")

    def type_on(waits):
        if waits == 3:
            area.field[0] = "cats"
            area.module.find()

    assert shown_again(type_on) == ([("cats", 3, True)], 3)


def test_the_focus_can_stay_on_a_result_until_search_is_closed(menu, shown_again):
    menu.add("ControlGroup(5100).HasFocus")
    assert shown_again(lambda waits: None) == ([], 10)


@pytest.mark.parametrize("focus, kinds", [(set(), "artists albums songs"), ({"ControlGroup(5100).HasFocus"}, "artists")])
def test_a_file_finished_while_a_result_was_open_is_used_when_search_comes_back(area, menu, monkeypatch, focus, kinds):
    """The search window is closed in another skin or profile too. A change of the profile ends the script like Kodi itself does."""
    module = area.module
    menu.clear()
    area.field[0] = "cat whiskerton"
    module.find()
    before = dict(area.props)
    with monkeypatch.context() as away:
        away.setattr(module, "search_open", lambda: False)
        module.build_names()
    assert area.names() and area.props == {**before, "q.building": ""} and not area.builtins
    menu.update(focus)
    module.find("open")
    assert area.props["q.kinds"] == kinds


def test_a_file_finished_while_a_result_was_open_is_used_once_the_focus_leaves_the_results(area, menu, monkeypatch):
    module, waits = area.module, []
    menu.clear()
    area.field[0] = "cat whiskerton"
    module.find()
    with monkeypatch.context() as away:
        away.setattr(module, "search_open", lambda: False)
        module.build_names()
    menu.add(module.ON_A_RESULT)
    module.find("open")
    assert area.builtins[-1] == module.BUILD_NAMES and area.props["q.kinds"] == "artists"
    monkeypatch.setattr(module.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=lambda seconds: waits.append(seconds) or len(waits) == 3 and menu.clear()))
    module.build_names()
    assert area.props["q.kinds"] == "artists albums songs" and len(waits) == 3 and not area.props["q.building"]


@pytest.fixture
def building(area, monkeypatch):
    """Builds the first names file. `at` gives what happens at a pause of the build, by its number; `playing` holds the conditions of a video."""
    module, playing = area.module, set()
    monkeypatch.setattr(tag_music, "BLOCK", 3)
    area.library.songs = [{**area.library.songs[0], "songid": number, "title": f"Night {number}", "file": f"/media/music/{number}.mp3"} for number in range(1, 31)]
    monkeypatch.setattr(module.xbmc, "getCondVisibility", lambda condition: condition == "Window.IsActive(1107)" or condition in playing)

    def seen():
        """"some" results, "none", or the spinner instead of "No matches", as the window combines the two facts."""
        return "spinner" if area.props["q.found"] == "none" and area.props["q.building"] else area.props["q.found"]

    def search_for(text):
        area.field[0] = text
        module.find()
        return area.props["q.done"] == text and seen()

    def run(at):
        pauses = []

        def wait(seconds):
            pauses.append(seconds)
            return at.get(len(pauses), lambda: None)()

        monkeypatch.setattr(module.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=wait))
        module.build_names()
        assert not area.props["q.building"]
        return area.props.get("q.found")

    return SimpleNamespace(run=run, search_for=search_for, seen=seen, playing=playing)


@pytest.mark.parametrize("typed, after", [("night whiskerton", "some"), ("zebra", "none")])
def test_a_search_without_results_is_still_running_until_the_first_file_is_there(area, building, typed, after):
    """Kodi compares the text with the title alone, so a title with its artist is found only in the file."""
    shown = []
    assert building.run({2: lambda: shown.append(building.search_for(typed))}) == after
    assert shown == ["spinner"] and building.search_for("zebra") == "none"


def test_the_spinner_turns_until_the_results_from_the_new_file_are_there(area, monkeypatch, building):
    """"No matches" would flash up between the end of the writing and the search of the file."""
    before, show = [], area.module.show_results
    monkeypatch.setattr(area.module, "show_results", lambda raw, reuse=False: before.append("q.done" in area.props and building.seen()) or show(raw, reuse))
    assert building.run({2: lambda: building.search_for("night whiskerton") and None}) == "some"
    assert before == [False, "spinner"]


def raised(*_, **__):
    raise RuntimeError


@pytest.mark.parametrize("ending", [
    lambda library, monkeypatch: monkeypatch.setattr(library, "call", lambda method, params: {}), lambda library, monkeypatch: True,
    lambda library, monkeypatch: monkeypatch.setattr(library, "call", raised)], ids=["an error of Kodi", "the end of Kodi", "an error of ours"])
def test_a_build_that_fails_ends_the_search_without_results(area, monkeypatch, building, ending):
    shown = []
    with contextlib.suppress(RuntimeError):
        building.run({2: lambda: shown.append(building.search_for("zebra")), 3: lambda: ending(area.library, monkeypatch)})
    assert shown == ["spinner"] and building.seen() == "none" and not area.names()


def test_the_spinner_stops_while_the_build_waits_for_a_video_and_comes_back_after_it(area, building):
    shown = []

    def look(typed=""):
        shown.append(building.search_for(typed) if typed else building.seen())

    assert building.run({2: lambda: look("zebra"), 3: lambda: building.playing.add("Player.HasVideo"), 5: look, 6: lambda: look("zebras"),
                         7: building.playing.clear, 9: look, 10: lambda: look("zebr")}) == "none"
    assert shown == ["spinner", "none", "none", "spinner", "spinner"] and area.names()


def test_a_search_without_results_in_an_older_file_waits_for_the_new_one_too(area, building):
    shown = []
    building.run({2: lambda: shown.append(building.search_for("night"))})
    area.library.changes["songslastadded"] = "2026-06-06 10:00:00"
    building.run({2: lambda: shown.append(building.search_for("zebra"))})
    assert shown == ["some", "spinner"] and building.seen() == "none"


def test_a_second_build_does_not_end_the_waiting_for_the_first(area, building):
    shown = []

    def again():
        building.search_for("zebra")
        area.module.build_names()
        shown.append(building.seen())

    building.run({2: again})
    assert shown == ["spinner"]


def test_the_reading_waits_for_a_video_and_ends_with_kodi(area, monkeypatch):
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


def test_a_stop_while_writing_leaves_no_file_and_the_search_goes_on(area, monkeypatch):
    module = area.module
    monkeypatch.setattr(module.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=lambda seconds: True))
    module.build_names()
    assert not module.names_file().exists() and not module.NAMES_LOCK.locked()
    module.find()
    assert "songs" in area.props["q.kinds"].split()


def test_the_file_is_written_by_one_thread_at_a_time(area):
    with area.module.NAMES_LOCK:
        area.module.build_names()
    assert not area.module.names_file().exists() and not area.calls


@pytest.mark.parametrize("damage", [lambda names: names.replace(b"\nS", b"\n?"), lambda names: names.replace(b"\nL", b"\n?"), lambda names: names.replace(b"\t", b""),
                                    lambda names: names.replace(b"\tcat song\t", b"\tcat song"), lambda names: names.replace(b"cat album", bytes(9)),
                                    lambda names: names.replace(b"cat song", b"cat \xff\xfeng")], ids=["song", "album", "tabs", "tab", "zeros", "letters"])
def test_a_file_that_is_damaged_in_the_middle_is_dropped_and_built_again(area, damage):
    module = area.module
    module.build_names()
    whole = module.names_file().read_bytes()
    head, _, body = whole.partition(b"\n")
    module.names_file().write_bytes(head + damage(b"\n" + body))
    assert area.names()
    module.find()
    assert not module.names_file().exists() and shown(area, "song") == ["Cat song"]
    assert area.builtins == [module.BUILD_NAMES]
    assert not module.SEARCH_CACHE[1]
    module.build_names()
    assert module.names_file().read_bytes() == whole and module.SEARCH_CACHE[1] == area.names()


def test_an_older_file_is_searched_while_the_new_one_is_built(area, monkeypatch):
    """Kodi's filter reads the whole library for every search, so it is left for the time before the first file."""
    module, library = area.module, area.library
    module.build_names()
    library.songs = [*library.songs, {**library.songs[0], "songid": 9, "title": "Cat news"}]
    library.changes["librarylastupdated"] = "2026-03-03 10:00:00"
    module.find("open")
    assert area.builtins == [module.BUILD_NAMES] and area.names()
    assert not [params for method, params in area.asked if method == "AudioLibrary.GetSongs" and params.get("filter", {"albumid": 7}) != {"albumid": 7}]
    module.only("songs")
    assert [area.props[f"r.{row}.name"] for row in range(2)] == ["Cat song", ""]
    module.build_names()
    assert sorted(area.props[f"r.{row}.name"] for row in range(2)) == ["Cat news", "Cat song"]
    monkeypatch.setattr(area.music, "music_scope", lambda: OTHER_SCOPE)
    module.find("open")
    assert not area.names() and not shown(area, "song")


@pytest.mark.parametrize("change, usable", [("library", True), ("selection", False)])
def test_what_changes_during_the_build_is_noticed_after_it(area, monkeypatch, change, usable):
    module = area.module

    def meanwhile(answers):
        yield from answers
        if change == "library":
            area.library.changes["songslastadded"] = "2026-04-04 10:00:00"
        else:
            monkeypatch.setattr(area.music, "music_scope", lambda: OTHER_SCOPE)

    with monkeypatch.context() as during:
        during.setattr(module, "unhurried", meanwhile)
        module.build_names()
    before = module.names_file().read_bytes()
    assert before and bool(area.names()) == usable
    module.find("open")
    assert area.builtins == [module.BUILD_NAMES]
    module.build_names()
    assert module.names_file().read_bytes() != before and area.names() == music_names.stamp(area.library.call, module.music_scope())


def test_the_search_of_the_file_stops_for_other_text_and_shows_nothing_of_it(area, monkeypatch):
    module = area.module
    module.build_names()
    monkeypatch.setattr(module.music_names, "LOOK_EVERY_S", 0)
    names = area.names()
    assert module.music_results("cat", names)["songs"] == [8]
    asked = area.calls.count("AudioLibrary.GetSongs")
    area.field[0] = "cats"
    assert module.music_results("cat", names) is None and module.found_for("cat", names) is None and not module.show_results("cat")
    area.field[0] = "cat"
    monkeypatch.setattr(module, "search_active", lambda: False)
    assert module.music_results("cat", names) is None
    assert area.calls.count("AudioLibrary.GetSongs") == asked and "q.done" not in area.props


def test_the_file_is_not_replaced_while_it_is_read(names, monkeypatch):
    """Windows would refuse that, and the reading of the whole library would be lost."""
    replaced = []
    monkeypatch.setattr(Path, "replace", lambda file, target, replace=Path.replace: replaced.append(music_names.READING.locked()) or replace(file, target))
    names.write([song(1, "Cat")])
    assert replaced == [True] and not music_names.READING.locked()
    assert music_names.find(names.path, "cat", lambda: False)["songs"] == [1]


@pytest.mark.parametrize("older", [False, True])
@pytest.mark.parametrize("typed", ["night", "night whiskerton"])
def test_a_file_finished_during_a_search_is_searched_by_it(area, monkeypatch, typed, older):
    module, library = area.module, area.library
    if older:
        module.build_names()
        library.changes["songslastadded"] = "2026-05-05 10:00:00"
    library.songs = [*library.songs, {**library.songs[0], "songid": 9, "title": "Night", "file": "/media/music/9.mp3"}]
    area.field[0] = typed
    searched, results = [], module.music_results

    def results_before_the_end_of_the_build(query, names):
        found = results(query, names)
        searched.append(names)
        if len(searched) == 1:
            module.build_names()
        return found

    monkeypatch.setattr(module, "music_results", results_before_the_end_of_the_build)
    module.find()
    assert shown(area, "song") == ["Night"] and area.props["q.found"] == "some"
    assert len(searched) == 2 and searched[1] == module.SEARCH_CACHE[1] == area.names() != b""


def test_a_query_of_signs_is_left_to_kodi(area):
    module = area.module
    area.library.songs = [{**area.library.songs[0], "title": "+"}, {**area.library.songs[0], "songid": 9, "title": "Plus", "file": "/media/music/9.mp3"}]
    module.build_names()
    area.field[0] = "+"
    module.find()
    assert [area.props.get(f"r.{row}.name", "") for row in range(2)] == ["+", ""]


def test_a_song_removed_after_the_file_was_written_is_left_out(area):
    module = area.module
    area.library.songs = [{**area.library.songs[0], "songid": number, "title": f"Cat {number}", "file": f"/media/music/{number}.mp3"} for number in range(1, 20)]
    module.build_names()
    del area.library.songs[1]
    module.find()
    module.only("songs")
    assert [area.props[f"r.{row}.name"] for row in range(3)] == ["Cat 1", "Cat 3", "Cat 4"]
