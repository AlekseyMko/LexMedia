"""The second layout of Now playing: the queue stands beside the cover."""
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest
from builder.assemble import without_expressions
from builder.template import SCALE
from kodi_walk import Walk
from lexmedia import music, queue
from test_kodi_skin_next_episode import window
from test_kodi_skin_queue_edits import music_area  # noqa: F401
from test_page_header import control, number_of, stands_at

FILE, USUAL = "MyPlaylist.xml", "![$EXP[lm_queue_beside]]"
SAY = music.texts("en")
SONG = ("Player.HasMedia", "Player.HasAudio", "Integer.IsGreater(Player.Duration(secs),0)")
QUEUED = ("Integer.IsGreater(Playlist.Length(music),0)",)
MIXED = "Playlist.IsRandom(music)"


# the state of the queue in words

@pytest.mark.parametrize("facts, said", [((), ""), (QUEUED, ", $LOCALIZE[31414]"), ((*QUEUED, MIXED), ", $LOCALIZE[31415]")])
def test_the_queue_says_whether_it_is_shuffled(skin_built, facts, said):
    walk = Walk(skin_built, FILE, facts=facts)
    assert walk.variable("LM_QueueOrder") == said
    counts = [one.findtext("label") for one in control(walk.root, 7100).iter("control") if "LM_QueueCount" in (one.findtext("label") or "")]
    assert counts and set(counts) == {"$VAR[LM_QueueCount]$VAR[LM_QueueOrder]"}


# the row in the menu

@pytest.mark.parametrize("on", [False, True])
@pytest.mark.parametrize("station", ["", "X"])
def test_the_menu_ends_with_the_layout_and_a_tick(station, on):
    rows = music.sheet("now", SAY, station=station, beside=("Queue beside the cover", on))[1]
    assert (rows[-1]["label"], rows[-1]["choice"], rows[-1]["chosen"]) == ("Queue beside the cover", "beside", on) and rows[-2]["choice"] == "open:sleep"


def test_with_nothing_playing_the_layout_stands_alone():
    assert [row["choice"] for row in music.sheet("now", SAY, beside=("Queue beside the cover", False), idle=True)[1]] == ["beside"]


@pytest.fixture
def menu(music_area, monkeypatch):
    """What the helper does while these conditions hold."""
    area, _ = music_area
    kodi = {"facts": set(), "labels": {}, "done": [], "told": {}}
    monkeypatch.setattr(area, "label", lambda name: kodi["labels"].get(name, ""))
    monkeypatch.setattr(area, "tell", lambda **told: kodi["told"].update(told))
    monkeypatch.setattr(area, "visualisations", lambda *_: None)
    monkeypatch.setattr(area, "current_station", lambda: "")
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition in kodi["facts"])
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command, wait=False: kodi["done"].append(command))
    monkeypatch.setattr(area.xbmc, "getLocalizedString", lambda number: {31939: "Queue beside the cover"}[number], raising=False)
    monkeypatch.setattr(area.kodi, "sheet_gone", lambda: kodi["done"].append("sheet_gone") or True)
    monkeypatch.setattr(area.kodi, "show_sheet", lambda window, name, rows, **how: kodi["done"].append(([row["choice"] for row in rows], how)), raising=False)
    return area, kodi


@pytest.mark.parametrize("facts, rows, title", [
    ({"Player.HasMedia"}, ["folder", "info", "open:sleep", "beside"], "This song"), (set(), ["beside"], "The last one")])
def test_the_menu_opens_on_its_first_row_whatever_is_ticked(menu, facts, rows, title):
    area, kodi = menu
    kodi["facts"] = facts | {"Skin.HasSetting(queue_beside)"}
    kodi["labels"] = {"MusicPlayer.Title": "This song" if facts else "", "Window(home).Property(lm.last.title)": "The last one"}
    area.open_sheet("now")
    (choices, how), = kodi["done"]
    assert choices == rows and how["place"] == 0 and kodi["told"]["sheet_title"] == title


def test_the_row_loads_the_screen_anew_with_the_focus_on_the_dots(menu):
    """The window of the queue does not take its own place: 1150 does, and gives it back."""
    area, kodi = menu
    kodi["labels"] = {f"Container({area.SHEET_LIST}).ListItem.Property(choice)": "beside"}
    area.pick()
    assert kodi["done"] == ["Dialog.Close(1152)", "sheet_gone", "Skin.ToggleSetting(queue_beside)", "ReplaceWindow(1150)"] and kodi["told"] == {"now_dots": "1"}


