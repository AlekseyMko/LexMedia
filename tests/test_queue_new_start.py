"""Music that is started while a long list still goes into the queue replaces that list. Kodi looks for the songs of a call before it adds them, so
those of the old list can arrive after the new queue is there."""
import threading
from collections import Counter
from random import Random
from types import SimpleNamespace

import pytest

from test_kodi_skin_queue_edits import music_area  # noqa: F401

LIST = [f"/fixtures/Music/All/{n:04}.flac" for n in range(1200)]
ALBUM = [f"/fixtures/Music/Album/{n}.flac" for n in range(3)]
PART = LIST[50:300]
NUMBERS = {file: number for number, file in enumerate(LIST, 1)}
ROW = "Container(51).ListItemNoWrap(0)"
PATIENCE = 5


class Lock:
    """The lock of the queue. It says when another thread wants it, and that thread is the next to have it."""

    def __init__(self):
        self.lock, self.wanted, self.served, self.waits, self.depth = threading.RLock(), threading.Event(), threading.Event(), None, 0

    def __enter__(self):
        if not self.lock.acquire(blocking=False):
            self.waits = threading.get_ident()
            self.wanted.set()
            self.lock.acquire()
        self.depth += 1

    def __exit__(self, *_):
        self.depth -= 1
        free = not self.depth
        self.lock.release()
        if free and self.waits == threading.get_ident():
            self.served.set()
        elif free and self.wanted.is_set():
            assert self.served.wait(PATIENCE)


@pytest.fixture
def queue(music_area, monkeypatch):  # noqa: F811
    """`fill` starts the list, `fill_library` the same one by the numbers of its songs, and `bring_back` the kept queue. `during` runs while Kodi looks for
    the songs of the second part of the list or the first one of the kept queue, `landed` once they are in the queue, and `after` when the helper waits
    for a length that the queue does not have. As in Kodi 21.3, songs that go into a shuffled queue mix all songs after the next one, a local file that
    is gone is left out, and Kodi tells of every song that comes or goes and of every emptied queue that had songs, in this order. The helper hears it
    one by one while it waits, all of it in `area.queue_cleared()`, and nothing when `silent`. Each of `marks` runs after one of the helper's own words."""
    area, player = music_area
    labels = {"Container.FolderPath": "/fixtures/Music/Album/", "System.CurrentControlID": "51", "Container(51).NumItems": "3", f"{ROW}.Label": "Album",
              f"{ROW}.FileNameAndPath": "/fixtures/Music/Album/"}
    true, gone, luck = {f"{ROW}.IsFolder"}, set(), Random(1)
    self = SimpleNamespace(area=area, player=player, true=true, gone=gone, album=ALBUM, during=None, landed=None, after=None, random=False,
                           opening=lambda: None, opens=True, parts_before=0, silent=False, marks=[])
    words, cleared = [], area.queue_cleared

    def hear(most=None):
        for word in words[:0 if self.silent else most]:
            words.pop(0)
            if word == "cleared":
                cleared()
            elif word == "added":
                area.queue_grew()
            elif isinstance(word, int):
                area.mark_heard(word)

    def replace(shuffled=False):
        words.extend(["cleared"] * bool(player.files) + ["added"] * len(self.album))
        player.files[:], player.at, player.audio, self.random = self.album, 0, True, shuffled

    def call(method, params):
        before = len(player.files)
        if method == "Playlist.Clear" and before:
            words.append("cleared")
        if method == "Playlist.Remove":
            words.append("removed")
        if method == "JSONRPC.NotifyAll":
            words.append(params["data"])
            if self.marks:
                self.marks.pop(0)()
        if method in ("Playlist.Add", "Playlist.Insert"):
            if self.parts_before:
                self.parts_before -= 1
            elif self.during:
                during, self.during = self.during, None
                during()
            place = params.get("position", len(player.files))
            files = [item["file"] if "file" in item else LIST[item["songid"] - 1] for item in params["item"] if item.get("file") not in gone]
            player.files[place:place] = files
            words.extend(["added"] * len(files))
            if self.random:
                rest = player.files[player.at + 2:]
                luck.shuffle(rest)
                player.files[player.at + 2:] = rest
            if self.landed and not self.during:
                landed, self.landed = self.landed, None
                landed()
            return "OK"
        if method == "Player.Open" and "playlistid" not in params["item"]:
            self.opening()
            if not self.opens:
                return {}
            replace()
            return "OK"
        if method == "Player.Open":
            player.audio, player.at = True, params["item"]["position"]
        if method == "Playlist.GetItems":
            found = player.call(method, params)
            return {**found, "items": [{**item, "id": NUMBERS.get(item["file"], 0)} for item in found["items"]]}
        return player.call(method, params)

    def wait_for(check, steps=1):
        if check():
            return True
        if self.after:
            after, self.after = self.after, None
            after()
        while words and not self.silent and not check():
            hear(1)
        return check()

    def fill(files=LIST, **how):
        player.files.clear()
        player.audio, self.parts_before = False, 1
        area.queue_up(files, **how)
        return player.files

    def fill_library():
        return fill(song_ids=list(NUMBERS.values()))

    def bring_back(files=PART):
        """The part finds an empty queue."""
        player.files.clear()
        player.audio = False
        area.bring_back(area.playback.Kept(files, 0, 0))
        return player.files

    monkeypatch.setattr(area.kodi, "call", call)
    monkeypatch.setattr(area.kodi, "wait_for", wait_for)
    monkeypatch.setattr(area.xbmcvfs, "exists", lambda path: path not in gone)
    monkeypatch.setattr(area.xbmc, "getInfoLabel", lambda name: labels.get(name) or player.label(name))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: self.random if condition == "Playlist.IsRandom(music)" else condition in true or player.visible(condition))
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, *_: replace() if command == "Action(Select)" else None)
    monkeypatch.setattr(area, "give_focus", lambda control: None)
    monkeypatch.setattr(area, "queue_cleared", hear)
    self.fill, self.fill_library, self.bring_back, self.replace = fill, fill_library, bring_back, replace
    return self


