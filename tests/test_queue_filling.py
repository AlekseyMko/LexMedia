"""A long list goes into Kodi's queue in parts, while the queue can be changed already."""
from collections import Counter
from types import SimpleNamespace

import pytest

from test_kodi_skin_queue_edits import music_area  # noqa: F401

LIST = [f"/fixtures/Music/All/{n:04}.flac" for n in range(1200)]
OTHER = [f"/fixtures/Music/Other/{n}.flac" for n in range(3)]
NEW = [{"file": "/fixtures/Music/New.flac"}]


@pytest.fixture
def filling(music_area, monkeypatch):  # noqa: F811
    """Kodi tells the helper about an emptied queue a moment later. `then` runs once, after the second part has arrived."""
    area, player = music_area
    state = SimpleNamespace(then=lambda: None, told=0, missing=set(), random=False)

    def tell():
        while state.told:
            state.told -= 1
            area.queue_cleared()

    def call(method, params):
        if method == "Playlist.Clear" and player.files:
            state.told += 1
        if method == "Playlist.Add":
            player.files.extend(item["file"] for item in params["item"] if item["file"] not in state.missing)
            tell()
            if len(player.files) > area.FIRST_BATCH:
                then, state.then = state.then, lambda: None
                then()
        if method == "Player.Open":
            player.audio, player.at = True, params["item"]["position"]
        if method == "Player.SetShuffle":
            state.random = params["shuffle"]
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


@pytest.mark.parametrize("after_current,place", [(True, 1), (False, 300)])
def test_a_song_put_in_while_the_queue_fills_costs_no_other(filling, after_current, place):
    files = filling(lambda: filling.area.enqueue(NEW, after_current))
    assert files.index(NEW[0]["file"]) == place
    assert in_order(files) == LIST and len(files) == len(LIST) + 1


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


def test_the_end_of_kodi_ends_the_filling(filling, monkeypatch):
    monkeypatch.setattr(filling.area.xbmc, "Monitor", lambda: SimpleNamespace(abortRequested=lambda: len(filling.player.files) > 300))
    assert len(filling()) == 550


@pytest.mark.parametrize("before", [[], OTHER])
def test_the_queue_is_as_long_as_kodi_says_and_not_as_its_label_still_says(filling, monkeypatch, before):
    """Kodi draws its labels later than it takes songs. A length that is too short would make the helper take its own emptying for somebody else's."""
    filling.player.files[:] = before
    waited, label, wait_for = [], filling.player.label, filling.area.kodi.wait_for
    monkeypatch.setattr(filling.area.xbmc, "getInfoLabel", lambda name: "0" if name == "Playlist.Length(music)" else label(name))
    monkeypatch.setattr(filling.area.kodi, "wait_for", lambda check, steps=1: waited.append(wait_for(check, steps)) or waited[-1])
    assert filling() == LIST
    assert waited and all(waited)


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