def test_the_screen_comes_back_on_the_dots_once(skin_built):
    root = Walk(skin_built, FILE).root
    marked = "!String.IsEmpty(Window(home).Property(lm.now.dots))"
    ways = [(way.get("condition"), way.text) for way in root.findall("onload")]
    assert ways.index((marked, "SetFocus(709)")) < ways.index((None, "ClearProperty(lm.now.dots,home)"))


# the layout

class Beside(Walk):
    def read(self, built, file, rows):
        return window(built, file, loads=lambda condition: condition != USUAL)



SAME_SONG, SAME_LENGTH = "String.IsEqual(Playlist.Position(music),Window(home).Property(lm.queue.followed))", "String.IsEqual(Playlist.Length(music),Window(home).Property(lm.queue.counted))"
BESIDE_IS_ON = ("Skin.HasSetting(queue_beside)", "Window.IsActive(musicplaylist)")
RADIO = ("Player.HasMedia", "Player.HasAudio", "PVR.IsPlayingRadio")
PLACE, LAST_SONG = "Integer.IsGreater(Playlist.Position(music),0)", "String.IsEqual(Playlist.Position(music),Playlist.Length(music))"
SONGS, MORE = "Integer.IsGreater(Container(50).NumItems,0)", "Integer.IsGreater(Container(50).NumItems,1)"
WAITS = {"lm.queue.place": "3", "lm.queue.at": "2"}
STATES = {"playing": ((*SONG, *QUEUED, PLACE, SONGS, MORE), {}), "editing": ((*SONG, *QUEUED, PLACE, SONGS, MORE), {"lm.queue.edits": "1"}), "lyrics": ((*SONG, *QUEUED, PLACE, SONGS), {"lm.lyrics": "1"}),
          "a song without a queue": (SONG, {}), "radio": (RADIO, {}), "radio, a queue waits": ((*RADIO, *QUEUED, SONGS, MORE), WAITS),
          "nothing plays": ((*QUEUED, SONGS, MORE), {"lm.last": "music", **WAITS}), "nothing at all": ((), {"lm.last": "music"})}
SHUFFLE, PREVIOUS, PLAY, NEXT, REPEAT, LYRICS, EDIT, CLEAR, SAVE, LIST, TEXT, DOTS, SEEK = "702", "703", "704", "705", "706", "707", "914", "913", "21", "50", "7061", "709", "701"
ALONE = ("radio",)
NO_LIST = ("lyrics", "a song without a queue", "nothing at all")


@pytest.fixture
def screen(skin_built):
    def opened(name, *facts, **properties):
        held, own = STATES[name]
        return Beside(skin_built, FILE, own | {key.replace("_", "."): value for key, value in properties.items()}, (*held, *facts))
    return opened


def centre(root, number):
    left, top = stands_at(root, number)
    one = control(root, number)
    return round(left + number_of(one, "width") / 2), round(top + number_of(one, "height") / 2)


def test_the_setting_chooses_one_of_the_two_as_the_screen_loads(skin_built):
    chosen = [one.get("condition") for one in ET.parse(skin_built / "xml" / FILE).getroot().iter("include") if one.get("condition")]
    assert chosen == [USUAL, "$EXP[lm_queue_beside]"]
    assert without_expressions("$EXP[lm_queue_beside]") == "[Skin.HasSetting(queue_beside) + Window.IsActive(musicplaylist)]", "Kodi draws its video playlist from the same file"


def test_no_number_is_there_twice(screen):
    numbers = [one.get("id") for one in screen("playing").root.iter("control") if one.get("id") not in (None, "0", "5292", "5295")]
    assert sorted(numbers) == sorted(set(numbers))


def test_everything_stands_where_it_was_drawn(screen):
    root = screen("playing").root
    assert {number: centre(root, number) for number in (SHUFFLE, PREVIOUS, PLAY, NEXT, REPEAT)} == {SHUFFLE: (111, 650), PREVIOUS: (200, 650), PLAY: (288, 650), NEXT: (376, 650), REPEAT: (465, 650)}
    assert {number: centre(root, number) for number in (LYRICS, EDIT, CLEAR, SAVE)} == {LYRICS: (1158, 86), EDIT: (1210, 86), CLEAR: (1158, 86), SAVE: (1106, 86)}
    assert stands_at(root, SEEK)[0] == 88 and number_of(control(root, SEEK), "width") == 400
    rows = control(root, LIST)
    assert stands_at(root, LIST) == (552, 126) and 126 + number_of(rows, "height") == 720 and number_of(rows, "width") == 688
    assert not {"708", "911", "912", "26"} & {one.get("id") for one in root.iter("control")}