def finished(start):
    """`start` in a thread of its own, as every press of a button, to its end."""
    thread = threading.Thread(target=start)
    thread.start()
    thread.join(PATIENCE)
    assert not thread.is_alive(), "the press waits for the list"


def from_the_menu_of_a_folder(queue):
    for name, value in {"kind": "folder", "folder": "1", "title": "Album", "file": "/fixtures/Music/Album/"}.items():
        queue.player.setProperty(f"lm.menu.{name}", value)
    queue.area.play_row()


def from_a_page_of_folders(queue):
    queue.true.add("Control.IsVisible(50) + Container.HasFolders")
    queue.area.play()


STARTS = {
    "a folder's row": lambda queue: queue.area.play_folder("ordered", "0"),
    "a folder's row, shuffled": lambda queue: queue.area.play_folder("shuffled", "0"),
    "a folder's menu": from_the_menu_of_a_folder,
    "a page of folders": from_a_page_of_folders,
    "Play on a page": lambda queue: queue.area.play(),
    "a song's menu": lambda queue: queue.area.play_row(),
    "OK on a song": lambda queue: queue.area.select_row(),
}


@pytest.mark.parametrize("fill", ["fill", "bring_back"])
@pytest.mark.parametrize("start", STARTS)
def test_what_is_started_waits_for_nothing_and_gets_no_song_of_the_old_list(queue, start, fill):
    """The start comes from another thread than the list, which has the lock while Kodi looks for its songs. Kodi tells nothing of the new queue here."""
    queue.during = lambda: finished(lambda: STARTS[start](queue))
    assert getattr(queue, fill)() == ALBUM


def test_another_list_waits_for_the_part_and_replaces_all(queue, monkeypatch):
    lock, area = Lock(), queue.area
    monkeypatch.setattr(area, "SESSION_LOCK", lock)
    other = threading.Thread(target=lambda: area.queue_up(ALBUM))

    def press():
        other.start()
        assert lock.wanted.wait(PATIENCE)

    queue.during = press
    queue.fill()
    other.join(PATIENCE)
    assert not other.is_alive() and queue.player.files == ALBUM


@pytest.mark.parametrize("after_current, place", [(False, len(LIST)), (True, 1)])
def test_a_song_added_while_kodi_looks_for_a_part_goes_in_after_that_part(queue, monkeypatch, after_current, place):
    lock, area = Lock(), queue.area
    monkeypatch.setattr(area, "SESSION_LOCK", lock)
    adding = threading.Thread(target=lambda: area.enqueue([{"file": ALBUM[0]}], after_current))

    def press():
        adding.start()
        assert lock.wanted.wait(PATIENCE)

    queue.during = press
    queue.fill()
    adding.join(PATIENCE)
    assert not adding.is_alive() and queue.player.files == [*LIST[:place], ALBUM[0], *LIST[place:]]


