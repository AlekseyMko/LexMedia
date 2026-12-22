"""The end of an episode: the page of the next one when it does not play on, the button with its countdown when it does, and nothing at all in a playlist."""
import importlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
LIB = SKIN / "script/resources/lib/lexmedia"
sys.path[:0] = [str(SKIN), str(SKIN / "script/resources/lib")]

from lexmedia import languages, segments  # noqa: E402

PACKAGE = "next_episode_fixture"
NEXT_BUTTON = "ActivateWindow(1132)"
PAGE = "ActivateWindow(1133)"


def episode(season, number, show=7):
    ident = season * 10 + number
    return {"episodeid": ident, "tvshowid": show, "season": season, "episode": number, "title": f"Part {number}", "showtitle": "Paper Cities", "type": "episode",
            "file": f"/shows/{season}-{number}.mkv", "runtime": 2520, "plot": "A plan is made.", "art": {"thumb": "image://still/", "tvshow.fanart": "image://fanart/"},
            "playcount": 0, "resume": {"position": 0}, "lastplayed": ""}


class Kodi:
    """One film that plays, its playlist, the settings and the windows. Every wait of the helper takes a quarter of a second of the film."""

    def __init__(self):
        self.episodes = [episode(1, 1), episode(1, 2), episode(2, 1)]
        self.film = self.episodes[0]
        self.left, self.entries, self.now, self.chapter = 15, 1, 0.0, ""
        self.plays_on, self.stored = [], {}
        self.properties, self.windows, self.done, self.asked = {}, {"fullscreenvideo"}, [], []

    getProperty = lambda self, name: self.properties.get(name, "")
    setProperty = lambda self, name, value: self.properties.__setitem__(name, value)
    clearProperty = lambda self, name: self.properties.pop(name, None)

    def sees(self, condition):
        if condition.startswith("!"):
            return not self.sees(condition[1:])
        if " + " in condition:
            return all(self.sees(part) for part in condition.split(" + "))
        name, _, value = condition.rstrip(")").partition("(")
        if name == "Window.IsActive":
            return value in self.windows
        if name == "Skin.HasSetting":
            return value in self.stored
        return {"Player.HasVideo": bool(self.film), "Integer.IsGreater(Playlist.Length(video),1)": self.entries > 1,
                "System.HasActiveModalDialog": bool(self.windows - {"fullscreenvideo", "1141"}),
                "String.IsEmpty(Window(home).Property(lm.next.ready))": not self.getProperty("lm.next.ready")}.get(condition, False)

    def label(self, name):
        film = self.film or {}
        return {"Player.Filenameandpath": film.get("file", ""), "Player.FilenameAndPath": film.get("file", ""), "Player.TimeRemaining(secs)": str(self.left),
                "Player.Chapter": "2" if self.chapter else "", "Player.ChapterName": self.chapter}.get(name, "")

    def builtin(self, command, wait=False):
        self.done.append(command)
        name, _, value = command.rstrip(")").partition("(")
        if name == "ActivateWindow":
            self.windows.add(value)
        if name == "Dialog.Close":
            self.windows.discard(value.split(",")[0])
        if name == "PlayMedia":
            self.film = None

    def rpc(self, text):
        request = json.loads(text)
        method, asked = request["method"], request["params"]
        self.asked.append(method)
        answer = {"Player.GetItem": {"item": self.film}, "Settings.GetSettingValue": {"value": self.plays_on},
                  "VideoLibrary.GetEpisodes": {"episodes": self.episodes},
                  "VideoLibrary.GetEpisodeDetails": {"episodedetails": next((one for one in self.episodes if one["episodeid"] == asked.get("episodeid")), None)}}
        return json.dumps({"id": 1, "result": answer.get(method, {})})

    def wait(self, seconds):
        self.now += seconds
        self.left = max(1, self.left - seconds)
        return self.now > 60


