"""What the helper does for the layout of Now playing with the queue beside the cover: the switch, and the list that goes along with the song."""
from types import SimpleNamespace

import pytest

from test_kodi_skin_queue_edits import music_area  # noqa: F401


@pytest.fixture
def menu(music_area, monkeypatch):
    """What the helper does while these conditions hold."""
    area, _ = music_area
    kodi = {"facts": set(), "labels": {}, "done": [], "told": {}}
    monkeypatch.setattr(area, "label", lambda name: kodi["labels"].get(name, ""))
    monkeypatch.setattr(area, "tell", lambda **told: kodi["told"].update(told))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition in kodi["facts"])
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, wait=False: kodi["done"].append(command))
    return area, kodi


@pytest.mark.parametrize("name, on, does", [("beside", False, "Skin.SetBool(queue_beside)"), ("usual", True, "Skin.Reset(queue_beside)"), ("beside", True, None), ("usual", False, None)])
def test_a_button_loads_the_screen_anew_in_its_layout_and_the_one_that_is_lit_does_nothing(menu, name, on, does):
    """The window of the queue does not take its own place: 1150 does, and gives it back."""
    area, kodi = menu
    kodi["facts"] = {"Skin.HasSetting(queue_beside)"} if on else set()
    area.now_layout(name)
    assert kodi["done"] == ([does, "ReplaceWindow(1150)"] if does else []) and kodi["told"] == ({"now_layout": name} if does else {})


class Listing:
    """The list of Kodi (CGUIListContainer): it scrolls only when the selected row would leave what is seen."""
    def __init__(self, count, offset, cursor, rows=9):
        self.count, self.offset, self.cursor, self.rows = count, offset, cursor, rows

    def move(self, step):
        for _ in range(abs(step)):
            if step > 0:
                assert self.offset + self.cursor + 1 < self.count, "it would begin anew at the top"
                self.offset, self.cursor = (self.offset, self.cursor + 1) if self.cursor + 1 < self.rows else (self.offset + 1, self.cursor)
            else:
                assert self.offset + self.cursor > 0, "it would go on at the end"
                self.offset, self.cursor = (self.offset, self.cursor - 1) if self.cursor else (self.offset - 1, 0)


@pytest.mark.parametrize("count", [1, 2, 8, 9, 10, 11, 25])
def test_the_song_comes_to_the_second_row_from_wherever_the_list_was(count):
    from lexmedia import queue
    last = max(0, count - 9)
    for offset in range(last + 1):
        for cursor in range(min(9, count)):
            for song in range(count):
                rows = Listing(count, offset, cursor)
                for step in queue.to_second_row(song, offset + cursor, offset, count, 9):
                    rows.move(step)
                assert rows.offset + rows.cursor == song and rows.offset == min(max(0, song - 1), last), (offset, cursor, song)


@pytest.fixture
def listing(menu, monkeypatch):
    """What the list shows: 30 songs, the first row and the selected one from 0, the song before and now from 1."""
    area, kodi = menu

    def follow(first, selected, before, now, waits="", count=30, later=30, meanwhile={}, counted=None):
        monkeypatch.setattr(area, "queue_waits", lambda: bool(waits))
        kodi["done"].clear()
        kodi["told"].clear()
        kodi["labels"] = {"Container(50).CurrentItem": str(selected + 1), "Container(50).Position": str(selected - first), "Container(50).NumItems": str(count), "Playlist.Position(music)": now,
                          "Window(home).Property(lm.queue.followed)": before, "Window(home).Property(lm.queue.place)": waits, "Playlist.Length(music)": str(count)}

        def wait(seconds):
            kodi["labels"].update({"Window(home).Property(lm.queue.followed)": now, "Playlist.Length(music)": str(later), **meanwhile})
            kodi["facts"].add(meanwhile.get("fact"))
            return meanwhile.get("abort", False)
        monitor = SimpleNamespace(waitForAbort=wait)
        monkeypatch.setattr(area.xbmc, "Monitor", lambda: monitor)
        area.follow_song()
        assert kodi["told"].pop("queue_counted", str(count)) == (str(count) if counted is None else counted)
        rows = Listing(count, first, selected - first)
        for command in kodi["done"]:
            rows.move(int(command[len("Control.Move(50,"):-1]))
        return rows.offset, kodi["told"]
    return follow