@pytest.mark.parametrize("told", ["during", "after"])
@pytest.mark.parametrize("shuffled", [False, True])
@pytest.mark.parametrize("fill", ["fill", "bring_back"])
def test_music_started_elsewhere_gets_no_song_of_the_old_list(queue, fill, shuffled, told):
    """A phone, a mouse click or Kodi's own menu starts it, and the helper hears of it before or after Kodi's answer about the part."""
    def start():
        queue.replace(shuffled)
        if told == "during":
            queue.area.queue_cleared()

    queue.during = start
    if told == "after":
        queue.after = queue.area.queue_cleared
    files = getattr(queue, fill)()
    assert Counter(files) == Counter(ALBUM) and (shuffled or files == ALBUM)


@pytest.mark.parametrize("shuffled", [False, True])
def test_the_songs_of_the_part_that_were_started_elsewhere_stay(queue, shuffled):
    """One is gone from the disk, so Kodi has left it out of the part."""
    queue.album = [PART[7], ALBUM[0], PART[200], PART[3], PART[100]]
    queue.gone.add(PART[100])
    queue.during = lambda: (queue.replace(shuffled), queue.area.queue_cleared())
    files = queue.fill()
    assert Counter(files) == Counter(queue.album) and (shuffled or files == queue.album)


@pytest.mark.parametrize("fill", ["fill", "bring_back"])
@pytest.mark.parametrize("start", ["a folder's row", "a folder's menu", "a page of folders"])
def test_a_folder_that_does_not_open_costs_the_old_list_no_song(queue, start, fill):
    queue.opens, queue.during = False, lambda: finished(lambda: STARTS[start](queue))
    assert getattr(queue, fill)() == (LIST if fill == "fill" else PART)


@pytest.mark.parametrize("shuffled", [False, True])
@pytest.mark.parametrize("fill", ["fill", "bring_back"])
def test_an_album_that_replaces_the_part_before_the_helper_looks_stays_whole(queue, fill, shuffled):
    """The part has gone with the old queue. Its songs that are there belong to the album."""
    queue.album = [*PART[:12], *ALBUM]
    queue.landed = lambda: (queue.replace(shuffled), queue.area.queue_cleared())
    if fill == "fill":
        queue.during = lambda: None
    assert getattr(queue, fill)() == queue.album


@pytest.mark.parametrize("fill", ["fill", "bring_back"])
@pytest.mark.parametrize("gone", [(), (PART[100],)])
def test_a_folder_that_kodi_reads_for_long_holds_nothing_up_and_keeps_its_songs(queue, fill, gone):
    """The part arrives before the folder is read, so the old queue takes it along. The folder has the same songs."""
    area, read, asked = queue.area, threading.Event(), threading.Event()
    queue.album = [*PART, *ALBUM]
    queue.gone.update(gone)
    queue.opening = lambda: (asked.set(), read.wait(PATIENCE))
    opening = threading.Thread(target=lambda: area.play_folder("ordered", "0"))

    def press():
        opening.start()
        assert asked.wait(PATIENCE)

    queue.during = press
    getattr(queue, fill)()
    assert "Playlist.Remove" not in queue.player.calls, "Kodi may have the new queue by the time it removes"
    assert area.SESSION_LOCK.acquire(blocking=False), "Close and other starts would wait for the folder"
    area.SESSION_LOCK.release()
    read.set()
    opening.join(PATIENCE)
    assert queue.player.files == queue.album


@pytest.mark.parametrize('timing', ['landed', 'during'])
def test_fully_overlapping_replacement(queue, timing):
    queue.album = [*PART[:queue.area.FIRST_BATCH], *ALBUM]
    setattr(queue, timing, lambda: (queue.replace(False), queue.area.queue_cleared()))
    files = queue.bring_back()
    if timing == 'landed':
        assert 'Playlist.Remove' not in queue.player.calls
    assert files == queue.album