@pytest.mark.parametrize("place", range(9))
def test_the_pointer_finds_the_round_buttons_where_a_row_draws_them(screen, place):
    root = screen("editing").root
    row = control(root, LIST).find("focusedlayout")
    drawn = sorted({round(552 + number_of(one, "left") + 24) for one in row.iter("control") if one.findtext("texture") == "lexmedia/circle.png"})
    assert drawn == [1088, 1148, 1208]
    assert [centre(root, first + place) for first in (5430, 5410, 5420)] == [(x, 126 + 66 * place + 32) for x in drawn]


@pytest.mark.parametrize("editing", [False, True])
def test_a_row_ends_before_its_round_buttons(screen, editing):
    walk = screen("editing" if editing else "playing", "Control.HasFocus(50)")
    walk.at = LIST
    row = control(walk.root, LIST).find("focusedlayout")
    seen = [one for one in row if walk.holds(one.findtext("visible"))]
    box, = (one for one in seen if one.findtext("texture") == "lexmedia/xml/box4.png")
    texts = [number_of(one, "left") + number_of(one, "width") for one in seen if one.get("type") == "label"]
    assert 552 + number_of(box, "width") == (1056 if editing else 1240) and len(texts) == 2 and max(texts) < number_of(box, "width")
    assert len([one for one in seen if one.findtext("texture") == "lexmedia/circle.png"]) == (3 if editing else 0)
    calm = control(walk.root, LIST).find("itemlayout")
    assert not [one for one in calm if one.findtext("texture") == "lexmedia/xml/box4.png" and walk.holds(one.findtext("visible"))], "no box without the focus"


def taps(walk):
    walk.facts |= {"Integer.IsEqual(Container(50).Position,0)"}
    return [one for one in (5410, 5420, 5430) if walk.can_focus(walk.one(one))]


@pytest.mark.parametrize("name", STATES)
def test_what_is_seen(screen, name):
    walk = screen(name)
    seen = {number for number in (LYRICS, EDIT, CLEAR, SAVE) if walk.shown(walk.one(number))}
    assert seen == {"editing": {SAVE, CLEAR, EDIT}, "radio": set(), "radio, a queue waits": {EDIT}}.get(name, {LYRICS, EDIT})
    drawn = [one for one in walk.root.iter("control") if one.findtext("texture") == "lexmedia/circle.png" and stands_at(walk.root, EDIT)[1] == round(float(walk.parents[one].findtext("top") or 0) / SCALE) and walk.shown(one)]
    assert len(drawn) == len(seen) + (name == "lyrics"), "a circle for each, and the one that is lit"
    assert walk.can_focus(walk.one(LIST)) == (name not in (*ALONE, *NO_LIST))
    assert walk.can_focus(walk.one(EDIT)) == (name not in (*ALONE, *NO_LIST))
    assert walk.shown(walk.one("7060")) == (name == "lyrics")
    titles = [one.findtext("label") for one in walk.root.iter("control") if one.findtext("font") == "lm_section" and walk.shown(one)]
    assert titles == ([] if name in ALONE else ["$LOCALIZE[24013]"] if name == "lyrics" else ["$LOCALIZE[31405]"])
    middle, = control(walk.root, 7001).findall("animation")
    assert walk.holds(middle.get("condition")) == (name in ALONE) and middle.get("time") == "0"
    assert float(middle.get("end").split(",")[0]) / SCALE + 88 + 200 == 640, "the cover in the middle of the screen"


def test_the_pencil_becomes_a_tick_at_its_place(screen):
    def icons(walk):
        return {one.findtext("texture") for one in walk.parents[control(walk.root, EDIT)] if "/icons/" in (one.findtext("texture") or "") and walk.holds(one.findtext("visible"))}
    walk = screen("playing").point(EDIT)
    assert icons(walk) == {"lexmedia/icons/Edit.png"}
    walk.click()
    assert walk.at == EDIT and icons(walk) == {"lexmedia/icons/Check.png"} and taps(walk) == [5410, 5420, 5430]
    walk.click()
    assert walk.at == EDIT and icons(walk) == {"lexmedia/icons/Edit.png"} and taps(walk) == []


