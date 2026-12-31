"""Songs added while the queue is shuffled, and Shuffle off after that. Kodi keeps the first order as a number in every song."""
from random import Random
from types import SimpleNamespace

import pytest

from test_kodi_skin_queue_edits import music_area, saved  # noqa: F401

ALBUM = [f"/fixtures/Music/Album/{number:02}.flac" for number in range(1, 25)]
NEW = [f"/fixtures/Music/New/{number}.flac" for number in range(1, 5)]
OTHER = [f"/fixtures/Music/Other/{number}.flac" for number in range(1, 7)]
LONG = [f"/fixtures/Music/All/{number:04}.flac" for number in range(700)]
PHONE = "/fixtures/Music/From a phone.flac"
CUE = "/fixtures/Music/Live.flac"
SONG = 9
PLAYS = pytest.mark.parametrize("plays", ["music", "nothing", "a film", "a station"])


class Kodi:
    """The music queue as CPlayList and CPlayListPlayer of Kodi 21.3 keep it. `at` is the place Kodi goes on from while music plays, and `heard` the song
    that sounds: they are the same as long as nobody spoils the queue. `played`: a queue that has never played is mixed as a whole with every song that
    comes. `then` runs before Kodi answers a call of the helper, `asked`. `gap`: for how many calls Kodi has no player yet for the next song."""

    def __init__(self, player, luck):
        self.player, self.luck = player, luck
        self.songs, self.at, self.random, self.played, self.plays, self.heard = [], SONG, False, True, "music", None
        self.then, self.asked, self.gap = lambda: None, None, 0

    def tell(self):
        self.player.files[:] = [song.file for song in self.songs]
        self.player.audio, self.player.radio = self.plays in ("music", "a station") and not self.gap, self.plays == "a station"
        if self.plays == "music":
            self.player.at = self.at

    def play(self, place):
        self.at, self.plays, self.played = place, "music", True
        self.heard = self.songs[place]
        self.tell()

    def insert(self, songs, place=None):
        size = len(self.songs)
        for number, song in enumerate(songs):
            if place is None or place >= size:
                song.order = len(self.songs)
                self.songs.append(song)
                continue
            here = place + number
            for later in self.songs[here:]:
                later.order += later.order >= here
            song.order = here
            self.songs.insert(here, song)

    def told_to_insert(self, songs, place=None):
        size = len(self.songs)
        self.insert(songs, place)
        if self.random:
            self.mix(0 if not self.played else {"music": self.at + 2, "a station": 1}.get(self.plays, size))
        elif place is not None and self.plays == "music" and self.at >= place:
            self.at += 1

    def mix(self, start=0):
        rest = self.songs[start:]
        self.luck.shuffle(rest)
        self.songs[start:], self.random = rest, True

    def sort(self):
        """Kodi's sort tells nothing of songs with the same number."""
        self.luck.shuffle(self.songs)
        self.songs.sort(key=lambda song: song.order)
        self.random = False

    def set_shuffle(self, on):
        if self.plays in ("a film", "a station") or on == self.random:
            return
        order = self.songs[self.at].order
        if on:
            self.mix()
        else:
            self.sort()
        self.at = next(place for place, song in enumerate(self.songs) if song.order == order)

    def remove(self, place):
        if self.plays == "music" and place == self.at:
            return {}
        if place >= len(self.songs):
            return "OK"
        gone =self.songs.pop(place)
        for song in self.songs:
            song.order -= song.order > gone.order
        self.at -= self.plays == "music" and self.at >= place
        return "OK"

    def call(self, method, params):
        self.asked, self.gap = method, max(0, self.gap - 1)
        self.then()
        answer = self.answer(method, params)
        self.tell()
        return answer

    def answer(self, method, params):
        if method == "Playlist.GetItems":
            limits = params.get("limits", {})
            return {"items": [{"file": song.file, "id": song.id} for song in self.songs[limits.get("start", 0):limits.get("end")]]}
        if method == "AudioLibrary.GetSongs":
            return {"limits": {"total": 3 if {"field": "filename", "operator": "is", "value": "Live.flac"} in params["filter"]["and"] else 1}}
        if method in ("Playlist.Add", "Playlist.Insert"):
            self.told_to_insert([song(item.get("file", CUE), item.get("songid", 0)) for item in params["item"]], params.get("position"))
        elif method == "Playlist.Clear":
            self.songs = []
            self.random = self.played = False
        elif method == "Playlist.Remove":
            return self.remove(params["position"])
        elif method == "Playlist.Swap":
            one, other = params["position1"], params["position2"]
            if max(one, other) >= len(self.songs):
                return "OK"
            self.songs[one], self.songs[other] = self.songs[other], self.songs[one]
            if not self.random:
                self.songs[one].order, self.songs[other].order = self.songs[other].order, self.songs[one].order
            if self.plays == "music":
                self.at = {one: other, other: one}.get(self.at, self.at)
        elif method == "Player.Open":
            self.set_shuffle(params["options"]["shuffled"])
            self.play(params["item"]["position"])
        elif method == "Player.SetShuffle":
            self.set_shuffle(params["shuffle"])
        else:
            return self.player.call(method, params)
        return "OK"

    def files(self):
        return [song.file for song in self.songs]

    def whole(self):
        """Each song has a number of its own, and the song that sounds is the one that Kodi goes on from."""
        return sorted(song.order for song in self.songs) == list(range(len(self.songs))) and (self.plays != "music" or self.songs[self.at] is self.heard)

    def first_order(self):
        return [song.file for song in sorted(self.songs, key=lambda song: song.order)]