@pytest.fixture
def kodi(monkeypatch):
    state = Kodi()
    package = ModuleType(PACKAGE)
    package.__path__ = [str(LIB)]
    monkeypatch.setitem(sys.modules, PACKAGE, package)
    monkeypatch.setitem(sys.modules, "xbmc", SimpleNamespace(
        getInfoLabel=state.label, getCondVisibility=state.sees, executebuiltin=state.builtin, executeJSONRPC=state.rpc, getLanguage=lambda _: "English (UK)",
        getSkinDir=lambda: "skin.lexmedia", Monitor=lambda: SimpleNamespace(waitForAbort=state.wait), ENGLISH_NAME=1, LOGWARNING=2, log=lambda *_: None))
    monkeypatch.setitem(sys.modules, "xbmcgui", SimpleNamespace(Window=lambda _: state, WindowXMLDialog=object))
    for name in ("xbmcvfs", "xbmcaddon", "xbmcplugin"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    state.module = lambda name: importlib.import_module(f"{PACKAGE}.{name}")
    monkeypatch.setattr(state.module("wrap"), "faces", lambda: dict.fromkeys(("Regular", "Bold"), state.module("wrap").Face({})))
    monkeypatch.setattr(state.module("prompt"), "time", SimpleNamespace(monotonic=lambda: state.now))
    yield state
    for name in [name for name in sys.modules if name.startswith(PACKAGE + ".")]:
        sys.modules.pop(name)


def shown(state, name):
    return state.getProperty(f"lm.next.{name}")


def ends(state, by_itself=True):
    """The player is gone, then Kodi tells how it ended."""
    state.film = None
    state.windows.discard("fullscreenvideo")
    state.module("next_episode").film_over("1" if by_itself else "")


def test_an_episode_that_does_not_play_on_leads_to_the_page_of_the_next_one(kodi):
    kodi.module("next_episode").ahead()
    assert kodi.done == [], "nothing shows over the film"
    ends(kodi)
    assert kodi.done == [PAGE]
    assert (shown(kodi, "seen"), shown(kodi, "show"), shown(kodi, "label")) == ("S1 E1, watched", "Paper Cities", "Next episode")
    assert (shown(kodi, "title"), shown(kodi, "length"), shown(kodi, "plot")) == ("S1 E2 · Part 2", "42 min", "A plan is made.")
    assert (shown(kodi, "still"), shown(kodi, "fanart")) == ("image://still/", "image://fanart/")
    assert (shown(kodi, "play"), shown(kodi, "open")) == ("Play", "Open TV show")


def test_the_next_season_follows_the_last_episode_of_one(kodi):
    kodi.film = kodi.episodes[1]
    kodi.module("next_episode").ahead()
    assert shown(kodi, "title") == "S2 E1 · Part 1" and shown(kodi, "season") == "2"


def test_nothing_pauses_or_shows_in_the_last_seconds_of_an_episode_that_does_not_play_on(kodi):
    kodi.module("prompt").near_end()
    assert kodi.done == [] and "Player.PlayPause" not in kodi.asked


def test_the_button_with_its_countdown_plays_the_next_episode_when_it_plays_on(kodi):
    kodi.plays_on, kodi.left = [1, 2], 5
    kodi.module("next_episode").ahead()
    assert not shown(kodi, "ready"), "no page while the next episode plays by itself"
    kodi.module("prompt").near_end()
    assert kodi.done[0] == NEXT_BUTTON and kodi.done[-1] == 'PlayMedia("/shows/1-2.mkv",noresume)'
    assert "Player.PlayPause" not in kodi.asked


def test_the_button_at_the_credits_stays_and_is_not_followed_by_a_pause(kodi):
    kodi.chapter = "Credits"
    kodi.module("prompt").chapter()
    assert NEXT_BUTTON in kodi.done
    assert not any("PlayMedia" in command for command in kodi.done)
    assert "Player.PlayPause" not in kodi.asked


def test_the_button_at_the_credits_plays_the_next_episode_when_pressed(kodi):
    kodi.properties |= {"lm.prompt": "next", "lm.prompt.file": "/shows/1-2.mkv"}
    kodi.module("prompt").press()
    assert kodi.done[-1] == 'PlayMedia("/shows/1-2.mkv",noresume)'


def test_a_button_put_away_does_not_pause_the_end(kodi):
    kodi.properties["lm.prompt"] = "next"
    kodi.module("prompt").dismiss()
    assert "Player.PlayPause" not in kodi.asked and kodi.getProperty("lm.prompt.cancelled") == "/shows/1-1.mkv"


@pytest.mark.parametrize("plays_on", [[], [1, 2]])
@pytest.mark.parametrize("chapter", ["", "Credits"])
def test_a_playlist_plays_on_with_nothing_on_top(kodi, plays_on, chapter):
    kodi.plays_on, kodi.entries, kodi.chapter = plays_on, 3, chapter
    kodi.module("next_episode").ahead()
    assert not shown(kodi, "ready")
    kodi.module("prompt").near_end()
    kodi.module("prompt").chapter()
    assert kodi.getProperty("lm.prompt") != "next" and "Player.PlayPause" not in kodi.asked


def test_a_playlist_keeps_the_button_that_skips_the_credits(kodi, monkeypatch):
    kodi.entries, kodi.chapter = 3, "Credits"
    offered = []
    monkeypatch.setattr(kodi.module("prompt"), "offer", lambda kind, after=None: offered.append(kind))
    kodi.module("prompt").chapter()
    assert offered == ["credits"]


@pytest.mark.parametrize("why", ["film", "last episode", "outside the library", "sleep timer", "switched off"])
def test_no_page(kodi, why):
    if why == "film":
        kodi.film = {"type": "movie", "title": "A film", "file": "/films/a.mkv"}
    if why == "last episode":
        kodi.film = kodi.episodes[-1]
    if why == "outside the library":
        kodi.film = {**kodi.film, "tvshowid": -1}
    if why == "sleep timer":
        assert kodi.module("video_sleep").arm()
    if why == "switched off":
        kodi.stored["no_next_episode"] = True
    kodi.module("next_episode").ahead()
    ends(kodi)
    assert kodi.done == []


def test_a_sleep_timer_set_in_the_last_seconds_takes_the_page_away(kodi, monkeypatch):
    kodi.module("next_episode").ahead()
    player = kodi.module("area_player")
    monkeypatch.setattr(player, "sleep_timer", lambda minutes: None)
    monkeypatch.setattr(player.video_sleep, "watch", lambda token: None)
    player.choose("sleep:video")
    ends(kodi)
    assert PAGE not in kodi.done


def test_a_stop_by_the_user_or_an_error_opens_no_page(kodi):
    kodi.module("next_episode").ahead()
    assert shown(kodi, "ready")
    ends(kodi, by_itself=False)
    assert kodi.done == [] and not shown(kodi, "ready"), "the cover would stay"


def test_a_film_that_stops_while_the_page_is_written_leaves_no_cover(kodi, monkeypatch):
    page = kodi.module("next_episode")
    put = page.put

    def stopped_meanwhile(name, value):
        put(name, value)
        if name == "season":
            ends(kodi, by_itself=False)
    monkeypatch.setattr(page, "put", stopped_meanwhile)
    page.ahead()
    assert not shown(kodi, "ready")


@pytest.mark.parametrize("data, told", [('{"end": true}', "1"), ('{"end": false, "item": {}}', "")])
def test_kodi_tells_how_a_film_ended(kodi, monkeypatch, data, told):
    sys.modules["xbmc"].Monitor = object
    listener = kodi.module("listener").Listener()
    calls = []
    monkeypatch.setattr(listener, "start", calls.append)
    listener.onNotification("xbmc", "Player.OnStop", data)
    assert calls == [["film_over", told]]


def test_play_starts_the_next_episode_from_its_beginning_under_the_page(kodi):
    kodi.module("next_episode").ahead()
    ends(kodi)
    kodi.module("next_episode").play()
    assert kodi.done == [PAGE, 'PlayMedia("/shows/1-2.mkv",noresume)']


def test_the_show_opens_on_the_next_episode_under_the_cover(kodi, monkeypatch):
    kodi.module("next_episode").ahead()
    ends(kodi)
    opened = []
    monkeypatch.setattr(kodi.module("area_library"), "open_episode", lambda *where: opened.append((*where, shown(kodi, "ready"), "1133" in kodi.windows)))
    kodi.module("next_episode").open_show()
    assert opened == [("7", "1", "2", "1", False)] and not shown(kodi, "ready")


def test_a_show_that_cannot_be_read_leaves_no_cover(kodi, monkeypatch):
    def broken(*_):
        raise KeyError("season")
    monkeypatch.setattr(kodi.module("area_library"), "open_episode", broken)
    with pytest.raises(KeyError):
        kodi.module("next_episode").open_show()
    assert not shown(kodi, "ready")


@pytest.mark.parametrize("open_already", [True, False])
def test_the_page_of_the_show_lands_on_the_asked_episode(kodi, monkeypatch, open_already):
    library = kodi.module("area_library")
    shows, pages = [], []
    monkeypatch.setattr(library, "show", lambda page, opens, focus=None: shows.append((page["id"], opens)))
    monkeypatch.setattr(library, "open_page", lambda kind, ident, season=None: pages.append((kind, ident, season)))
    if open_already:
        kodi.windows.add("1141")
        kodi.properties["lm.pages"] = json.dumps([{"kind": "tvshow", "id": 7}])
    library.open_episode("7", "2", "1")
    assert (shows, pages) == (([(7, False)], []) if open_already else ([], [("tvshow", "7", "2")]))
    assert kodi.getProperty("lm.land") == "1"
    if open_already:
        assert (kodi.getProperty("lm.season"), kodi.getProperty("lm.season.of")) == ("2", "7")


def test_the_asked_episode_is_the_row_of_the_focus_once(kodi, monkeypatch):
    library = kodi.module("area_library")
    first, second = {**episode(1, 1), "playcount": 1}, episode(1, 2)
    third = episode(1, 3)
    monkeypatch.setattr(library, "fetch", lambda *_: {"title": "Paper Cities"})
    monkeypatch.setattr(library.library_folders, "load", lambda: {})
    monkeypatch.setattr(library.library, "scoped_episodes", lambda *_, **__: [first, second, third])
    monkeypatch.setattr(library.kodi, "call", lambda *_: {"seasons": [{"season": 1, "seasonid": 3, "title": "Season 1"}]})
    monkeypatch.setattr(library, "describe_title", lambda *_: None)
    monkeypatch.setattr(library, "describe_similar", lambda *_: None)
    library.put("land", "3")
    rows = []
    for _ in range(2):
        library.describe_show({"kind": "tvshow", "id": 7}, library.titles.texts("en"), None)
        rows.append(kodi.getProperty("lm.p.row"))
    assert rows == ["2", "1"]


@pytest.mark.parametrize("page_open", [True, False])
def test_the_page_below_takes_no_focus_from_the_page_of_the_next_episode(kodi, monkeypatch, page_open):
    library = kodi.module("area_library")
    shows, lists = [], []
    monkeypatch.setattr(library.area_home, "refresh", lists.append)
    monkeypatch.setattr(library, "show", lambda *_: shows.append(1))
    kodi.windows.add("1141")
    kodi.properties["lm.pages"] = json.dumps([{"kind": "tvshow", "id": 7}])
    if page_open:
        kodi.windows.add("1133")
    library.ended()
    assert lists == ["list"] and shows == ([] if page_open else [1])


# what the skin does without the helper

def window(built, canvas, name):
    return ET.parse(built / canvas / name).getroot()


def timers(built):
    return {node.findtext("name"): node for node in ET.parse(built / "xml/Timers.xml").getroot().findall("timer")}


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_the_cover_stands_from_the_frame_the_film_is_gone_and_takes_no_key(skin_built, canvas):
    root = window(skin_built, canvas, "Custom_1134_LexMediaNextCover.xml")
    assert root.findtext("visible") == "!String.IsEmpty(Window(home).Property(lm.next.ready)) + !Player.HasVideo"
    assert root.get("type") == "dialog" and root.get("modality") is None, "Kodi makes a dialog with a condition modeless unless it says modal"
    picture = root.find("controls/control")
    assert picture.find("texture").get("background") is None, "a picture loaded in the background would come too late"
    assert root.findall(".//animation") == []


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_the_page_has_two_buttons_and_back_goes_to_the_show(skin_built, canvas):
    root = window(skin_built, canvas, "Custom_1133_LexMediaNextEpisode.xml")
    buttons = {node.get("id"): node for node in root.iter("control") if node.get("type") == "button"}
    assert root.findtext("defaultcontrol") == "1201" and set(buttons) == {"1201", "1202", "9990"}
    assert [buttons[ident].findtext("onclick") for ident in ("1201", "1202")] == ["NotifyAll(script.lexmedia,next_play)", "NotifyAll(script.lexmedia,next_show)"]
    assert [buttons[ident].findtext("onback") for ident in ("1201", "1202")] == ["9990", "9990"]
    assert buttons["9990"].findtext("onfocus") == "NotifyAll(script.lexmedia,next_show)"
    icons = [picture.text for picture in root.iter("texture") if picture.text and "/icons/" in picture.text]
    assert set(icons) == {"lexmedia/icons/PlayArrow.png", "lexmedia/icons/List.png"} and (skin_built / "media/lexmedia/icons/List.png").exists()
    assert (skin_built / f"media/lexmedia/{canvas}/mask_still.png").exists()
    assert not re.search(r"\[\[|\{\{", ET.tostring(root, encoding="unicode"))


def test_every_back_key_and_the_right_button_go_to_the_show(skin_out):
    keys = ET.parse(skin_out / "lexmedia.xml").getroot().find("window1133")
    backs = {(key.tag, key.get("mod")) for key in keys.find("keyboard")}
    assert backs == {("browser_back", None), ("browser_back", "longpress"), ("escape", None), ("escape", "longpress"), ("backspace", None)}
    assert {key.text for section in keys for key in section} == {"SetFocus(9990)"} and keys.find("mouse/rightclick") is not None


def test_the_page_is_written_only_for_an_episode_that_plays_on_its_own(skin_built):
    ahead = timers(skin_built)["lm_next_ahead"]
    start = ahead.findtext("start").split(" + ")
    for part in ("Window.IsActive(fullscreenvideo)", "!String.IsEmpty(VideoPlayer.TVShowTitle)", "!Integer.IsGreater(Playlist.Length(video),1)",
                 "!Playlist.IsRepeat(video)", "!Playlist.IsRepeatOne(video)"):
        assert part in start
    assert ahead.findtext("onstart") == "NotifyAll(script.lexmedia,next_ahead)"
    gone = ahead.find("onstop")
    assert (gone.get("condition"), gone.text) == ("Player.HasVideo", "ClearProperty(lm.next.ready,home)"), "at the end of the film the cover needs it"


def test_the_next_episode_is_offered_only_for_an_episode_that_plays_on_its_own(skin_built):
    start = timers(skin_built)["lm_near_end"].findtext("start")
    assert "!String.IsEmpty(VideoPlayer.TVShowTitle) + !Integer.IsGreater(Playlist.Length(video),1)" in start


def test_the_page_goes_when_a_film_has_the_screen(skin_built):
    gone = timers(skin_built)["lm_next_gone"]
    assert gone.findtext("start") == "Window.IsActive(1133) + Window.IsActive(fullscreenvideo) + Player.HasVideo"
    assert gone.findtext("onstart") == "Dialog.Close(1133)"


def test_kodi_reads_every_timer(skin_built):
    assert "$EXP[" not in (skin_built / "xml/Timers.xml").read_text(), "Kodi replaces no expressions in Timers.xml"


# the switch and the words

def test_the_switch_follows_continue_to_next_episode_and_is_on_until_switched_off():
    from builder.areas import settings
    rows = settings.page_rows("video_playback")
    order = [row["id"] for row in rows]
    row = rows[order.index("next_episode")]
    assert order[order.index("next_episode") - 1] == "auto_play_next_episode" and row["section"] == rows[order.index("auto_play_next_episode")]["section"]
    assert row["shape"] == "switch" and row["state"] == "!Skin.HasSetting(no_next_episode)" and row["click"] == "Skin.ToggleSetting(no_next_episode)"
    assert [one["control"] for one in rows if one["id"] != "next_episode"] == list(range(142, 166)) and row["control"] == 166
    assert 'flag("no_next_episode")' in (LIB / "next_episode.py").read_text()


@pytest.mark.parametrize("code", languages.CODES)
def test_the_words_of_the_page_and_the_switch_are_there_in_every_language(code):
    from builder.areas import settings
    assert segments.PAGE[code]["next"] and segments.PAGE[code]["watched"].count("{}") == 1
    assert settings.own("next_episode")[code]
    assert settings.entries()["auto_play_next_episode"]["title"][code] in settings.own("next_episode_note")[code]