def test_the_lyrics_come_and_go_with_one_button(screen):
    walk = screen("playing").point(LYRICS).click()
    assert walk.properties["lm.lyrics"] == "1" and walk.at == LYRICS and not walk.shown(walk.one(LIST))
    walk.click()
    assert "lm.lyrics" not in walk.properties and walk.at == LYRICS and walk.shown(walk.one(LIST))
    assert screen("playing", "String.IsEmpty(MusicPlayer.Lyrics)").point(LYRICS).click().properties.get("lm.lyrics") is None, "a song without them"


# keys

@pytest.mark.parametrize("name", ["playing", "editing", "nothing plays", "radio, a queue waits"])
@pytest.mark.parametrize("start", [SHUFFLE, PREVIOUS, PLAY, NEXT, REPEAT])
def test_down_leads_to_the_song_in_the_list(screen, name, start):
    walk = screen(name)
    if walk.can_focus(walk.one(start)):
        assert walk.point(start).key("ondown").at == LIST


def to_the_song(name, *facts, screen):
    ways = [text for text in screen(name, *facts).due([(way.get("condition"), way.text) for way in control(screen(name).root, PLAY).findall("ondown")])]
    return ways


@pytest.mark.parametrize("name, facts, ways", [
    ("playing", (), ["SetFocus(50,$INFO[Playlist.Position(music)],absolute)", "Control.Move(50,-1)"]), ("playing", (LAST_SONG,), ["SetFocus(50,$INFO[Playlist.Position(music)],absolute)"]),
    ("nothing plays", (), ["SetFocus(50,$INFO[Window(home).Property(lm.queue.at)],absolute)"]), ("lyrics", (), [LYRICS]), ("nothing at all", (), [LYRICS])])
def test_kodi_counts_the_song_from_one_and_the_row_from_nought(screen, name, facts, ways):
    assert to_the_song(name, *facts, screen=screen) == ways


def test_right_after_repeat_is_the_list_too(screen):
    assert screen("playing").point(REPEAT).key("onright").at == LIST
    assert screen("radio, a queue waits").point(NEXT).key("onright").at == LIST
    assert screen("radio").point(NEXT).key("onright").at == screen("radio").point(PLAY).key("ondown").at.replace(PLAY, NEXT) == NEXT, "there is nothing beside it"


@pytest.mark.parametrize("name", NO_LIST)
def test_without_a_list_the_way_leads_to_the_lyrics(screen, name):
    assert screen(name).point(PLAY).key("ondown").at == screen(name).point(REPEAT).key("onright").at == LYRICS


@pytest.mark.parametrize("name, start, key, to", [
    ("playing", LIST, "onleft", PLAY), ("playing", LIST, "onright", EDIT), ("playing", LIST, "onup", EDIT), ("playing", LIST, "ondown", LIST),
    ("editing", LIST, "onright", "813"), ("editing", "813", "onleft", LIST), ("editing", LIST, "onup", EDIT), ("editing", LIST, "onleft", PLAY),
    ("playing", EDIT, "onleft", LYRICS), ("playing", LYRICS, "onleft", PLAY), ("playing", LYRICS, "onright", EDIT), ("playing", EDIT, "onright", EDIT),
    ("editing", EDIT, "onleft", CLEAR), ("editing", CLEAR, "onleft", SAVE), ("editing", SAVE, "onleft", PLAY), ("editing", SAVE, "onright", CLEAR), ("editing", CLEAR, "onright", EDIT),
    ("radio, a queue waits", EDIT, "onleft", PLAY), ("lyrics", LYRICS, "onright", LYRICS), ("lyrics", LYRICS, "ondown", TEXT), ("lyrics", TEXT, "onleft", PLAY), ("lyrics", TEXT, "onright", LYRICS)])
def test_the_ways_of_the_right_column(screen, name, start, key, to):
    assert screen(name).point(start).key(key).at == to


@pytest.mark.parametrize("name, buttons", [("playing", (LYRICS, EDIT)), ("editing", (SAVE, CLEAR, EDIT)), ("lyrics", (LYRICS,))])
def test_the_heading_lies_between_the_dots_and_the_list(screen, name, buttons):
    for number in buttons:
        assert screen(name).point(number).key("onup").at == DOTS
        assert screen(name).point(number).key("ondown").at == (TEXT if name == "lyrics" else LIST)


@pytest.mark.parametrize("name", STATES)
def test_every_button_at_the_left_reaches_the_dots(screen, name):
    for start in (SHUFFLE, PREVIOUS, PLAY, NEXT, REPEAT):
        walk = screen(name)
        if walk.can_focus(walk.one(start)):
            walk.point(start)
            for _ in range(3):
                walk.key("onup") if walk.at != DOTS else None
            assert walk.at == DOTS and walk.key("ondown").at in (SEEK, PLAY)