OVERLAPS = {
    "the part": lambda part: part,
    "the part at the end": lambda part: [*ALBUM, *part],
    "the part at the start": lambda part: [*part, *ALBUM],
    "the part in the middle, backwards": lambda part: [ALBUM[0], *reversed(part), *ALBUM[1:]],
    "the part twice": lambda part: [*part, *ALBUM, *part],
    "the whole list": lambda part: LIST,
    "a song less than the part": lambda part: part[1:],
    "as many other songs": lambda part: [f"/fixtures/Music/Else/{number}.flac" for number in range(len(part))],
}


def part_of(queue, fill):
    return PART[:queue.area.FIRST_BATCH] if fill == "bring_back" else PART


@pytest.mark.parametrize("heard", ["at once", "one by one"])
@pytest.mark.parametrize("shuffled", [False, True])
@pytest.mark.parametrize("fill", ["fill", "fill_library", "bring_back"])
@pytest.mark.parametrize("timing", ["landed", "during"])
@pytest.mark.parametrize("overlap", OVERLAPS)
def test_a_new_queue_with_the_songs_of_the_part_is_left_as_it_was(queue, overlap, timing, fill, shuffled, heard):
    queue.album = OVERLAPS[overlap](part_of(queue, fill))
    if timing == "landed":
        queue.during = lambda: None
    setattr(queue, timing, lambda: (queue.replace(shuffled), heard == "at once" and queue.area.queue_cleared()))
    files = getattr(queue, fill)()
    assert Counter(files) == Counter(queue.album) and (shuffled or files == queue.album)
    if timing == "landed":
        assert "Playlist.Remove" not in queue.player.calls


@pytest.mark.parametrize("fill", ["fill", "fill_library", "bring_back"])
@pytest.mark.parametrize("first_heard", [True, False])
def test_two_queues_in_a_row_while_kodi_looks_for_the_part(queue, fill, first_heard):
    def twice():
        queue.replace()
        if first_heard:
            queue.area.queue_cleared()
        queue.album = [*part_of(queue, fill), *ALBUM]
        queue.replace()

    queue.during = twice
    assert getattr(queue, fill)() == [*part_of(queue, fill), *ALBUM]


@pytest.mark.parametrize("fill", ["fill", "fill_library", "bring_back"])
def test_the_part_goes_away_with_the_first_of_two_new_queues(queue, fill):
    """It arrives in one queue, and the next one that replaces this has the same songs."""
    def again():
        queue.album = [*ALBUM, *part_of(queue, fill)]
        queue.replace()

    queue.during, queue.landed = queue.replace, again
    assert getattr(queue, fill)() == [*ALBUM, *part_of(queue, fill)]
    assert "Playlist.Remove" not in queue.player.calls


@pytest.mark.parametrize("fill", ["fill", "fill_library", "bring_back"])
@pytest.mark.parametrize("timing", ["landed", "during"])
def test_without_a_word_of_kodi_the_new_queue_loses_no_song(queue, timing, fill):
    """The helper knows of its own start, and not whether the part came before it."""
    queue.album, queue.silent = [*ALBUM, *part_of(queue, fill)], True
    if timing == "landed":
        queue.during = lambda: None
    setattr(queue, timing, lambda: (queue.replace(), queue.area.end_filling()))
    files = getattr(queue, fill)()
    assert "Playlist.Remove" not in queue.player.calls and files[:len(queue.album)] == queue.album


@pytest.mark.parametrize("fill", ["fill", "fill_library"])
def test_a_word_that_comes_only_with_the_next_part(queue, fill):
    """A slow device tells late, so the next part has gone into the new queue, which has the same songs."""
    def told():
        queue.silent = False
        queue.area.queue_cleared()

    def replaced():
        queue.silent, queue.during = True, told
        queue.replace()

    queue.album = [*ALBUM, *LIST]
    queue.during, queue.landed = lambda: None, replaced
    assert getattr(queue, fill)() == queue.album


@pytest.mark.parametrize("overlap", [[], PART[:50]])
def test_songs_that_a_phone_queues_while_the_kept_queue_comes_stand_before_it(queue, overlap):
    """Nothing plays, so they are no start of other music."""
    songs = [*overlap, ALBUM[0]]
    queue.during = lambda: from_a_phone(queue, "Playlist.Add", item=[{"file": song} for song in songs])
    assert queue.bring_back() == [*songs, *PART]