def song(file, number=0):
    return SimpleNamespace(file=file, id=number, marks={}, order=None)


@pytest.fixture(params=range(3))
def kodi(request, music_area, monkeypatch):  # noqa: F811
    """Song 10 of 24 plays and Shuffle is on."""
    area, player = music_area
    self = Kodi(player, Random(request.param))

    class Entry:
        """What Kodi's Python gives for a song of the queue: the song itself and no copy."""

        def __init__(self, itself):
            self.itself = itself

        def getPath(self):
            return self.itself.file

        def getProperty(self, name):
            return self.itself.marks.get(name, "")

        def setProperty(self, name, value):
            self.itself.marks[name] = value

    class PlayList:
        """What a script does with the queue goes past the player, so its place stays."""

        def __init__(self, _):
            pass

        def __getitem__(self_, place):
            return Entry(self.songs[place])

        def size(self_):
            return len(self.songs)

        def add(self_, path, item, index):
            self.insert([item.itself if isinstance(item, Entry) else song(path)], None if index < 0 else index)
            self.tell()

    tag = SimpleNamespace(setTitle=lambda _: None, setArtist=lambda _: None, setAlbum=lambda _: None, setDbId=lambda *_: None)
    visible = {"Playlist.IsRandom(music)": lambda: self.random, "Player.HasMedia": lambda: self.plays != "nothing" and not self.gap}
    monkeypatch.setattr(area, "put", player.helper_put)
    monkeypatch.setattr(area, "wait_for", lambda check: check())
    monkeypatch.setattr(area.kodi, "call", self.call)
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: visible[condition]() if condition in visible else player.visible(condition))
    monkeypatch.setattr(area.xbmc, "getInfoLabel", lambda name: ("" if self.plays != "music" else str(self.at + 1)) if name == "MusicPlayer.PlaylistPosition" else player.label(name))
    monkeypatch.setattr(area.xbmc, "PLAYLIST_MUSIC", 0, raising=False)
    monkeypatch.setattr(area.xbmc, "PlayList", PlayList, raising=False)
    monkeypatch.setattr(area.xbmcgui, "ListItem", lambda label, path: SimpleNamespace(getMusicInfoTag=lambda: tag), raising=False)

    def begin(plays="music", played=True, files=ALBUM, at=SONG):
        self.songs, self.random = [], False
        self.insert([song(file) for file in files])
        self.play(at)
        area.shuffle()
        self.plays, self.played = plays, played
        area.mark_waiting(-1 if plays == "music" else self.at)
        self.tell()
        area.keep("queue")
        return self.files()

    def here():
        """The place of the song that plays or waits."""
        return self.at if self.plays == "music" else int(player.getProperty("lm.queue.at"))

    def shuffle_off():
        """After a film or a station the song goes on first, for Kodi does not shuffle under them."""
        if self.plays in ("a film", "a station"):
            self.play(here())
        area.shuffle()
        assert not self.random and self.whole()

    self.area, self.begin, self.here, self.shuffle_off = area, begin, here, shuffle_off
    return self


