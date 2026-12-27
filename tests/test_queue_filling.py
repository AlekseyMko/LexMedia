"""A long list goes into Kodi's queue in parts, while the queue can be changed already."""
from collections import Counter
from random import Random
from types import SimpleNamespace

import pytest

from test_kodi_skin_queue_edits import music_area, saved  # noqa: F401

LIST = [f"/fixtures/Music/All/{n:04}.flac" for n in range(1200)]
OTHER = [f"/fixtures/Music/Other/{n}.flac" for n in range(3)]
NEW = [{"file": "/fixtures/Music/New.flac"}]


@pytest.fixture
def filling(music_area, monkeypatch):  # noqa: F811
    """Kodi tells the helper about an emptied queue a moment later. `then` runs once, after the second part has arrived. As in CPlayListPlayer of
    Kodi 21.3, songs that go into a shuffled queue mix all songs after the next one, and songs that go in before the one that plays move its place
    by one."""
    area, player = music_area
    state = SimpleNamespace(then=lambda: None, told=0, marks=[], missing=set(), random=False)
    luck = Random(1)

    def tell():
        while state.told:
            state.told -= 1
            area.queue_cleared()
        while state.marks:
            area.mark_heard(state.marks.pop(0))

    def mix(start):
        rest = player.files[start:]
        luck.shuffle(rest)
        player.files[start:] = rest

    def call(method, params):
        if method == "Playlist.Clear" and player.files:
            state.told += 1
        if method == "JSONRPC.NotifyAll":
            state.marks.append(params["data"])
        if method in ("Playlist.Add", "Playlist.Insert"):
            place = params.get("position", len(player.files))
            player.files[place:place] = [item["file"] for item in params["item"] if item["file"] not in state.missing]
            if state.random:
                mix(player.at + 2)
            elif method == "Playlist.Insert" and player.at >= place:
                player.at += 1
            tell()
            if len(player.files) > area.FIRST_BATCH:
                then, state.then = state.then, lambda: None
                then()
        if method == "Player.Open":
            player.audio, player.at, state.random = True, params["item"]["position"], params["options"]["shuffled"]
        if method == "Player.SetShuffle":
            state.random, song = params["shuffle"], player.files[player.at]
            if state.random:
                mix(0)
                player.at = player.files.index(song)
        return player.call(method, params)

    def wait_for(check, steps=1):
        if check():
            return True
        tell()
        return check()

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area.kodi, "wait_for", wait_for)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: state.random if condition == "Playlist.IsRandom(music)" else player.visible(condition))

    def run(then=lambda: None, files=LIST, missing=(), **how):
        state.then, state.missing = then, set(missing)
        area.queue_up(files, **how)
        return player.files

    run.area, run.player, run.state = area, player, state
    return run


def in_order(files):
    return [file for file in files if file in set(LIST)]


@pytest.mark.parametrize("after_current,place", [(True, 1), (False, 1200)])
def test_a_song_put_in_while_the_queue_fills_costs_no_other(filling, after_current, place):
    files = filling(lambda: filling.area.enqueue(NEW, after_current))
    assert files.index(NEW[0]["file"]) == place
    assert in_order(files) == LIST and len(files) == len(LIST) + 1


def added(number):
    return [{"file": f"/fixtures/Music/New {number}.flac"}]


def test_songs_added_to_a_queue_that_still_fills_stand_at_its_end_in_their_order(filling):
    def add():
        for number in range(3):
            filling.area.enqueue(added(number), False)

    files = filling(add)
    assert files == LIST + [song["file"] for number in range(3) for song in added(number)]
    filling.area.enqueue(NEW, False)
    assert files[-1] == NEW[0]["file"], "the queue is full, so the next one goes in at once"


def test_an_added_song_is_in_the_queue_and_kept_at_once(filling):
    """So it is still there when the helper ends before the list is whole, such as for an update or another profile."""
    area = filling.area

    def add_and_end():
        area.enqueue(NEW, False)
        area.end_filling()

    files = filling(add_and_end)
    assert files == [*LIST[:300], NEW[0]["file"]] and saved(area)[0] == files


def test_songs_added_in_every_part_and_play_next_keep_their_places(filling):
    numbers = []

    def add():
        numbers.append(len(numbers) + 1)
        filling.area.enqueue(added(numbers[-1]), False)
        filling.area.enqueue(added(-numbers[-1]), True)
        filling.state.then = add

    files = filling(add)
    names = [song["file"] for number in numbers for song in added(number)]
    following = [song["file"] for number in reversed(numbers) for song in added(-number)]
    assert len(numbers) > 3 and files == [LIST[0], *following, *LIST[1:], *names]


