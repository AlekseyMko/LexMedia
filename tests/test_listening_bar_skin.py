"""Where the bar stands and what its buttons do, read from the built skin (issue 71)."""
import re
import xml.etree.ElementTree as ET

import pytest

from builder.assemble import without_expressions

FACT = re.compile(r"[A-Za-z][\w.]*(?:\([^()]*(?:\([^()]*\)[^()]*)*\)[\w.]*)*")
LAST = "String.IsEmpty(Window(home).Property(lm.last))"
RADIO_LAST = "String.IsEqual(Window(home).Property(lm.last),radio)"
MUSIC, RADIO, PLAYLIST = "Window.IsActive(music)", "Window.IsActive(radiochannels)", "Window.IsActive(1143)"
NO_LYRICS = "String.IsEmpty(MusicPlayer.Lyrics)"
NO_KIND ="String.IsEmpty(Window(home).Property(lm.pl.music))"
SONG, STATION, FILM = ("Player.HasMedia", "Player.HasAudio"), ("Player.HasMedia", "Player.HasAudio", "PVR.IsPlayingRadio"), ("Player.HasMedia", "Player.HasVideo")


def holds(condition, *true):
    """A condition of Kodi with these facts true and every other one false."""
    text = FACT.sub(lambda fact: str(fact[0] in true), without_expressions(condition))
    return eval(text.replace("[", "(").replace("]", ")").replace("!", " not ").replace("+", " and ").replace("|", " or ").strip())


def shown(control, *true):
    return holds(control.findtext("visible") or "true", "true", *true)


def clicks(button, *true):
    return [way.text for way in button.findall("onclick") if holds(way.get("condition") or "true", "true", *true)]


@pytest.fixture(scope="module")
def bar(skin_built):
    includes = ET.parse(skin_built / "xml/Includes_LexMedia_Music.xml").getroot()
    return next(include for include in includes.findall("include") if include.get("name") == "LM_MiniPlayer")


@pytest.fixture(scope="module")
def playing_screen(skin_built):
    return ET.parse(skin_built / "xml/MyPlaylist.xml").getroot()


def control(tree, ident):
    return next(node for node in tree.iter("control") if node.get("id") == str(ident))


@pytest.mark.parametrize("place,plays,heard,stands", [
    ("Window.IsActive(home)", SONG, True, True), ("Window.IsActive(videos)", STATION, True, True),
    ("Window.IsActive(home)", (), True, False), ("Window.IsActive(videos)", (), True, False),
    (MUSIC, (), True, True), (RADIO, (), True, True), (MUSIC, (), False, False), (RADIO, (), False, False),
    (MUSIC, FILM, True, False), (PLAYLIST, (), True, True)])
def test_the_bar_stands_everywhere_with_a_player_and_in_music_and_radio_without(bar, place, plays, heard, stands):
    assert shown(control(bar, 8100), place, *plays, *([] if heard else [LAST])) == stands


def test_a_playlist_of_films_has_no_bar_without_a_player():
    assert not holds("$EXP[lm_bar]", PLAYLIST, NO_KIND)


def test_the_buttons_go_on_without_a_player(bar, playing_screen):
    for tree, play, before, after, again in ((bar, 8001, 8005, 8002, 8006), (playing_screen, 704, 703, 705, 706)):
        own = {play: "PlayerControl(Play)", before: "PlayerControl(Previous)", after: "PlayerControl(Next)", again: "PlayerControl(Repeat)"}
        idle = {play: "music_resume", before: "music_resume|-1", after: "music_resume|1", again: "music_repeat"}
        for ident in own:
            assert clicks(control(tree, ident), *SONG) == [own[ident]]
            assert clicks(control(tree, ident)) == [f"NotifyAll(script.lexmedia,{idle[ident]})"]


def test_a_waiting_station_has_play_alone(bar, playing_screen):
    assert clicks(control(bar, 8001), RADIO_LAST) == ["NotifyAll(script.lexmedia,music_resume)"]
    assert not clicks(control(bar, 8005), RADIO_LAST) and not clicks(control(bar, 8002), RADIO_LAST)
    for ident in (703, 705):
        assert not holds(control(playing_screen, ident).findtext("enable"), RADIO_LAST)
        assert holds(control(playing_screen, ident).findtext("enable"), *STATION)