def songs(files):
    return [{"file": file, "title": "New"} for file in files]


def parts(*numbers):
    """Songs of one file with a cue sheet."""
    return [{"file": CUE, "songid": number} for number in numbers]


@PLAYS
@pytest.mark.parametrize("pressed", [pytest.param([NEW[:1]], id="a song"), pytest.param([NEW[:1], NEW[1:2], NEW[2:3]], id="one after another"), pytest.param([NEW], id="an album"),
                                     pytest.param([NEW[:1], NEW[1:]], id="an album after a song")])
def test_play_next_in_a_shuffled_queue_plays_next_in_both_orders(kodi, plays, pressed):
    mixed = kodi.begin(plays)
    for files in pressed:
        kodi.area.enqueue(songs(files), True)
    new = [file for files in reversed(pressed) for file in files]
    assert kodi.files()[:len(new) + 1] == [ALBUM[SONG], *new] and sorted(kodi.files()) == sorted([*mixed, *new])
    assert kodi.random and kodi.here() == 0 and kodi.whole()
    assert saved(kodi.area)[:2] == (kodi.files(), 0)
    kodi.shuffle_off()
    assert kodi.files() == [*ALBUM[:SONG + 1], *new, *ALBUM[SONG + 1:]] and kodi.here() == SONG
    assert saved(kodi.area)[:2] == (kodi.files(), SONG)


@PLAYS
def test_a_song_added_to_the_end_of_a_shuffled_queue_stands_there_in_both_orders(kodi, plays):
    mixed = kodi.begin(plays)
    for file in NEW:
        kodi.area.enqueue(songs([file]), False)
    assert kodi.files() == [*mixed, *NEW]
    kodi.shuffle_off()
    assert kodi.files() == [*ALBUM, *NEW] and kodi.here() == SONG


@PLAYS
@pytest.mark.parametrize("played", [True, False])
@pytest.mark.parametrize("after_current", [True, False])
@pytest.mark.parametrize("numbers", [[31], [33, 31, 32]])
def test_parts_of_a_file_go_to_their_place_though_kodi_mixes_the_queue_for_them(kodi, plays, played, after_current, numbers):
    """`played`: not so in a queue that came back at the start of Kodi."""
    kodi.begin(plays, played=played or plays == "music")
    kodi.area.enqueue(songs(NEW[:2]), True)
    kodi.area.enqueue(parts(*numbers), after_current)
    those = [song.id or song.file for song in kodi.songs]
    assert those[:3] == ([ALBUM[SONG], *numbers, *NEW][:3] if after_current else [ALBUM[SONG], *NEW[:2]]) and kodi.here() == 0 and kodi.whole()
    assert after_current or those[-len(numbers):] == numbers
    kodi.shuffle_off()
    following = [*(numbers if after_current else []), *NEW[:2], *ALBUM[SONG + 1:], *([] if after_current else numbers)]
    assert [song.id or song.file for song in kodi.songs] == [*ALBUM[:SONG + 1], *following]


def test_play_next_behind_a_part_of_a_file_takes_that_part_for_no_other(kodi):
    kodi.begin()
    kodi.area.enqueue(parts(31, 32, 33), True)
    kodi.play(2)
    kodi.area.enqueue(songs(NEW[:1]), True)
    assert [song.id or song.file for song in kodi.songs[:5]] == [ALBUM[SONG], 31, 32, NEW[0], 33] and kodi.at == 2
    kodi.shuffle_off()
    assert [song.id or song.file for song in kodi.songs[SONG:SONG + 4]] == [ALBUM[SONG], 32, NEW[0], 33]