@pytest.mark.parametrize("first, selected, before, now, top", [
    (0, 8, "", "9", 7), (7, 8, "9", "10", 8), (8, 9, "10", "9", 7), (10, 12, "", "2", 0), (12, 13, "14", "1", 0), (3, 7, "1", "8", 6)],
    ids=["as the screen opens", "the next", "the one before", "the list was let go", "from the last to the first", "Kodi has gone along with a shuffled song"])
def test_the_list_follows_the_song(listing, first, selected, before, now, top):
    assert listing(first, selected, before, now) == (top, {"queue_followed": now})


def test_it_stays_where_the_pointer_has_taken_it(listing):
    assert listing(15, 15, "3", "4") == (15, {"queue_followed": "4"})


def test_it_goes_to_the_song_that_waits(listing):
    assert listing(0, 0, "", "", waits="12") == (10, {"queue_followed": "12"})


@pytest.mark.parametrize("later, top", [(30, 11), (280, 4)], ids=["it is whole", "more songs have come meanwhile, and the timer asks again"])
def test_a_queue_that_grows_is_put_right_once_it_rests(listing, later, top):
    """Kodi lays the list out anew with every change, with the song in the last row."""
    assert listing(4, 12, "13", "13", later=later)[0] == top


@pytest.mark.parametrize("meanwhile", [{"Window(home).Property(lm.queue.followed)": "14"}, {"abort": True}], ids=["the next song has begun, and its own call follows it", "Kodi ends"])
def test_a_call_that_comes_too_late_moves_nothing(menu, listing, meanwhile):
    assert listing(4, 12, "13", "13", meanwhile=meanwhile) == (4, {"queue_followed": "13"})


def test_the_list_of_a_menu_that_was_opened_meanwhile_is_not_moved(menu, listing):
    """Kodi asks and moves the list of the window on top, which has the same number. The timer asks again once the menu is gone."""
    _, kodi = menu
    assert listing(4, 12, "13", "13", meanwhile={"fact": "System.HasActiveModalDialog"}, counted="") == (4, {"queue_followed": "13"})


def test_a_song_that_has_no_row_yet_is_looked_for_again(listing):
    assert listing(0, 0, "", "40") == (0, {})
    assert listing(0, 0, "3", "") == (0, {"queue_followed": ""}), "nothing plays from the queue"


def test_a_queue_that_empties_under_the_cross_leaves_the_focus_to_play(menu, monkeypatch):
    """The button that has it in the usual layout is not there."""
    area, kodi = menu
    kodi["labels"] = {"Playlist.Length(music)": "1", "Container(50).CurrentItem": "1"}
    monkeypatch.setattr(area, "remove_row", lambda row: kodi["labels"].update({"Playlist.Length(music)": "0"}))
    monkeypatch.setattr(area, "give_focus", lambda control: kodi["done"].append(control))
    for beside, control in ((False, "911"), (True, "704")):
        kodi["done"].clear()
        kodi["labels"]["Playlist.Length(music)"] = "1"
        monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition == "PVR.IsPlayingRadio | !String.IsEmpty(Window(home).Property(lm.last))" or beside and condition == "Skin.HasSetting(queue_beside)")
        area.queue_remove("813")
        assert kodi["done"] == [control]


def test_a_key_that_came_first_keeps_its_row(menu, listing):
    _, kodi = menu
    kodi["facts"].add("ControlGroup(7100).HasFocus")
    assert listing(4, 12, "13", "13")[0] == 4


@pytest.mark.parametrize("pause, told", [(True, {}), (False, {"queue_followed": ""})], ids=["between two songs", "the player has gone"])
def test_a_queue_that_waits_from_now_on_is_gone_to_again(menu, monkeypatch, pause, told):
    """Kodi lays its list out anew when the player goes, with the song in the last row."""
    area, kodi = menu
    waits = iter([True, pause])
    monkeypatch.setattr(area.kodi, "wait_for", lambda *_: next(waits))
    monkeypatch.setattr(area, "music_plays", lambda: False)
    monkeypatch.setattr(area, "queue_waits", lambda: True)
    monkeypatch.setattr(area, "waiting_now", lambda length: 6)
    area.music_wait()
    assert kodi["told"] == {"queue_at": "6", "queue_place": "7", **told}
