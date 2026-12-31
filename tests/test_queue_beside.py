"""The second layout of Now playing: the queue stands beside the cover."""
import xml.etree.ElementTree as ET

import pytest
from builder.assemble import without_expressions
from builder.template import SCALE
from kodi_walk import Walk
from test_kodi_skin_next_episode import window
from test_page_header import control, number_of, stands_at

FILE, USUAL = "MyPlaylist.xml", "![$EXP[lm_queue_beside]]"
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


USUAL_ONE, BESIDE_ONE = "717", "718"


def test_the_screen_comes_back_on_the_button_that_was_pressed_once(skin_built):
    for name, number in (("usual", USUAL_ONE), ("beside", BESIDE_ONE)):
        walk = Walk(skin_built, FILE, {"lm.now.layout": name}, ("Window.IsActive(musicplaylist)", *SONG))
        ways = [(way.get("condition"), way.text) for way in walk.root.findall("onload")]
        assert [text for when, text in ways if "lm.now.layout)," in (when or "") and walk.holds(when)] == [f"SetFocus({number})"]
        assert max(at for at, (when, _) in enumerate(ways) if "lm.now.layout" in (when or "")) < ways.index((None, "ClearProperty(lm.now.layout,home)"))


@pytest.mark.parametrize("beside", [False, True])
@pytest.mark.parametrize("facts, properties, around", [(SONG, {}, ("9980", "709")), ((), {"lm.last": "music"}, ("9980", "5290")), (("Player.HasMedia", "Player.HasAudio", "PVR.IsPlayingRadio"), {}, ("9980", "709"))],
                         ids=["playing", "nothing plays", "radio"])
def test_two_buttons_in_the_header_change_the_layout(skin_built, beside, facts, properties, around):
    """As tiles and tree do in Music: the one in use is lit."""
    def screen():
        return Walk(skin_built, FILE, dict(properties), ("Window.IsActive(musicplaylist)", *facts, *(["Skin.HasSetting(queue_beside)"] if beside else [])))
    assert screen().point(USUAL_ONE).click().done == ["NotifyAll(script.lexmedia,now_layout|usual)"] and screen().point(BESIDE_ONE).click().done == ["NotifyAll(script.lexmedia,now_layout|beside)"]
    lit = [screen().variable(f"LM_NowTint_{number}") for number in (USUAL_ONE, BESIDE_ONE)]
    assert ["accentRest" in one for one in lit] == [not beside, beside]
    assert screen().point(USUAL_ONE).key("onright").at == BESIDE_ONE and screen().point(BESIDE_ONE).key("onleft").at == USUAL_ONE
    assert (screen().point(USUAL_ONE).key("onleft").at, screen().point(BESIDE_ONE).key("onright").at) == around
    first = "704" if "Integer.IsGreater(Player.Duration(secs),0)" not in facts else "701"
    assert screen().point(first).key("onup").at == ("709" if facts else BESIDE_ONE) and screen().point(BESIDE_ONE).key("ondown").at == first


def test_the_video_queue_of_kodi_has_no_layouts(skin_built):
    walk = Walk(skin_built, FILE, facts=("Player.HasMedia", "Player.HasVideo"))
    assert not walk.can_focus(walk.one(USUAL_ONE)) and not walk.can_focus(walk.one(BESIDE_ONE))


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
    box, = (one for one in seen if one.findtext("texture") == "lexmedia/xml/box10.png")
    texts = [number_of(one, "left") + number_of(one, "width") for one in seen if one.get("type") == "label"]
    assert 552 + number_of(box, "width") == (1056 if editing else 1240) and len(texts) == 2 and max(texts) < number_of(box, "width")
    assert len([one for one in seen if one.findtext("texture") == "lexmedia/circle.png"]) == (3 if editing else 0)
    calm = control(walk.root, LIST).find("itemlayout")
    assert not [one for one in calm if "/box" in (one.findtext("texture") or "") and walk.holds(one.findtext("visible"))], "no box without the focus"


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