@pytest.mark.parametrize("added", [songs(ALBUM[3:4]), parts(31)], ids=["a song", "a part of a file"])
def test_a_song_that_is_in_the_queue_already_is_told_from_the_new_one(kodi, added):
    files = [*ALBUM[:4], CUE, *ALBUM[4:]]
    kodi.begin(files=files)
    old = next(song for song in kodi.songs if song.file == added[0]["file"])
    old.id = added[0].get("songid", 0)
    kodi.area.enqueue(added, True)
    kodi.shuffle_off()
    assert kodi.files() == [*files[:SONG + 1], old.file, *files[SONG + 1:]] and kodi.songs[files.index(old.file)] is old


@pytest.mark.parametrize("heard", [1, 2, 3])
@pytest.mark.parametrize("plays", ["music", "nothing"])
def test_shuffle_off_after_an_added_song_has_begun_goes_on_behind_the_one_before(kodi, plays, heard):
    """Those that were heard before it stay at the end of the first order."""
    kodi.begin()
    kodi.area.enqueue(songs(NEW[:3]), True)
    kodi.play(heard)
    kodi.area.keep("queue")
    kodi.plays = plays
    kodi.area.mark_waiting(-1 if plays == "music" else heard)
    kodi.tell()
    kodi.shuffle_off()
    assert kodi.here() == SONG + 1 and saved(kodi.area)[:2] == (kodi.files(), SONG + 1)
    assert kodi.files() == [*ALBUM[:SONG + 1], *NEW[heard - 1:3], *ALBUM[SONG + 1:], *NEW[:heard - 1]]


def test_songs_added_behind_one_that_was_added_follow_it_in_both_orders(kodi):
    kodi.begin()
    kodi.area.enqueue(songs(NEW[:2]), True)
    kodi.play(1)
    kodi.area.enqueue(songs(NEW[2:]), True)
    assert kodi.files()[1:5] == [NEW[0], NEW[2], NEW[3], NEW[1]]
    kodi.shuffle_off()
    assert kodi.files() == [*ALBUM[:SONG + 1], NEW[0], NEW[2], NEW[3], NEW[1], *ALBUM[SONG + 1:]] and kodi.at == SONG + 1


def test_the_music_goes_on_when_the_songs_before_an_added_one_are_gone(kodi):
    kodi.begin()
    kodi.area.enqueue(songs(NEW[:1]), True)
    kodi.play(1)
    kodi.area.remove_row(0)
    kodi.shuffle_off()
    assert kodi.files() == [NEW[0], *ALBUM[:SONG], *ALBUM[SONG + 1:]] and kodi.at == 0


def test_an_added_song_that_begins_while_shuffle_goes_off_is_in_the_queue_once(kodi):
    """The last song of the first order plays, so Kodi goes on to the added ones, which stand behind it."""
    for call in CALLS:
        kodi.begin(at=len(ALBUM) - 1)
        kodi.area.enqueue(songs(NEW), True)
        happened = after(kodi, call, lambda: next_song(kodi), False)
        kodi.area.shuffle()
        kodi.then = lambda: None
        if not happened():
            return
        assert kodi.whole() and sorted(kodi.files()) == sorted([*ALBUM, *NEW]) and kodi.files()[:len(ALBUM) - 1] == ALBUM[:-1], call


def test_shuffle_leaves_the_queue_to_nobody_until_it_is_done(kodi, monkeypatch):
    """Else a list that still loads, or another press, puts songs in between."""
    held = []

    class Lock:
        def __enter__(self):
            held.append(1)

        def __exit__(self, *_):
            held.pop()

    kodi.begin()
    kodi.area.enqueue(songs(NEW), True)
    monkeypatch.setattr(kodi.area, "SESSION_LOCK", Lock())
    for _ in range(2):
        seen = []
        kodi.then = lambda: seen.append((kodi.asked, len(held)))
        kodi.area.shuffle()
        kodi.then = lambda: None
        assert len(seen) > 3 and all(count for _, count in seen)