def test_a_song_of_the_list_can_be_added_to_its_end_too(filling):
    assert filling(lambda: filling.area.enqueue([{"file": LIST[299]}] * 2, False)) == [*LIST, LIST[299], LIST[299]]


@pytest.mark.parametrize("row, songs, left", [(300, LIST, [2]), (301, LIST, [1]), (299, LIST[:299] + LIST[300:], [1, 2])])
def test_a_song_removed_beside_the_added_ones_leaves_the_others_in_place(filling, row, songs, left):
    def add_and_remove():
        for number in (1, 2):
            filling.area.enqueue(added(number), False)
        filling.area.remove_row(row)

    assert filling(add_and_remove) == [*songs, *(song["file"] for number in left for song in added(number))]


@pytest.mark.parametrize("plays", [True, False])
def test_the_rest_of_the_list_follows_an_added_song_that_plays_or_waits(filling, plays):
    """Kodi would lose the place of the song that plays, and the skin that of the one that waits."""
    area, player = filling.area, filling.player

    def add_and_go_there():
        area.enqueue([*added(1), *added(2)], False)
        player.at, player.audio = 300 if plays else 0, plays
        area.mark_waiting(-1 if plays else 300)

    files = filling(add_and_go_there)
    assert files == [*LIST[:300], *(song["file"] for number in (1, 2) for song in added(number)), *LIST[300:]]
    assert files[player.at if plays else int(player.getProperty("lm.queue.at"))] == added(1)[0]["file"]


@pytest.mark.parametrize("starts", ["before the look", "during it", "at the end of the song before"])
def test_an_added_song_that_starts_while_kodi_looks_for_the_next_part_keeps_its_place(filling, monkeypatch, starts):
    """The song before it can end while Kodi looks for the songs, so the rest follows already when that one plays."""
    area, player, call = filling.area, filling.player, filling.area.kodi.call

    def add():
        area.enqueue(NEW, False)
        player.at = 300 if starts == "before the look" else 299
        monkeypatch.setattr(area.kodi, "call", looked)

    def looked(method, params):
        if starts == "during it" and method == "Playlist.GetItems" and params["limits"]["start"] == 300:
            player.at = 300
        if starts == "at the end of the song before" and method in ("Playlist.Add", "Playlist.Insert") and player.at == 299:
            player.at = 300
        return call(method, params)

    files = filling(add)
    assert files[player.at] == NEW[0]["file"] and Counter(files) == Counter([*LIST, NEW[0]["file"]])


@pytest.mark.parametrize("song_of_the_library", [False, True])
def test_a_song_added_to_a_whole_shuffled_queue_stands_at_its_end(filling, monkeypatch, song_of_the_library):
    """Kodi mixes the queue when a song of the library goes in by its number."""
    area = filling.area
    monkeypatch.setattr(area.random, "randrange", lambda count: 0)
    files = filling(shuffled=True)
    before = list(files)
    if song_of_the_library:
        monkeypatch.setattr(area, "put", lambda songs, position: area.kodi.call("Playlist.Add", {"item": songs}))
    area.enqueue(NEW, False)
    assert files == [*before, NEW[0]["file"]]


@pytest.mark.parametrize("after_current", [False, True])
@pytest.mark.parametrize("songs_of_the_file, by_number", [(1, False), (2, True), (0, True)])
def test_one_song_of_the_library_mixes_a_whole_shuffled_queue_only_as_a_part_of_a_file(filling, monkeypatch, songs_of_the_file, by_number, after_current):
    """Kodi mixes the queue when a song goes in by its number, which it needs for a part of a file with a cue sheet. Any other song goes
    in without that. A file that Kodi does not find by its folder and name may have parts."""
    area, player, file = filling.area, filling.player, NEW[0]["file"]
    monkeypatch.setattr(area.random, "randrange", lambda count: 0)
    files = filling(shuffled=True)
    before, at, call = list(files), player.at + 1 if after_current else len(files), area.kodi.call
    numbers, asked = [], []

    def library(method, params):
        if method == "AudioLibrary.GetSongs":
            asked.append(params["filter"])
            return {"limits": {"total": songs_of_the_file}}
        if method in ("Playlist.Add", "Playlist.Insert"):
            numbers.extend(item["songid"] for item in params["item"])
            params = {**params, "item": [{"file": file}]}
        return call(method, params)

    class PlayList:
        def __init__(self, _):
            pass

        def add(self, path, item, index):
            files.insert(index if index >= 0 else len(files), path)

    monkeypatch.setattr(area, "put", player.helper_put)
    monkeypatch.setattr(area.kodi, "call", library)
    monkeypatch.setattr(area.xbmc, "PLAYLIST_MUSIC", 0, raising=False)
    monkeypatch.setattr(area.xbmc, "PlayList", PlayList, raising=False)
    monkeypatch.setattr(area.xbmcgui, "ListItem", lambda label, path: SimpleNamespace(), raising=False)
    player.calls.clear()
    area.enqueue([{"songid": 7, "file": file}], after_current)
    assert files == [*before[:at], file, *before[at:]] and saved(area)[0] == files
    assert numbers == ([7] if by_number else []) and (by_number or "Playlist.Swap" not in player.calls)
    assert asked == [{"and": [{"field": "path", "operator": "is", "value": "/fixtures/Music/"}, {"field": "filename", "operator": "is", "value": "New.flac"}]}]