@pytest.mark.parametrize("name, facts, ways", [
    ("playing", (), ["SetFocus(50,$INFO[Playlist.Position(music)],absolute)", "Control.Move(50,-1)"]), ("playing", (LAST_SONG,), ["SetFocus(50,$INFO[Playlist.Position(music)],absolute)"]),
    ("nothing plays", (), ["SetFocus(50,$INFO[Window(home).Property(lm.queue.at)],absolute)"]), ("lyrics", (), [LYRICS]), ("nothing at all", (), [LYRICS])])
def test_kodi_counts_the_song_from_one_and_the_row_from_nought(screen, name, facts, ways):
    walk = screen(name, *facts)
    assert walk.due([(way.get("condition"), way.text) for way in control(walk.root, PLAY).findall("ondown")]) == ways


def test_right_after_repeat_is_the_list_too(screen):
    assert screen("playing").point(REPEAT).key("onright").at == LIST
    assert screen("radio, a queue waits").point(NEXT).key("onright").at == LIST
    assert screen("radio").point(NEXT).key("onright").at == NEXT and screen("radio").point(PLAY).key("ondown").at == PLAY, "nothing stands beside a station"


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
def test_every_button_at_the_left_reaches_the_header(screen, name):
    """With nothing playing the dots are off, and the button before them takes their part."""
    top = BESIDE_ONE if name.startswith("nothing") else DOTS
    for start in (SHUFFLE, PREVIOUS, PLAY, NEXT, REPEAT):
        walk = screen(name, "Window.IsActive(musicplaylist)")
        if walk.can_focus(walk.one(start)):
            walk.point(start)
            for _ in range(3):
                walk.key("onup") if walk.at != top else None
            assert walk.at == top and walk.key("ondown").at in (SEEK, PLAY)


# Back

def test_only_while_editing_the_buttons_of_a_row_take_the_focus(screen):
    """The helper gives it back to them once a song is gone or moved, and Back may have ended the editing by then."""
    for name, there in (("editing", True), ("playing", False)):
        walk = screen(name)
        assert [walk.can_focus(walk.one(button)) for button in ("813", "811", "812")] == [there] * 3


def test_a_visit_to_play_ends_the_way_out_to_the_bar(screen):
    walk = screen("playing", lm_np_queue="1").point(LIST).key("onleft")
    assert walk.at == PLAY
    walk.point(LIST).key("onback")
    assert walk.at == PLAY and not walk.done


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


@pytest.mark.parametrize("name, start, key", [("playing", LIST, "onleft"), ("playing", LIST, "onback"), ("playing", LYRICS, "onleft"), ("playing", EDIT, "onback"), ("editing", SAVE, "onleft"),
                                              ("radio, a queue waits", EDIT, "onleft")])
def test_a_key_that_leaves_the_queue_for_play_lets_go_of_the_list(screen, name, start, key):
    walk = screen(name, lm_queue_followed="4").point(start).key(key)
    assert walk.at == PLAY and "lm.queue.followed" not in walk.properties


def test_shuffle_lets_go_of_it_too(screen):
    assert "lm.queue.followed" not in screen("playing", lm_queue_followed="4").click(SHUFFLE).properties


def test_play_alone_leaves_the_list_where_the_pointer_took_it(screen):
    """Kodi gives the focus to Play also by itself, once the pointer has gone out of sight and another song begins."""
    walk = screen("playing", lm_queue_followed="4")
    walk.focus(PLAY)
    assert walk.properties["lm.queue.followed"] == "4"


HEARD = "Integer.IsLess(ListItem.CurrentItem,Playlist.Position(music))"