def test_an_added_song_is_like_the_others_once_shuffle_was_off(kodi):
    kodi.begin()
    kodi.area.enqueue(songs(NEW[:2]), True)
    kodi.shuffle_off()
    order = kodi.files()
    kodi.play(3)
    kodi.call("Player.SetShuffle", {"shuffle": True})
    kodi.shuffle_off()
    assert kodi.files() == order
    for place in (3, 20, SONG + 1):
        kodi.play(place)
        kodi.area.shuffle()
        assert kodi.random and kodi.at == 0
        kodi.shuffle_off()
        assert kodi.files() == order and kodi.at == place


def test_a_phone_that_turns_shuffle_off_finds_the_added_song_at_the_end_and_nothing_is_remembered_later(kodi):
    kodi.begin()
    kodi.area.enqueue(songs(NEW[:1]), True)
    kodi.call("Player.SetShuffle", {"shuffle": False})
    assert kodi.files() == [*ALBUM, NEW[0]] and kodi.whole()
    kodi.area.shuffle()
    kodi.shuffle_off()
    assert kodi.files() == [*ALBUM, NEW[0]] and kodi.at == SONG


def test_shuffle_off_on_a_phone_and_on_again_there_leaves_the_waiting_queue_whole(kodi):
    kodi.begin("nothing")
    kodi.area.enqueue(songs(NEW[:1]), True)
    kodi.random = False
    kodi.sort()
    kodi.tell()
    kodi.area.shuffle()
    assert kodi.files()[0] == ALBUM[SONG] and kodi.here() == 0
    kodi.shuffle_off()
    assert kodi.files() == [*ALBUM, NEW[0]] and kodi.here() == SONG


def test_a_song_that_a_phone_adds_moves_no_song_that_is_to_play_next_in_the_first_order(kodi):
    """Kodi mixes all but the next song anew."""
    kodi.begin()
    kodi.area.enqueue(songs(NEW[:3]), True)
    kodi.call("Playlist.Add", {"item": [{"file": PHONE}]})
    kodi.area.enqueue(songs(NEW[3:]), True)
    assert kodi.files()[:5] == [ALBUM[SONG], NEW[3], *NEW[:3]]
    kodi.call("Playlist.Add", {"item": [{"file": PHONE}]})
    kodi.shuffle_off()
    assert kodi.files() == [*ALBUM[:SONG + 1], NEW[3], *NEW[:3], *ALBUM[SONG + 1:], PHONE, PHONE]


@pytest.mark.parametrize("change, left", [
    (lambda kodi: kodi.area.remove_row(2), [*ALBUM[:SONG + 1], NEW[0], NEW[2], *ALBUM[SONG + 1:]]),
    (lambda kodi: kodi.area.queue_clear(), [ALBUM[SONG]]),
    (lambda kodi: (kodi.play(1), kodi.area.queue_clear()), [ALBUM[SONG], NEW[0]])], ids=["the cross", "Clear queue", "Clear queue under the added song"])
def test_an_added_song_that_is_removed_is_forgotten(kodi, change, left):
    kodi.begin()
    kodi.area.enqueue(songs(NEW[:3]), True)
    change(kodi)
    kodi.shuffle_off()
    assert kodi.files() == left


def test_another_queue_knows_nothing_of_the_songs_added_to_the_one_before(kodi):
    kodi.begin()
    kodi.area.enqueue(songs(NEW), True)
    kodi.area.queue_up([*OTHER, *NEW], shuffled=True, song_ids=[0] * 10)
    kodi.shuffle_off()
    assert kodi.files() == [*OTHER, *NEW]