def test_a_long_list_looks_at_the_queue_as_seldom_as_it_can(filling):
    filling.player.files.clear()
    filling.player.calls.clear()
    filling()
    assert sum(filling.player.calls.count(method) for method in ("Playlist.GetItems", "Playlist.GetProperties")) == 16


@pytest.mark.parametrize("count", [12, 700])
def test_a_shuffled_list_begins_with_the_song_that_plays(filling, count):
    files = filling(files=LIST[:count], shuffled=True)
    assert Counter(files) == Counter(LIST[:count]) and filling.player.at == 0, "Kodi never plays what stands before the song it began with"


def test_a_song_added_to_a_shuffled_queue_goes_in_at_once_and_costs_no_other(filling, monkeypatch):
    monkeypatch.setattr(filling.area.random, "randrange", lambda count: 0)
    there, done = [], []

    def add():
        before = len(filling.player.calls)
        filling.area.enqueue(NEW, False)
        there.extend(filling.player.files)
        done.extend(filling.player.calls[before:])

    files = filling(add, shuffled=True)
    assert NEW[0]["file"] in there and Counter(files) == Counter([*LIST, NEW[0]["file"]])
    assert done and not {"Playlist.Swap", "Playlist.Insert"} & set(done), "Kodi loses the order before the shuffle when songs go into the middle"


def test_play_next_in_a_shuffled_queue_that_still_fills_is_the_next_song(filling, monkeypatch):
    monkeypatch.setattr(filling.area.random, "randrange", lambda count: 0)
    files = filling(lambda: filling.area.enqueue(NEW, True), shuffled=True)
    assert files[filling.player.at + 1] == NEW[0]["file"] and Counter(files) == Counter([*LIST, NEW[0]["file"]])


def test_songs_that_play_next_in_a_shuffled_queue_keep_their_order(filling, monkeypatch):
    """The songs of a cue sheet go in with a call that makes Kodi mix the rest of the queue."""
    area, songs = filling.area, [song for number in range(4) for song in added(number)]
    monkeypatch.setattr(area.random, "randrange", lambda count: 0)
    files = filling(files=LIST[:300], shuffled=True)
    monkeypatch.setattr(area, "put", lambda songs, position: area.kodi.call("Playlist.Insert", {"position": position, "item": songs}))
    area.enqueue(songs, True)
    at = filling.player.at + 1
    assert files[at:at + 4] == [song["file"] for song in songs] and Counter(files[:at] + files[at + 4:]) == Counter(LIST[:300])


@pytest.mark.parametrize("start, left", [
    (lambda area: area.queue_up(OTHER), OTHER), (lambda area: area.queue_clear(), LIST[:1]), (lambda area: area.close(), [])], ids=["another list", "Clear queue", "Close"])
def test_a_song_added_to_a_list_that_is_replaced_goes_with_it(filling, start, left):
    def add_and_start():
        filling.area.enqueue(NEW, False)
        start(filling.area)

    assert filling(add_and_start) == left
    filling.player.audio = True
    filling.player.files[:] = OTHER
    filling.area.enqueue(NEW, False)
    assert filling.player.files == [*OTHER, NEW[0]["file"]], "nothing fills the queue any more"


def test_an_added_song_waits_for_the_last_part_that_kodi_has_only_promised(filling, monkeypatch):
    """Kodi puts the songs of a call in after its answer, but before it answers the next question about the queue."""
    promised, call = [], filling.area.kodi.call

    def later(method, params):
        while promised and (method.startswith("Playlist.Get") or method == "Player.Open"):
            call(*promised.pop(0))
        if method in ("Playlist.Add", "Playlist.Insert"):
            promised.append((method, params))
            return "OK"
        return call(method, params)

    monkeypatch.setattr(filling.area.kodi, "call", later)
    assert filling(lambda: filling.area.enqueue(NEW, False)) == [*LIST, NEW[0]["file"]]


