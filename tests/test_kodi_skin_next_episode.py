"""The end of an episode: the page of the next one when it does not play on, the button with its countdown when it does, and nothing at all in a playlist."""
import importlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from test_ready_signal import built_timers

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
        self.left, self.entries, self.now, self.chapter, self.repeat = 15, 1, 0.0, "", ""
        self.plays_on, self.stored = [], {}
        self.properties, self.windows, self.done, self.asked = {}, {"fullscreenvideo"}, [], []
        self.slow_window, self.told = False, None

    getProperty = lambda self, name: self.properties.get(name, "")
    setProperty = lambda self, name, value: self.properties.__setitem__(name, value)
    clearProperty = lambda self, name: self.properties.pop(name, None)

    def sees(self, condition):
        if condition.startswith("!"):
            return not self.sees(condition[1:])
        if " | " in condition:
            return any(self.sees(part) for part in condition.split(" | "))
        if " + " in condition:
            return all(self.sees(part) for part in condition.split(" + "))
        name, _, value = condition.rstrip(")").partition("(")
        if name == "Window.IsActive":
            return value in self.windows
        if name == "Skin.HasSetting":
            return value in self.stored
        if name in ("Playlist.IsRepeat", "Playlist.IsRepeatOne"):
            return self.repeat == name
        if condition.startswith("Integer.IsGreater(Container(860).NumItems,"):
            return True
        if condition.startswith("String.IsEqual(Container(860).ListItem.Season,"):
            return condition[:-1].rpartition(",")[2] == self.getProperty("lm.season")
        return {"Player.HasVideo": bool(self.film), "Integer.IsGreater(Playlist.Length(video),1)": self.entries > 1,
                "Skin.TimerIsRunning(lm_next_ahead)": bool(self.film) and self.left <= 15 and "fullscreenvideo" in self.windows,
                "System.HasActiveModalDialog": bool(self.windows - {"fullscreenvideo", "1141"}),
                "String.IsEmpty(Window(home).Property(lm.next.ready))": not self.getProperty("lm.next.ready")}.get(condition, False)

    def label(self, name):
        film = self.film or {}
        return {"Player.Filenameandpath": film.get("file", ""), "Player.FilenameAndPath": film.get("file", ""), "Player.TimeRemaining(secs)": str(self.left),
                "Player.Chapter": "2" if self.chapter else "", "Player.ChapterName": self.chapter}.get(name, "")

    def builtin(self, command, wait=False):
        self.done.append(command)
        name, _, value = command.rstrip(")").partition("(")
        if name == "ActivateWindow" and not self.slow_window:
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
                  "VideoLibrary.GetEpisodes": {"episodes": self.episodes}, "VideoLibrary.GetTVShowDetails": {"tvshowdetails": {"title": "Paper Cities"}},
                  "VideoLibrary.GetSeasons": {"seasons": [{"season": one, "seasonid": 70 + one, "title": f"Season {one}"} for one in sorted({one["season"] for one in self.episodes})]},
                  "VideoLibrary.GetSeasonDetails": {"seasondetails": {"season": asked.get("seasonid", 70) - 70, "tvshowid": 7, "title": "Season"}},
                  "VideoLibrary.GetEpisodeDetails": {"episodedetails": next((one for one in self.episodes if one["episodeid"] == asked.get("episodeid")), None)}}
        return json.dumps({"id": 1, "result": answer.get(method, {})})

    def wait(self, seconds):
        self.now += seconds
        self.left = max(1, self.left - seconds)
        if self.told:
            told, self.told = self.told, None
            told()
        return self.now > 60

    def call(self, name, *values):
        """A call of the skin or of Kodi, the way it reaches the helper."""
        return next(area.COMMANDS[name] for area in map(self.module, ("area_player", "area_library")) if name in area.COMMANDS)(*values)