@pytest.mark.parametrize("layout, count", [(Beside, 7), (Walk, 4)], ids=["beside", "usual"])
def test_heard_songs_are_muted_by_what_kodi_asks_of_each_row(skin_built, layout, count):
    """Kodi 21.3 asks for the colour of a text in a list without its row, so a colour would mute all rows or none."""
    rows = control(layout(skin_built, FILE).root, LIST)
    for look, facts, muted in (("itemlayout", (), False), ("itemlayout", (HEARD,), True), ("focusedlayout", (HEARD,), True), ("focusedlayout", (HEARD, "Control.HasFocus(50)"), False)):
        walk = layout(skin_built, FILE, facts=facts)
        walk.at = LIST if len(facts) == 2 else ""
        parts = [one for one in rows.find(look) if one.get("type") == "label" or one.findtext("texture") == "$VAR[LM_RowCover]"]
        assert len(parts) == count and {one.findtext("textcolor") for one in parts if look == "itemlayout"} <= {None, "$VAR[LM_Profile_text]", "$VAR[LM_Profile_textMuted]"}
        for part in parts:
            (fade,) = part.findall("animation")
            assert fade.get("effect") == "fade" and fade.get("time") == "0" and walk.holds(fade.get("condition")) == muted, (look, facts)


def test_no_row_is_lit_behind_a_menu(screen, skin_built):
    """The list of the sheets has the number of the queue, and Kodi asks the window on top which control has the focus."""
    for open_menu, lit in ((False, True), (True, False)):
        walk = screen("playing", *BESIDE_IS_ON, *(["System.HasActiveModalDialog"] if open_menu else []))
        walk.at = LIST
        box = next(one for one in control(walk.root, LIST).find("focusedlayout") if one.findtext("texture") == "lexmedia/xml/box10.png")
        assert walk.holds(box.findtext("visible")) == lit
        assert ("FocusInk" in walk.variables["LM_SongInk_50"].find("value").text and walk.holds(walk.variables["LM_SongInk_50"].find("value").get("condition"))) == lit
        assert walk.holds(walk.variables["LM_RowSoft_50"].find("value").get("condition")) == lit
    usual = Walk(skin_built, FILE, facts=("System.HasActiveModalDialog",))
    usual.at = LIST
    assert usual.holds(usual.variables["LM_SongInk_50"].find("value").get("condition")), "the usual layout and the lists of Music stay as they are"


def test_the_queue_can_be_cleared(screen):
    assert screen("editing").point(CLEAR).click().done == ["NotifyAll(script.lexmedia,queue_clear)"]


def test_the_note_of_the_song_leaves_with_the_screen(screen):
    assert "ClearProperty(lm.queue.followed,home)" in [way.text for way in screen("playing").root.findall("onunload")]


def told(walk, label):
    return any(label in (one.findtext("label") or "") and walk.shown(one) for one in walk.root.iter("control"))


@pytest.mark.parametrize("name, count, empty", [("playing", True, False), ("lyrics", False, False), ("nothing at all", True, True), ("radio", False, False)])
def test_the_words_of_the_right_column(screen, name, count, empty):
    walk = screen(name, *([] if SONGS in STATES[name][0] else ["Integer.IsEqual(Container(50).NumItems,0)"]))
    assert (told(walk, "LM_QueueCount"), told(walk, "$LOCALIZE[31413]")) == (count, empty)


@pytest.mark.parametrize("name, seen", [("playing", True), ("radio", False)])
def test_a_panel_lies_behind_the_column_over_a_visualisation(screen, name, seen):
    for facts in ((), ("Visualisation.Enabled",)):
        walk = screen(name, *facts)
        walk.properties["Visualisation.Name"] = "Spectrum"
        panel, = (one for one in walk.root.iter("control") if one.findtext("texture") == "lexmedia/xml/box16.png")
        assert walk.shown(panel) == (seen and bool(facts))


def test_the_playing_row_has_its_bars_and_a_long_title_scrolls(screen):
    root = screen("playing").root
    for look in ("itemlayout", "focusedlayout"):
        assert any("ListItem.IsPlaying" in (one.findtext("visible") or "") for one in control(root, LIST).find(look).iter("control")), look
    title, = (one for one in root.iter("control") if one.findtext("label") == "$VAR[LM_MiniTitle]")
    assert title.findtext("scroll") == "true"


def test_the_last_line_of_the_lyrics_is_whole(screen):
    from builder.assemble import LINE
    from builder.areas.music import FONTS
    line = FONTS["lm_music_lyrics"][2]["size"] / SCALE * LINE
    lines = number_of(control(screen("lyrics").root, "7060"), "height") / line
    assert lines % 1 < 0.1 and lines > 10