def test_a_list_that_breaks_off_leaves_the_song_that_was_added(filling, monkeypatch):
    call = filling.area.kodi.call

    def add_and_break():
        filling.area.enqueue(NEW, False)
        monkeypatch.setattr(filling.area.kodi, "call", lambda method, params: 1 / 0 if method == "Playlist.Insert" else call(method, params))

    with pytest.raises(ZeroDivisionError):
        filling(add_and_break)
    assert filling.player.files == [*LIST[:300], NEW[0]["file"]]


@pytest.mark.parametrize("row", [0, 7, 299])
def test_a_song_removed_while_the_queue_fills_is_the_only_one_that_goes(filling, row):
    files = filling(lambda: filling.area.remove_row(row))
    assert files == LIST[:row] + LIST[row + 1:]


def test_a_song_moved_while_the_queue_fills_costs_no_other(filling):
    files = filling(lambda: filling.area.move_row("1"))
    assert files[15:17] == LIST[15:17][::-1] and Counter(files) == Counter(LIST)


def test_shuffle_while_the_queue_fills_costs_no_song(filling):
    assert Counter(filling(lambda: filling.area.shuffle())) == Counter(LIST)


def test_files_that_kodi_does_not_find_cost_no_other(filling):
    assert filling(missing=LIST[10:20]) == LIST[:10] + LIST[20:]


def test_a_change_in_each_part_costs_no_song(filling):
    changes = []

    def change():
        changes.append(1)
        filling.area.enqueue([{"file": f"/fixtures/Music/New {len(changes)}.flac"}], True)
        filling.state.then = change

    files = filling(change)
    assert len(changes) > 2 and in_order(files) == LIST and len(files) == len(LIST) + len(changes)


@pytest.mark.parametrize("before", [[], OTHER])
@pytest.mark.parametrize("songs, late", [(3, True), (900, True), (300, False)])
def test_what_kodi_plays_instead_keeps_its_own_queue(filling, before, songs, late):
    """Kodi tells of it later than the other queue is there. With as many songs as have arrived the helper has to be told."""
    filling.player.files[:], filling.player.audio = before, False
    other = [f"/fixtures/Music/Other/{n}.flac" for n in range(songs)]

    def folder_opened():
        filling.player.files[:] = other
        if late:
            filling.state.told += 1
        else:
            filling.area.queue_cleared()

    assert filling(folder_opened) == other


def test_a_second_list_replaces_the_one_that_is_still_filling(filling):
    assert filling(lambda: filling.area.queue_up(OTHER)) == OTHER


def test_clear_queue_ends_the_filling(filling):
    assert filling(lambda: filling.area.queue_clear()) == LIST[:1]


def test_close_ends_the_filling(filling):
    assert filling(lambda: filling.area.close()) == []


def test_no_monitor_is_there_while_the_queue_fills(filling, monkeypatch):
    """Kodi keeps every word for a monitor that does not wait, and all others hear slower for it."""
    monkeypatch.setattr(filling.area.xbmc, "Monitor", None)
    assert filling() == LIST


@pytest.mark.parametrize("before", [[], OTHER])
def test_the_queue_is_as_long_as_kodi_says_and_not_as_its_label_still_says(filling, monkeypatch, before):
    """Kodi draws its labels later than it takes songs. A length that is too short would make the helper take its own emptying for somebody else's."""
    filling.player.files[:] = before
    waited, label, wait_for = [], filling.player.label, filling.area.kodi.wait_for
    monkeypatch.setattr(filling.area.xbmc, "getInfoLabel", lambda name: "0" if name == "Playlist.Length(music)" else label(name))
    monkeypatch.setattr(filling.area.kodi, "wait_for", lambda check, steps=1: waited.append(wait_for(check, steps)) or waited[-1])
    assert filling() == LIST
    assert all(waited)


def test_the_word_of_an_emptied_queue_counts_while_the_next_one_is_measured(filling, monkeypatch):
    area, call = filling.area, filling.area.kodi.call
    area.WAITING["echoes"] = 1

    def told_meanwhile(method, params):
        if method == "Playlist.GetProperties":
            area.queue_cleared()
        return call(method, params)

    filling.player.files[:], filling.player.audio = OTHER, False
    monkeypatch.setattr(area.kodi, "call", told_meanwhile)
    area.clear_queue()
    assert area.WAITING["echoes"] == 1, "one word has come and one is still to come"