# Back

@pytest.mark.parametrize("start, to", [(LIST, LIST), ("813", LIST), ("811", LIST), ("5410", LIST), (SAVE, EDIT), (CLEAR, EDIT), (EDIT, EDIT)])
@pytest.mark.parametrize("from_bar", [False, True])
def test_back_ends_the_editing_first(screen, start, to, from_bar):
    walk = screen("editing", **({"lm_np_queue": "1"} if from_bar else {}))
    taps(walk)
    walk.point(start).key("onback")
    assert "lm.queue.edits" not in walk.properties and walk.at == to and not walk.done


@pytest.mark.parametrize("start", [LIST, LYRICS, EDIT])
def test_then_back_leads_to_play_or_out_to_the_bar(screen, start):
    walk = screen("playing").point(start).key("onback")
    assert walk.at == PLAY and not walk.done
    assert screen("playing", lm_np_queue="1").point(start).key("onback").done == ["Action(PreviousMenu)"]
    assert screen("playing").point(PLAY).key("onback").done == ["closed"]


@pytest.mark.parametrize("name, start", [("editing", CLEAR), ("editing", SAVE), ("editing", EDIT), ("playing", EDIT)])
def test_a_queue_that_empties_gives_the_focus_to_play_and_ends_the_editing(screen, name, start):
    walk = screen(name).point(start)
    walk.facts -= {*QUEUED, SONGS, MORE}
    assert walk.look().at == PLAY and "lm.queue.edits" not in walk.properties


def test_nothing_of_this_layout_brings_the_queue_up(screen):
    text = ET.tostring(screen("playing").root.find("controls"), encoding="unicode")
    assert "SetProperty(lm.queue.open" not in text
    assert "ClearProperty(lm.queue.edits,home)" in [way.text for way in screen("playing").root.findall("onunload")]


# the list goes along with the song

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

    def follow(first, selected, before, now, waits="", count=30, later=30):
        monkeypatch.setattr(area, "queue_waits", lambda: bool(waits))
        kodi["done"].clear()
        kodi["told"].clear()
        kodi["labels"] = {"Container(50).CurrentItem": str(selected + 1), "Container(50).Position": str(selected - first), "Container(50).NumItems": str(count), "Playlist.Position(music)": now,
                          "Window(home).Property(lm.queue.followed)": before, "Window(home).Property(lm.queue.place)": waits, "Playlist.Length(music)": str(count)}
        monitor = SimpleNamespace(waitForAbort=lambda seconds: kodi["labels"].update({"Playlist.Length(music)": str(later)}))
        monkeypatch.setattr(area.xbmc, "Monitor", lambda: monitor)
        area.follow_song()
        assert kodi["told"].pop("queue_counted", str(count)) == str(count)
        rows = Listing(count, first, selected - first)
        for command in kodi["done"]:
            rows.move(int(command.removeprefix("Control.Move(50,").removesuffix(")")))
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


def test_a_song_that_has_no_row_yet_is_looked_for_again(listing):
    assert listing(0, 0, "", "40") == (0, {})
    assert listing(0, 0, "3", "") == (0, {"queue_followed": ""}), "nothing plays from the queue"


@pytest.mark.parametrize("name, followed, facts, strays", [
    ("playing", "", (), True), ("playing", "4", (), False), ("playing", "3", (), True), ("playing", "3", ("ControlGroup(7100).HasFocus",), False), ("playing", "3", ("System.HasActiveModalDialog",), False),
    ("nothing plays", "3", (), False), ("nothing plays", "2", (), True), ("nothing at all", "", (), False)])
def test_the_helper_is_asked_once_for_each_song_and_not_while_the_list_has_the_focus(screen, name, followed, facts, strays):
    own = {"lm_queue_followed": followed} if followed else {}
    playing = "4" if name == "playing" else ""
    here = (*BESIDE_IS_ON, *facts, *([SAME_SONG] if followed == playing else []))
    assert screen(name, SAME_LENGTH, *here, **own).holds("$EXP[lm_queue_strays]") == strays
    if name == "playing" and not facts:
        assert screen(name, *here, **own).holds("$EXP[lm_queue_strays]"), "songs have come or gone"