@pytest.fixture
def kodi(monkeypatch):
    state = Kodi()
    package = ModuleType(PACKAGE)
    package.__path__ = [str(LIB)]
    monkeypatch.setitem(sys.modules, PACKAGE, package)
    monkeypatch.setitem(sys.modules, "xbmc", SimpleNamespace(
        getInfoLabel=state.label, getCondVisibility=state.sees, executebuiltin=state.builtin, executeJSONRPC=state.rpc, getLanguage=lambda _: "English (UK)",
        getSkinDir=lambda: "skin.lexmedia", Monitor=lambda: SimpleNamespace(waitForAbort=state.wait), ENGLISH_NAME=1, LOGWARNING=2, log=lambda *_: None,
        getLocalizedString=str))
    monkeypatch.setitem(sys.modules, "xbmcgui", SimpleNamespace(Window=lambda _: state, WindowXMLDialog=object))
    for name in ("xbmcvfs", "xbmcaddon", "xbmcplugin"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    state.module = lambda name: importlib.import_module(f"{PACKAGE}.{name}")
    monkeypatch.setattr(state.module("wrap"), "faces", lambda: dict.fromkeys(("Regular", "Bold"), state.module("wrap").Face({})))
    monkeypatch.setattr(state.module("prompt"), "time", SimpleNamespace(monotonic=lambda: state.now))
    state.rows = []
    monkeypatch.setattr(state.module("area_home"), "refresh", lambda what: state.rows.append((what, [*state.done], shown(state, "ready"))))
    yield state
    for name in [name for name in sys.modules if name.startswith(PACKAGE + ".")]:
        sys.modules.pop(name)
    assert "Player.PlayPause" not in state.asked, "nothing pauses the end of an episode"


def shown(state, name):
    return state.getProperty(f"lm.next.{name}")


def ends(state, by_itself=True, told="first"):
    """The player is gone. Kodi tells how it ended before the skin's timer sees it, after that, or never."""
    state.film = None
    state.windows.discard("fullscreenvideo")

    def tell():
        state.call("film_over", "1" if by_itself else "")
    if told == "first":
        tell()
    state.told = tell if told == "late" else None
    state.call("ended")


def test_an_episode_that_does_not_play_on_leads_to_the_page_of_the_next_one(kodi):
    kodi.call("next_ahead")
    assert kodi.done == [], "nothing shows over the film"
    ends(kodi)
    assert kodi.done == [PAGE]
    assert (shown(kodi, "seen"), shown(kodi, "show"), shown(kodi, "label")) == ("S1 E1, watched", "Paper Cities", "Next episode")
    assert (shown(kodi, "title"), shown(kodi, "length"), shown(kodi, "plot")) == ("S1 E2 · Part 2", "42 min", "A plan is made.")
    assert (shown(kodi, "still"), shown(kodi, "fanart")) == ("image://still/", "image://fanart/")
    assert (shown(kodi, "play"), shown(kodi, "open")) == ("Play", "Open TV show")


def test_the_next_season_follows_the_last_episode_of_one(kodi):
    kodi.film = kodi.episodes[1]
    kodi.call("next_ahead")
    assert shown(kodi, "title") == "S2 E1 · Part 1" and shown(kodi, "season") == "2"


def test_an_episode_with_the_number_zero_is_a_place_to_land_on(kodi):
    kodi.episodes = [episode(1, 1), episode(2, 0)]
    kodi.call("next_ahead")
    assert (shown(kodi, "season"), shown(kodi, "episode")) == ("2", "0")


def test_nothing_pauses_or_shows_in_the_last_seconds_of_an_episode_that_does_not_play_on(kodi):
    kodi.module("prompt").near_end()
    assert kodi.done == []


def test_the_button_with_its_countdown_plays_the_next_episode_when_it_plays_on(kodi):
    kodi.plays_on, kodi.left = [1, 2], 5
    kodi.call("next_ahead")
    assert not shown(kodi, "ready"), "no page while the next episode plays by itself"
    kodi.module("prompt").near_end()
    assert kodi.done[0] == NEXT_BUTTON and kodi.done[-1] == 'PlayMedia("/shows/1-2.mkv",noresume)'


def test_the_button_at_the_credits_goes_after_its_seconds_and_plays_nothing(kodi):
    kodi.chapter = "Credits"
    kodi.module("prompt").chapter()
    assert kodi.done == [NEXT_BUTTON, "Dialog.Close(1132)"]
    assert kodi.getProperty("lm.prompt") == "" and kodi.now < segments.SHOWN_S["next"] + 1, "the call ends with the button"


def test_the_button_at_the_credits_plays_the_next_episode_when_pressed(kodi):
    kodi.properties |= {"lm.prompt": "next", "lm.prompt.file": "/shows/1-2.mkv"}
    kodi.module("prompt").press()
    assert kodi.done[-1] == 'PlayMedia("/shows/1-2.mkv",noresume)'


def test_a_button_put_away_is_not_offered_again_in_this_film(kodi):
    kodi.properties["lm.prompt"] = "next"
    kodi.module("prompt").dismiss()
    assert kodi.getProperty("lm.prompt.cancelled") == "/shows/1-1.mkv"


@pytest.mark.parametrize("plays_on", [[], [1, 2]])
@pytest.mark.parametrize("chapter", ["", "Credits"])
def test_a_playlist_plays_on_with_nothing_on_top(kodi, plays_on, chapter):
    kodi.plays_on, kodi.entries, kodi.chapter = plays_on, 3, chapter
    kodi.call("next_ahead")
    assert not shown(kodi, "ready")
    kodi.module("prompt").near_end()
    kodi.module("prompt").chapter()
    assert kodi.getProperty("lm.prompt") != "next"


@pytest.mark.parametrize("repeat", ["Playlist.IsRepeat", "Playlist.IsRepeatOne"])
@pytest.mark.parametrize("plays_on", [[], [1, 2]])
@pytest.mark.parametrize("chapter", ["", "Credits"])
def test_an_episode_on_repeat_offers_no_next_one(kodi, monkeypatch, repeat, plays_on, chapter):
    kodi.repeat, kodi.plays_on, kodi.chapter = repeat, plays_on, chapter
    offered = []
    monkeypatch.setattr(kodi.module("prompt"), "offer", lambda kind, after=None: offered.append(kind))
    kodi.call("next_ahead")
    kodi.call("near_end")
    kodi.call("chapter")
    assert not shown(kodi, "ready") and offered == (["credits"] if chapter else [])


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
    kodi.call("next_ahead")
    ends(kodi)
    assert kodi.done == []


def test_a_sleep_timer_set_in_the_last_seconds_takes_the_page_away(kodi, monkeypatch):
    kodi.call("next_ahead")
    player = kodi.module("area_player")
    monkeypatch.setattr(player, "sleep_timer", lambda minutes: None)
    monkeypatch.setattr(player.video_sleep, "watch", lambda token: None)
    player.choose("sleep:video")
    ends(kodi)
    assert PAGE not in kodi.done


@pytest.mark.parametrize("instead", ["sleep:0", "sleep:30", "sleep:extend"])
def test_a_sleep_timer_taken_back_in_the_last_seconds_brings_the_page(kodi, instead):
    assert kodi.module("video_sleep").arm()
    kodi.call("next_ahead")
    assert not shown(kodi, "ready")
    kodi.call("choose", instead)
    ends(kodi)
    assert kodi.done[-1] == PAGE


@pytest.mark.parametrize("before, after, page", [([], [1, 2], False), ([1, 2], [], True)])
def test_continue_to_next_episode_switched_in_the_last_seconds_decides_about_the_page(kodi, monkeypatch, before, after, page):
    player = kodi.module("area_player")
    monkeypatch.setattr(player, "show", lambda *_: None)
    monkeypatch.setattr(player.area_settings, "toggle", lambda name: setattr(kodi, "plays_on", after))
    kodi.plays_on = before
    kodi.call("next_ahead")
    assert bool(shown(kodi, "ready")) is not page
    kodi.call("choose", "toggle:autoplay")
    ends(kodi)
    assert (PAGE in kodi.done) is page


@pytest.mark.parametrize("choice", ["toggle:autoplay", "sleep:0"])
def test_nothing_is_decided_before_the_last_seconds(kodi, monkeypatch, choice):
    player = kodi.module("area_player")
    monkeypatch.setattr(player, "show", lambda *_: None)
    monkeypatch.setattr(player.area_settings, "toggle", lambda name: None)
    kodi.left = 300
    kodi.call("choose", choice)
    assert not shown(kodi, "ready") and "Player.GetItem" not in kodi.asked


def test_a_jump_back_while_the_page_is_written_leaves_nothing_ready(kodi, monkeypatch):
    page = kodi.module("next_episode")
    put = page.put

    def jumped_meanwhile(name, value):
        put(name, value)
        if name == "season":
            kodi.left = 300
    monkeypatch.setattr(page, "put", jumped_meanwhile)
    kodi.call("next_ahead")
    assert not shown(kodi, "ready")


def test_the_playing_episode_is_asked_for_once(kodi):
    kodi.call("next_ahead")
    assert shown(kodi, "ready") and kodi.asked.count("Player.GetItem") == 1


@pytest.mark.parametrize("told", ["first", "late"])
def test_the_page_opens_before_the_row_to_continue_is_read(kodi, told):
    kodi.call("next_ahead")
    ends(kodi, told=told)
    assert kodi.rows == [("list", [PAGE], "")]


def test_a_page_kodi_is_slow_to_open_keeps_its_focus(kodi, monkeypatch):
    shows = []
    monkeypatch.setattr(kodi.module("area_library"), "show", lambda *_: shows.append(1))
    kodi.windows.add("1141")
    kodi.properties["lm.pages"] = json.dumps([{"kind": "tvshow", "id": 7}])
    kodi.slow_window = True
    kodi.call("next_ahead")
    ends(kodi)
    assert kodi.done == [PAGE] and shows == [] and len(kodi.rows) == 1


def test_a_film_whose_end_kodi_tells_too_late_leaves_no_cover_and_no_page(kodi):
    kodi.call("next_ahead")
    ends(kodi, told="never")
    assert not shown(kodi, "ready") and len(kodi.rows) == 1
    kodi.call("film_over", "1")
    assert not shown(kodi, "ready") and kodi.done == []


def test_a_stop_by_the_user_or_an_error_opens_no_page(kodi):
    kodi.call("next_ahead")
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
    kodi.call("next_ahead")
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
    kodi.call("next_ahead")
    ends(kodi)
    kodi.module("next_episode").play()
    assert kodi.done == [PAGE, 'PlayMedia("/shows/1-2.mkv",noresume)']


def test_the_show_opens_on_the_next_episode_under_the_cover(kodi, monkeypatch):
    kodi.call("next_ahead")
    ends(kodi)
    opened = []
    monkeypatch.setattr(kodi.module("area_library"), "open_page", lambda *where, **on: opened.append((*where, on, bool(shown(kodi, "ready")), "1133" in kodi.windows)))
    kodi.module("next_episode").open_show()
    assert opened == [("tvshow", "7", {"season": 1, "episode": 2}, True, False)] and not shown(kodi, "ready")


def test_a_show_that_cannot_be_read_leaves_no_cover(kodi, monkeypatch):
    def broken(*_, **__):
        raise KeyError("season")
    monkeypatch.setattr(kodi.module("area_library"), "open_page", broken)
    with pytest.raises(KeyError):
        kodi.module("next_episode").open_show()
    assert not shown(kodi, "ready")


SHOW, OF_AN_EPISODE = {"kind": "tvshow", "id": 7}, {"kind": "episode", "id": 13}
PILES = {"nothing": [], "the show": [SHOW], "an episode over the show": [SHOW, OF_AN_EPISODE], "another show": [{"kind": "tvshow", "id": 8}]}


@pytest.fixture
def library(kodi, monkeypatch):
    """The page of a show with S1 E1 seen: by itself it lands on S1 E2, the first unseen one."""
    area = kodi.module("area_library")
    monkeypatch.setattr(area.library_folders, "load", lambda: {})
    monkeypatch.setattr(area, "describe_title", lambda *_: None)
    monkeypatch.setattr(area, "describe_similar", lambda *_: None)
    kodi.episodes = [{**episode(1, 1), "playcount": 1}, episode(1, 2), episode(1, 3), episode(2, 1), episode(2, 2)]
    return area


def lies_below(kodi, pile, season="1"):
    if pile:
        kodi.windows.add("1141")
        kodi.properties |= {"lm.pages": json.dumps(pile), "lm.season": season, "lm.season.of": str(pile[0]["id"])}


@pytest.mark.parametrize("below", PILES)
@pytest.mark.parametrize("number, focus", [(1, "SetFocus(860,0,absolute)"), (2, "SetFocus(860,1,absolute)")])
def test_the_page_of_a_show_lands_on_the_asked_episode_whatever_lies_below(kodi, library, below, number, focus):
    lies_below(kodi, PILES[below])
    kodi.properties |= {"lm.next.show.ident": "7", "lm.next.season": "2", "lm.next.episode": str(number)}
    kodi.call("next_show")
    assert (kodi.getProperty("lm.season"), kodi.getProperty("lm.season.of"), kodi.done[-1]) == ("2", "7", focus)
    pile = [{key: page[key] for key in ("kind", "id")} for page in json.loads(kodi.getProperty("lm.pages"))]
    assert pile == (PILES[below] if below == "the show" else [*PILES[below], SHOW])


@pytest.mark.parametrize("below", PILES)
def test_a_season_opens_its_own_page_whatever_lies_below(kodi, library, below):
    lies_below(kodi, PILES[below])
    library.open_season(72)
    assert (kodi.getProperty("lm.season"), kodi.done[-1]) == ("2", "SetFocus(860,0,absolute)")


@pytest.mark.parametrize("below, season, row", [("nothing", "1", 1), ("an episode over the show", "2", 0), ("another show", "1", 1)])
def test_a_show_opened_without_a_season_keeps_the_one_last_left_on_a_page_below(kodi, library, below, season, row):
    lies_below(kodi, PILES[below], season="2")
    kodi.properties.setdefault("lm.season", "2")
    kodi.properties.setdefault("lm.season.of", "7")
    kodi.call("open", "tvshow", "7")
    assert (kodi.getProperty("lm.season"), kodi.done[-1]) == (season, f"SetFocus(860,{row},absolute)")


def test_a_show_opened_over_its_own_page_without_a_season_changes_nothing(kodi, library):
    lies_below(kodi, [SHOW], season="2")
    before = {**kodi.properties}
    kodi.call("open", "tvshow", "7")
    assert (kodi.properties, kodi.done) == (before, [])


def test_the_asked_episode_is_forgotten_with_its_call(kodi, library):
    library.open_page("tvshow", 7, season=1, episode=3)
    assert kodi.done[-1] == "SetFocus(860,2,absolute)"
    library.describe_again()
    assert kodi.done[-1] == "SetFocus(860,1,absolute)"


def test_an_asked_episode_that_is_not_shown_gives_way_to_the_next_unseen_one(kodi, library):
    kodi.episodes = [one for one in kodi.episodes if one["season"] == 1]
    library.open_page("tvshow", 7, season=2, episode=1)
    assert (kodi.getProperty("lm.season"), kodi.done[-1]) == ("1", "SetFocus(860,1,absolute)"), "S1 E1 has the number of S2 E1, not its season"


@pytest.mark.parametrize("page_open", [True, False])
def test_the_page_below_takes_no_focus_from_the_page_of_the_next_episode(kodi, monkeypatch, page_open):
    library = kodi.module("area_library")
    shows, lists = [], []
    monkeypatch.setattr(kodi.module("area_home"), "refresh", lists.append)
    monkeypatch.setattr(library, "show", lambda *_: shows.append(1))
    kodi.windows.add("1141")
    kodi.properties["lm.pages"] = json.dumps([{"kind": "tvshow", "id": 7}])
    if page_open:
        kodi.windows.add("1133")
    kodi.call("ended")
    assert lists == ["list"] and shows == ([] if page_open else [1])


# what the skin does without the helper

def window(built, canvas, name):
    """The window with its includes in place, as Kodi has it once it has read the skin."""
    includes = {node.get("name"): node for file in (built / canvas).glob("Includes*.xml") for node in ET.parse(file).getroot().findall("include") if node.find("definition") is not None}

    def filled(text, given):
        return re.sub(r"\$PARAM\[(\w+)\]", lambda found: given.get(found[1], ""), text or "")

    def resolved(node, given, nested):
        out = []
        for one in node:
            if one.tag == "nested":
                out += nested
            elif one.tag == "include" and one.get("content") in includes:
                body = includes[one.get("content")]
                own = {param.get("name"): param.text for param in body.findall("param")} | {param.get("name"): filled(param.text, given) for param in one.findall("param")}
                inside = resolved([child for child in one if child.tag != "param"], given, nested)
                out += resolved(body.find("definition"), own, inside)
            else:
                copy = ET.Element(one.tag, {name: filled(value, given) for name, value in one.attrib.items()})
                copy.text = filled(one.text, given)
                copy.extend(resolved(one, given, nested))
                out.append(copy)
        return out
    return resolved([ET.parse(built / canvas / name).getroot()], {}, [])[0]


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
    assert set(icons) == {"lexmedia/icons/PlayArrow.png", "lexmedia/icons/SetListAll.png"} and all((skin_built / "media" / icon).exists() for icon in icons)
    assert (skin_built / f"media/lexmedia/{canvas}/mask_still.png").exists()
    assert not re.search(r"\[\[|\{\{", ET.tostring(root, encoding="unicode"))


def test_every_back_key_and_the_right_button_go_to_the_show(skin_out):
    keys = ET.parse(skin_out / "lexmedia.xml").getroot().find("window1133")
    backs = {(key.tag, key.get("mod")) for key in keys.find("keyboard")}
    assert backs == {("browser_back", None), ("browser_back", "longpress"), ("escape", None), ("escape", "longpress"), ("backspace", None)}
    assert {key.text for section in keys for key in section} == {"SetFocus(9990)"} and keys.find("mouse/rightclick") is not None


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_the_buttons_of_the_page_grow_with_the_focus_as_the_one_of_the_show_page_does(skin_built, canvas):
    def grows(root, number):
        return [(node.get("id"), ET.tostring(node.find("animation"), encoding="unicode").replace(f"HasFocus({number})", "HasFocus()"))
                for node in root.iter("control") if node.find("animation") is not None and f"HasFocus({number})" in node.find("animation").get("condition", "")]
    page, show = window(skin_built, canvas, "Custom_1133_LexMediaNextEpisode.xml"), window(skin_built, canvas, "Custom_1141_LexMediaPage.xml")
    usual = [animation for _, animation in grows(show, 802)]
    assert len(usual) == 2 and 'effect="zoom"' in usual[0]
    for number in (1201, 1202):
        assert grows(page, number) == list(zip((str(number + 10), str(number)), usual))


def test_the_last_seconds_of_an_episode_call_the_helper_which_knows_what_follows(skin_built):
    ahead = built_timers(skin_built)["lm_next_ahead"]
    assert ahead.findtext("start") == ("Window.IsActive(fullscreenvideo) + !String.IsEmpty(VideoPlayer.TVShowTitle)"
                                       " + Integer.IsGreater(Player.TimeRemaining(secs),0) + Integer.IsLessOrEqual(Player.TimeRemaining(secs),15)")
    assert ahead.findtext("onstart") == "NotifyAll(script.lexmedia,next_ahead)"
    gone = ahead.find("onstop")
    assert (gone.get("condition"), gone.text) == ("Player.HasVideo", "ClearProperty(lm.next.ready,home)"), "at the end of the film the cover needs it"


def test_the_countdown_is_asked_for_only_in_an_episode(skin_built):
    near = built_timers(skin_built)["lm_near_end"]
    assert near.findtext("start").startswith("Window.IsActive(fullscreenvideo) + !String.IsEmpty(VideoPlayer.TVShowTitle) + Integer.IsGreater(Player.TimeRemaining(secs),0) + [")
    assert near.findtext("onstart") == "NotifyAll(script.lexmedia,near_end)"


def test_the_page_goes_when_a_film_has_the_screen(skin_built):
    gone = built_timers(skin_built)["lm_next_gone"]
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