def test_the_menu_needs_a_player(skin_built):
    from test_kodi_skin_next_episode import window
    menu = control(window(skin_built, "MyPlaylist.xml"), 709).findtext("enable")
    assert not holds(menu, "true") and holds(menu, *SONG)


def ink(built, name, *true):
    """The colour a variable gives, without the skin's own prefix."""
    found = next(variable for file in (built / "xml").glob("*.xml") for variable in ET.parse(file).getroot().findall("variable") if variable.get("name") == name)
    colour = next(value.text for value in found.findall("value") if holds(value.get("condition") or "true", "true", *true))
    return re.search(r"([A-Za-z]+)\]?$", colour)[1]


@pytest.mark.parametrize("name,number,rest", [("LM_MiniColour_8007", 8007, "text"), ("LM_MusicInk_707", 707, "textMuted")])
def test_the_lyrics_button_is_grey_without_lyrics(skin_built, name, number, rest):
    closed, focus = "String.IsEmpty(Window(home).Property(lm.lyrics))", f"Control.HasFocus({number})"
    assert ink(skin_built, name, *SONG, closed, NO_LYRICS) == "textFaint"
    assert ink(skin_built, name, *SONG, closed, NO_LYRICS, focus) == "onFocusMuted"
    assert ink(skin_built, name, *SONG, closed) == rest


def test_the_lyrics_button_opens_only_what_is_there_and_always_closes(bar, playing_screen):
    closed, player = "String.IsEmpty(Window(home).Property(lm.lyrics))", control(playing_screen, 707)
    assert not clicks(control(bar, 8007), *SONG, NO_LYRICS) and not clicks(player, *SONG, NO_LYRICS, closed)
    assert clicks(control(bar, 8007), *SONG) == ["SetProperty(lm.lyrics.open,1,home)", "ActivateWindow(MusicPlaylist)"]
    assert clicks(player, *SONG, closed) == ["SetProperty(lm.lyrics,1,home)", "SetFocus(7061)"]
    assert clicks(player, *SONG, NO_LYRICS) == ["ClearProperty(lm.lyrics,home)"], "the next song has none"
    assert player.findtext("enable") == "true", "a disabled button cannot hold the focus when the song changes"


def test_close_forgets_and_leaves_the_bar(bar):
    assert clicks(control(bar, 8003))[0] == "NotifyAll(script.lexmedia,music_close)"
    assert not any("PlayerControl" in way.text for way in control(bar, 8003).findall("onclick"))


def test_the_playing_screen_stays_open_while_something_waits(skin_built):
    timers = {timer.findtext("name"): timer for timer in ET.parse(skin_built / "xml/Timers.xml").findall("timer")}
    screen, parking = "Window.IsActive(musicplaylist)", "String.IsEmpty(Window(home).Property(lm.parking))"
    gone = timers["lm_now_gone"]
    assert not holds(gone.findtext("start"), screen, parking)
    assert holds(gone.findtext("start"), screen, parking, LAST)
    assert holds(gone.find("onstop").get("condition"), screen, LAST) and not holds(gone.find("onstop").get("condition"), screen)


def test_leaving_music_does_not_keep_the_room_of_the_bar_on_the_next_page(skin_built):
    timers = {timer.findtext("name"): timer for timer in ET.parse(skin_built / "xml/Timers.xml").findall("timer")}
    keeps = timers["lm_idle_anchor"].findall("onstop")[-1].get("condition")
    assert not holds(keeps, "Window.IsActive(home)")
    assert holds(keeps, MUSIC, LAST), "closed with the X: the list stays where it is"
    assert not holds(keeps, MUSIC, *SONG), "Play was pressed: the bar is still there"
    ended = timers["lm_player_anchor"].findall("onstop")[-1].get("condition")
    assert holds(ended, "Window.IsActive(home)") and not holds(ended, MUSIC)
