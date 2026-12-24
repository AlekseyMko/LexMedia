"""Play on a long list of films: the picture comes after the first of them, the rest follows while it plays."""
import importlib
from collections import Counter
from types import SimpleNamespace

import pytest

LIST = [f"/films/{number}.mkv" for number in range(1203)]
OTHER = "/films/other.mkv"
SOON = 60


@pytest.fixture
def videos(area, monkeypatch):
    """Kodi's queue of films. It leaves out the files in `missing`. `then` runs once, after films have come behind the one that plays. `looked_up` runs
    once before they come: Kodi looks for the files of a call first, which takes a second or two on a weak box."""
    module = area.module
    state = SimpleNamespace(files=[], missing=set(), opened=[], then=lambda: None, looked_up=lambda: None, stopping=False)

    def call(method, params):
        if method.startswith("Playlist."):
            assert params["playlistid"] == 1
        if method == "Playlist.Clear":
            state.files = []
        elif method == "Playlist.Remove":
            state.files = state.files[:params["position"]] + state.files[params["position"] + 1:]
        elif method == "Playlist.Add":
            if state.opened:
                looked_up, state.looked_up = state.looked_up, lambda: None
                looked_up()
            state.files = state.files +[item["file"] for item in params["item"] if item["file"] not in state.missing]
            if state.opened:
                then, state.then = state.then, lambda: None
                then()
        elif method == "Playlist.GetProperties":
            return {"size": len(state.files)}
        elif method == "Playlist.GetItems":
            return {"items": [{"file": file} for file in state.files[params["limits"]["start"]:params["limits"]["end"]]], "limits": {"total": len(state.files)}}
        elif method == "Player.Open":
            item = params["item"]
            state.opened.append(SimpleNamespace(film=(state.files[item.get("position", 0):] or [""])[0], behind=len(state.files), shuffled=params["options"]["shuffled"]))
        return "OK"

    def play(at=0, files=LIST, **how):
        module.start_playlist(files, False, at, **how)
        return state.files

    monkeypatch.setattr(module.kodi, "call", call)
    monkeypatch.setattr(module.xbmc, "Monitor", lambda: SimpleNamespace(waitForAbort=lambda _: state.stopping, abortRequested=lambda: state.stopping))
    state.play = play
    return state


def test_the_first_film_starts_before_the_rest_is_handed_over(videos):
    assert videos.play() == LIST
    (opened,) = videos.opened
    assert opened.film == LIST[0] and opened.behind <= SOON and not opened.shuffled


@pytest.mark.parametrize("at", [0, 7, 49, 50, 700, 1202])
def test_ok_on_a_row_plays_its_film_whatever_is_gone_before_it(videos, at):
    videos.missing = {file for file in LIST[:at][::3]}
    files = videos.play(at)
    assert [opened.film for opened in videos.opened] == [LIST[at]]
    assert files == [file for file in LIST if file not in videos.missing]


def test_ok_on_the_second_of_two_equal_rows_goes_on_after_it(videos):
    files = [*LIST[:80], LIST[3], *LIST[80:90]]
    videos.missing = {LIST[0]}
    videos.play(80, files)
    assert videos.opened[0].film == LIST[3] and videos.files[79:] == [LIST[3], *LIST[80:90]] and videos.opened[0].behind > 79


@pytest.mark.parametrize("gone, plays", [(LIST[700:701], LIST[701]), (LIST[700:900], LIST[900])])
def test_a_film_that_is_gone_gives_way_to_the_next_one(videos, gone, plays):
    videos.missing = set(gone)
    videos.play(700)
    assert [opened.film for opened in videos.opened] == [plays]


def test_shuffle_plays_every_film_once_and_starts_as_soon(videos):
    files = videos.play(shuffled=True)
    assert files != LIST and Counter(files) == Counter(LIST)
    (opened,) = videos.opened
    assert opened.shuffled and opened.behind <= SOON
    assert set(files[:SOON]) != set(LIST[:SOON]), "the first films are from the whole list"


def test_a_part_whose_films_are_all_gone_ends_nothing(videos):
    videos.missing = set(LIST[100:400])
    assert videos.play() == LIST[:100] + LIST[400:]


def other_film(videos):
    videos.files = [OTHER]


def same_film(videos):
    videos.files = LIST[:1]


def other_list(videos):
    videos.play(files=[OTHER, *LIST[5:9]])


@pytest.mark.parametrize("meanwhile", [other_film, same_film, other_list])
def test_what_is_played_meanwhile_keeps_its_own_queue(videos, meanwhile):
    seen = []
    videos.then = lambda: (meanwhile(videos), seen.extend(videos.files))
    assert videos.play() == seen and len(seen) < 6


@pytest.mark.parametrize("other", [[OTHER], [OTHER, LIST[3], "/films/last.mkv"], [LIST[60]]])
def test_films_that_come_into_the_queue_of_another_film_are_taken_back(videos, other):
    videos.looked_up = lambda: setattr(videos, "files", list(other))
    assert videos.play() == other


def test_the_same_list_started_again_has_every_film_once(videos):
    videos.then = lambda: videos.play()
    assert videos.play() == LIST and len(videos.opened) == 2


def test_the_end_of_kodi_ends_the_filling(videos):
    videos.then = lambda: setattr(videos, "stopping", True)
    assert len(videos.play()) < 200


@pytest.mark.parametrize("shuffled", [False, True])
def test_a_playlist_of_songs_goes_the_way_of_other_music(area, monkeypatch, shuffled):
    from lexmedia import area_music
    started = []
    monkeypatch.setattr(area_music, "queue_up", lambda files, **how: started.append((files, how)))
    area.props["pl.name"] = "Evening Mix"
    area.module.start_playlist(LIST, True, 9, shuffled)
    assert started == [(LIST, {"shuffled": shuffled, "source": "Evening Mix", "first": 9})]


@pytest.mark.parametrize("first", [0, 3, 60, 119])
def test_music_starts_at_the_song_itself_too(music_area, monkeypatch, first):  # noqa: F811
    area, player = music_area
    songs, opened = [f"/fixtures/Music/Mix/{number:03}.flac" for number in range(120)], []
    missing = {song for song in songs[:first][::2]}

    def call(method, params):
        if method == "Playlist.Add":
            player.files.extend(item["file"] for item in params["item"] if item["file"] not in missing)
        if method == "Player.Open":
            opened.append(player.files[params["item"]["position"]])
        return player.call(method, params)

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area, "wait_for", lambda check: check())
    monkeypatch.setattr(area, "keep", lambda *_: None)
    area.queue_up(songs, first=first)
    assert opened == [songs[first]] and player.files == [song for song in songs if song not in missing]


music_area = importlib.import_module("test_kodi_skin_queue_edits").music_area