def test_songs_that_play_next_stand_next_after_every_part_of_a_list_that_still_loads(kodi, monkeypatch):
    """Kodi mixes all but the next song anew with every part. The presses come between the parts."""
    waiting, held = [NEW[1], NEW[0]], []

    class Lock:
        def __enter__(self):
            held.append(1)

        def __exit__(self, *_):
            held.pop()
            if held:
                return
            if len(waiting) < 2 and kodi.random:
                pressed = [file for file in NEW[1::-1] if file not in waiting]
                assert kodi.files()[1:len(pressed) + 1] == pressed
            if waiting and kodi.random:
                kodi.area.enqueue(songs([waiting.pop()]), True)

    monkeypatch.setattr(kodi.area, "SESSION_LOCK", Lock())
    kodi.area.queue_up(LONG, shuffled=True, song_ids=[0] * len(LONG))
    assert not waiting and kodi.files()[1:3] == NEW[1::-1] and len(kodi.songs) == len(LONG) + 2
    kodi.shuffle_off()
    playing = LONG.index(kodi.heard.file)
    assert kodi.files() == [*LONG[:playing + 1], *NEW[1::-1], *LONG[playing + 1:]]


def after(kodi, call, act, of_others):
    """`act` once, right before the call of this number that Kodi answers. What `of_others` changes in the queue never comes between the look at a place there and
    the change of that place: this takes a millisecond, and Kodi has no way to do both at once."""
    left = [call]

    def then():
        left[0] -= 1
        if left[0] == 0 and of_others and kodi.asked in ("Playlist.Swap", "Playlist.Remove"):
            left[0] = 1
        elif left[0] == 0:
            act()
    kodi.then = then
    return lambda: left[0] <= 0


CALLS = range(1, 60)


def next_song(kodi):
    if kodi.at + 1 < len(kodi.songs):
        kodi.play(kodi.at + 1)


def next_song_later(kodi):
    next_song(kodi)
    kodi.gap = 5
    kodi.tell()


HAPPENS = {"the next song begins": next_song, "the next song is on its way": next_song_later, "a phone adds a song": lambda kodi: kodi.told_to_insert([song(PHONE)]),
           "a phone removes a song": lambda kodi: kodi.remove(kodi.at + 3)}
PRESSES = {"a song": lambda kodi: kodi.area.enqueue(songs(NEW[2:3]), True), "an album": lambda kodi: kodi.area.enqueue(songs(NEW[2:]), True),
           "a part": lambda kodi: kodi.area.enqueue(parts(31), True), "to the end": lambda kodi: kodi.area.enqueue(parts(31), False),
           "Shuffle off": lambda kodi: kodi.area.shuffle(), "the cross": lambda kodi: kodi.area.remove_row(4)}


@pytest.mark.parametrize("heard", [0, 1, 2])
@pytest.mark.parametrize("happens", HAPPENS)
@pytest.mark.parametrize("press", PRESSES)
def test_nothing_that_happens_in_the_middle_of_a_press_spoils_the_order(kodi, press, happens, heard):
    """At every call of the press. `heard`: how many added songs have begun."""
    for call in CALLS:
        kodi.begin()
        kodi.area.enqueue(songs(NEW[:2]), True)
        kodi.play(heard)
        happened = after(kodi, call, lambda: HAPPENS[happens](kodi), not happens.startswith("the next song"))
        PRESSES[press](kodi)
        kodi.then = lambda: None
        if not happened():
            return
        assert kodi.whole(), call
        following = kodi.files()[kodi.at + 1:]
        assert following, "the music goes on"
        if kodi.random:
            kodi.shuffle_off()
        old = [file for file in kodi.files() if file in ALBUM]
        assert old == sorted(old), call


@pytest.mark.parametrize("press", PRESSES)
def test_another_queue_that_starts_in_the_middle_of_a_press_gets_no_song_of_the_old_one(kodi, press):
    """A song that was asked for may still come into it."""
    def start():
        kodi.songs, kodi.random = [], False
        kodi.insert([song(file) for file in OTHER])
        kodi.play(2)
        kodi.area.queue_cleared()

    for call in CALLS:
        kodi.begin()
        kodi.area.enqueue(songs(NEW[:2]), True)
        happened = after(kodi, call, start, True)
        try:
            PRESSES[press](kodi)
        except IndexError:  # as in Kodi: a place that the new queue does not have
            pass
        kodi.then = lambda: None
        if not happened():
            return
        assert kodi.whole() and [file for file in kodi.files() if file in OTHER] == OTHER or press == "the cross", call
        assert not {*ALBUM, *NEW[:2]} & {*kodi.files()}, call