@pytest.mark.parametrize("own", [False, True])
def test_music_that_sounds_only_a_moment_later_is_a_start_too(queue, own):
    """The helper knows of its own start before the first sound."""
    def start():
        queue.replace()
        queue.player.audio = False
        if own:
            queue.area.end_filling()
        else:
            queue.after = lambda: setattr(queue.player, "audio", True)

    queue.album = [*PART[:50], *ALBUM]
    queue.during = start
    assert queue.bring_back() == queue.album


@pytest.mark.parametrize("timing", ["landed", "during"])
def test_the_word_of_the_queue_that_the_list_itself_replaced_is_no_other_music(queue, timing):
    """It is still to come when the other music starts."""
    queue.fill()
    queue.album = [*ALBUM, *PART]
    queue.parts_before = 1
    if timing == "landed":
        queue.during = lambda: None
    setattr(queue, timing, queue.replace)
    queue.area.queue_up(LIST)
    assert queue.player.files == queue.album


def from_a_phone(queue, method, **params):
    queue.area.kodi.call(method, {"playlistid": 0, **params})


@pytest.mark.parametrize("fill", ["fill", "fill_library"])
@pytest.mark.parametrize("method, params", [("Playlist.Add", {"item": [{"file": ALBUM[0]}]}), ("Playlist.Remove", {"position": 7})])
def test_a_song_that_a_phone_adds_or_takes_out_does_not_hide_that_the_part_has_gone(queue, fill, method, params):
    """It does so while Kodi looks for the part, so the old queue ends one song longer or shorter than the helper thinks."""
    def edit():
        from_a_phone(queue, method, **params)
        queue.landed = queue.replace

    queue.album, queue.during = [*PART, *ALBUM], edit
    assert getattr(queue, fill)() == queue.album


def test_a_part_with_missing_files_goes_away_with_its_queue(queue):
    queue.gone.update(PART[10:20])
    queue.album = [*PART, *ALBUM]
    queue.during, queue.landed = lambda: None, lambda: (queue.replace(), queue.area.queue_cleared())
    assert queue.fill() == queue.album


def test_a_part_that_went_before_an_added_song_leaves_the_order_of_the_new_queue(queue):
    """The part goes in before the song at the end of the old queue, so it comes into the middle of the new one."""
    def add():
        queue.area.enqueue([{"file": ALBUM[0]}], False)
        queue.during = queue.replace

    queue.album = [*LIST[:300], *reversed(LIST[300:600])]
    queue.during, queue.landed = lambda: None, add
    assert queue.fill() == queue.album


def test_songs_that_a_phone_took_out_do_not_hide_that_the_part_has_gone(queue):
    def edit():
        for _ in range(3):
            from_a_phone(queue, "Playlist.Remove", position=7)
        queue.during, queue.landed = lambda: None, queue.replace

    queue.album = [*LIST[300:550], *ALBUM]
    queue.during, queue.landed = lambda: None, edit
    assert queue.fill() == queue.album


def test_library_songs_that_came_late_go_by_their_numbers(music_area):  # noqa: F811
    """The songs of a cue sheet share a file."""
    area, _ = music_area
    songs = [("/fixtures/Music/All.flac", number) for number in (1, 2, 2, 3, 0)]
    assert area.queue.taken_back(songs, [{"songid": 2}, {"songid": 3}, {"file": "/fixtures/Music/All.flac"}]) == [4, 3, 2]


def test_a_kept_queue_whose_disk_is_gone_holds_nothing_up(queue, monkeypatch):
    queue.gone.update(LIST)
    waited, wait_for = [], queue.area.kodi.wait_for
    monkeypatch.setattr(queue.area.kodi, "wait_for", lambda check, steps=1: waited.append((wait_for(check, steps), steps)) or waited[-1][0])
    assert queue.bring_back() == [] and waited
    assert "JSONRPC.NotifyAll" not in queue.player.calls


def test_a_second_start_loses_no_song_to_the_first(queue):
    """The part stands in the first of the two queues, and the second one comes while the helper is about to take it away."""
    second = [f"/fixtures/Music/Second/{n}.flac" for n in range(12)]

    def start_again():
        queue.album = second
        queue.replace()

    queue.during = queue.replace
    queue.marks = [lambda: None, start_again]
    assert queue.fill() == second


def test_a_word_of_the_helper_that_is_lost_does_not_stop_it_for_good(queue):
    area = queue.area
    area.WAITING["asked"] += 1
    assert area.heard_all()