def test_a_timer_asks_and_nothing_of_it_runs_in_the_usual_layout(skin_built, screen):
    timer = next(one for one in ET.parse(skin_built / "xml/Timers.xml").findall("timer") if one.findtext("name") == "lm_queue_follow")
    assert [one.text for one in timer.findall("onstart")] == ["NotifyAll(script.lexmedia,queue_follow)"]
    assert screen("playing", *BESIDE_IS_ON).holds(timer.findtext("start")) and not screen("playing", "Window.IsActive(musicplaylist)").holds(timer.findtext("start"))


@pytest.mark.parametrize("start, follows", [(PLAY, True), (SHUFFLE, True), (NEXT, False)])
def test_the_list_is_let_go_by_play_and_by_shuffle(screen, start, follows):
    walk = screen("playing", lm_queue_followed="4")
    walk.focus(start)
    if start == SHUFFLE:
        assert walk.properties.get("lm.queue.followed") == "4"
        walk.click()
    assert ("lm.queue.followed" not in walk.properties) == follows


def test_the_pointer_over_play_leaves_the_list_where_it_took_it(screen):
    walk = screen("playing", "Window.IsVisible(99)", lm_queue_followed="4")
    walk.focus(PLAY)
    assert walk.properties["lm.queue.followed"] == "4"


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


HEARD = "Integer.IsLess(ListItem.CurrentItem,Playlist.Position(music))"


def test_heard_songs_are_muted_by_what_kodi_asks_of_each_row(screen):
    """Kodi 21.3 asks for the colour of a text in a list without its row, so a colour would mute all rows or none."""
    rows = control(screen("playing").root, LIST)
    for look, facts, muted in (("itemlayout", (), False), ("itemlayout", (HEARD,), True), ("focusedlayout", (HEARD,), True), ("focusedlayout", (HEARD, "Control.HasFocus(50)"), False)):
        walk = screen("playing", *facts)
        walk.at = LIST if len(facts) == 2 else ""
        parts = [one for one in rows.find(look) if one.get("type") == "label" or one.findtext("texture") == "$VAR[LM_RowCover]"]
        assert len(parts) == 7 and {one.findtext("textcolor") for one in parts if look == "itemlayout"} <= {None, "$VAR[LM_Profile_text]", "$VAR[LM_QueueSoft]"}
        for part in parts:
            (fade,) = part.findall("animation")
            assert fade.get("effect") == "fade" and fade.get("time") == "0" and walk.holds(fade.get("condition")) == muted, (look, facts)


def test_no_row_is_lit_behind_a_menu(screen, skin_built):
    """The list of the sheets has the number of the queue, and Kodi asks the window on top which control has the focus."""
    for open_menu, lit in ((False, True), (True, False)):
        walk = screen("playing", *BESIDE_IS_ON, *(["System.HasActiveModalDialog"] if open_menu else []))
        walk.at = LIST
        box = next(one for one in control(walk.root, LIST).find("focusedlayout") if one.findtext("texture") == "lexmedia/xml/box4.png")
        assert walk.holds(box.findtext("visible")) == lit
        assert ("FocusInk" in walk.variables["LM_SongInk_50"].find("value").text and walk.holds(walk.variables["LM_SongInk_50"].find("value").get("condition"))) == lit
        assert walk.holds(walk.variables["LM_RowSoft_50"].find("value").get("condition")) == lit
    usual = Walk(skin_built, FILE, facts=("System.HasActiveModalDialog",))
    usual.at = LIST
    assert usual.holds(usual.variables["LM_SongInk_50"].find("value").get("condition")), "the usual layout and the lists of Music stay as they are"


def test_a_queue_that_was_played_and_now_waits_is_gone_to_again(skin_built):
    """Kodi lays its list out anew when the player goes, with the song in the last row."""
    timer = next(one for one in ET.parse(skin_built / "xml/Timers.xml").findall("timer") if one.findtext("name") == "lm_radio_on")
    assert "ClearProperty(lm.queue.followed,home)" in [one.text for one in timer.findall("onstart")]


def test_the_last_line_of_the_lyrics_is_whole(screen):
    from builder.assemble import LINE
    from builder.areas.music import FONTS
    line = FONTS["lm_music_lyrics"][2]["size"] / SCALE * LINE
    lines = number_of(control(screen("lyrics").root, "7060"), "height") / line
    assert lines % 1 < 0.1 and lines > 10


def test_a_key_that_came_first_keeps_its_row(menu, listing):
    _, kodi = menu
    kodi["facts"].add("ControlGroup(7100).HasFocus")
    assert listing(4, 12, "13", "13")[0] == 4
