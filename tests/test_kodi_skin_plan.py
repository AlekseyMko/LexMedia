"""Acceptance of the pieces of kodi-skin/PLAN.md. They fail until their piece is built, so they run only on demand:

PIECE=S1 uv run pytest tests/test_kodi_skin_plan.py -q        (PIECE=all for every one)

A builder may not edit this file. When a piece is accepted the lead takes its name out of OPEN, and its tests join the suite.
"""
import importlib
import json
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "kodi-skin"
LIB = ROOT / "script/resources/lib/lexmedia"
sys.path[:0] = [str(ROOT), str(LIB.parent)]
OPEN = set()


def piece(name):
    return pytest.mark.skipif(name in OPEN and os.environ.get("PIECE") not in (name, "all"), reason=f"piece {name} of PLAN.md is not built")


def module(name):
    return importlib.import_module(f"lexmedia.{name}")


def entry(name):
    from builder.areas import settings
    return settings.entries()[name]


def kept(setting, /, **wanted):
    found = entry(setting)
    assert {key: found.get(key) for key in wanted} == wanted


def commands():
    return "".join(file.read_text().split("COMMANDS = ")[1] for file in LIB.glob("area_*.py") if "COMMANDS = " in file.read_text())


@piece("S1")
def test_s1_settings_are_there():
    kept("require_profile_selection_on_open", how="skin", kind="bool", name="ask_profile")
    kept("live_tv_default_favorites", how="skin", kind="bool", name="radio_favourites")
    kept("show_server_name_on_hubs", how="skin", kind="bool", name="hub_server")


@piece("S1")
def test_s1_what_the_start_does():
    at_start = module("startup").at_start
    assert at_start(ask_profile=False) == []
    assert at_start(ask_profile=True) == ["ActivateWindow(loginscreen)"]


@piece("S1")
def test_s1_radio_opens_on_the_favourites_only_when_there_are_some():
    address = module("startup").channels_window
    groups = [{"label": "All channels", "file": "pvr://channels/radio/All%20channels@-1/"}, {"label": "Favourites", "file": "pvr://channels/radio/Favourites@7/"}]
    assert address("RadioChannels", groups, False) == "ActivateWindow(RadioChannels)"
    assert address("RadioChannels", groups, True) == 'ActivateWindow(RadioChannels,"pvr://channels/radio/Favourites@7/",return)'
    assert address("RadioChannels", groups[:1], True) == "ActivateWindow(RadioChannels)"
    assert address("RadioChannels", [{"label": "Избранное", "file": "pvr://channels/radio/x@7/"}], True).endswith('x@7/",return)')


@piece("S1")
def test_s1_the_channel_groups_come_from_kodis_folder_names():
    groups = module("startup").channel_groups("pvr://channels/tv/", ["Alle%20Sender@-1", "Favorites@1"])
    assert groups == [{"label": "Alle Sender", "file": "pvr://channels/tv/Alle%20Sender@-1/"}, {"label": "Favorites", "file": "pvr://channels/tv/Favorites@1/"}]
    assert module("startup").channels_window("TVChannels", groups, True) == 'ActivateWindow(TVChannels,"pvr://channels/tv/Favorites@1/",return)'


@piece("S1")
def test_s1_tv_opens_on_the_favourites_like_the_radio():
    address = module("startup").channels_window
    groups = [{"label": "All channels", "file": "pvr://channels/tv/All%20channels@-1/"}, {"label": "Favorites", "file": "pvr://channels/tv/Favorites@3/"}]
    assert address("TVChannels", groups, False) == "ActivateWindow(TVChannels)"
    assert address("TVChannels", groups, True) == 'ActivateWindow(TVChannels,"pvr://channels/tv/Favorites@3/",return)'


@piece("S2")
def test_s2_the_keymap_follows_the_choices():
    keymap = module("shortcuts").keymap
    assert keymap(arrows="", click=False, bound={}, menu=False) == ""
    plain = keymap(arrows="volume", click=False, bound={}, menu=False)
    assert "<FullscreenVideo>" in plain and "<up>VolumeUp</up>" in plain and "<down>VolumeDown</down>" in plain and "<leftclick>" not in plain
    assert "<leftclick>PlayPause</leftclick>" in keymap(arrows="", click=True, bound={}, menu=False)
    bound = keymap(arrows="", click=False, bound={"mute_toggle": 0xF04D, "seek_forward": 0x2F083}, menu=False)
    assert '<key id="61517">Mute</key>' in bound and '<key id="192643">StepForward</key>' in bound


@piece("S2")
def test_s2_ok_opens_the_panel_and_up_and_down_jump_to_chapters_when_chosen():
    keymap = module("shortcuts").keymap
    menu = keymap(arrows="", click=False, bound={}, menu=True)
    assert "<return>OSD</return>" in menu and "<enter>OSD</enter>" in menu and "longpress" not in menu and "<up>" not in menu
    chapters = keymap(arrows="chapters", click=False, bound={}, menu=False)
    assert "<up>ChapterOrBigStepForward</up>" in chapters and "<down>ChapterOrBigStepBack</down>" in chapters
    assert "Volume" not in chapters and "<return>" not in chapters


@piece("S2")
def test_s2_keys_have_names_and_some_are_not_given_away():
    shortcuts = module("shortcuts")
    assert [shortcuts.name_of(code) for code in (0xF04D, 0x1F041, 0x3F041, 0xF090, 0xF020)] == ["M", "Ctrl + A", "Ctrl + Shift + A", "F1", "Space"]
    assert shortcuts.refused(0xF00D) and shortcuts.refused(0xF01B) and shortcuts.refused(0xF080) and shortcuts.refused(0xF0B0) and not shortcuts.refused(0xF04D)


@piece("S2")
def test_s2_settings_are_there():
    kept("video_player_navigation", how="skin", kind="choice", name="player_arrows", page="player_buttons", keymap=True,
         values={"MENU": "", "VOLUME": "volume", "CHAPTERS": "chapters"})
    kept("click_video_toggles_playback", how="skin", kind="bool", name="click_pauses")
    assert all(f'"{name}": ' in commands() for name in ("rebind", "keys_changed"))


@piece("S2")
def test_s2_the_player_buttons_page_and_the_key_list_follow_the_choices():
    from builder.areas import settings
    rows = {row["id"]: row for row in settings.page_rows("player_buttons")}
    assert list(rows) == ["own_keys", "video_player_navigation", "ok_menu"]
    assert (rows["own_keys"]["state"], rows["own_keys"]["click"]) == ("Skin.HasSetting(own_keys)", "Skin.ToggleSetting(own_keys)")
    # with Kodi's keys the usual choice would say what is not so, but a choice made before still works and can be taken back
    assert rows["video_player_navigation"]["enabled"] == "Skin.HasSetting(own_keys) | !String.IsEmpty(Skin.String(player_arrows))"
    assert rows["ok_menu"]["enabled"] == "Skin.HasSetting(own_keys) | Skin.HasSetting(ok_menu)"
    assert rows["video_player_navigation"]["shape"] == "choice" and rows["ok_menu"]["click"] == "LexMedia(keys_changed,ok_menu)"
    hub = {row["id"]: row for row in settings.page_rows("hub")}
    assert hub["player_buttons"]["opens"] == "player_buttons" and "video_player_navigation" not in hub
    assert '<value condition="Skin.HasSetting(ok_menu)">Space</value>' in settings.value_variables()
    keys = {row["id"]: row for row in settings.page_rows("keyboard_shortcuts")}
    assert keys["key_chapter_next"]["visible"] == keys["key_chapter_previous"]["visible"] == "String.IsEqual(Skin.String(player_arrows),chapters)"


SIX = ("background", "surface", "outline", "text", "textMuted", "accent")
DERIVED = ("onAccent", "surfaceHigh", "surfaceHighest", "tonalRest", "textFaint", "fieldBorder", "accentRest", "primaryRest", "focusFill", "onFocusFill")


@piece("S3")
@pytest.mark.parametrize("theme", ("oled", "dark", "light", "ember", "glacier", "forest", "plum", "paper"))
def test_s3_six_colours_give_the_whole_palette(theme):
    given = json.loads((ROOT / "reference/tokens.json").read_text())["themes"]["palettes"][theme]
    made = module("palette").whole({name: given[name] for name in SIX})
    assert {name: made[name] for name in DERIVED} == {name: given[name] for name in DERIVED}


@piece("S3")
def test_s3_hex_contrast_and_the_file():
    palette = module("palette")
    assert palette.colour("#15171c") == "FF15171C" and palette.colour("801f1f1f") == "801F1F1F" and palette.colour("blue") is None and palette.colour("") is None
    assert round(palette.contrast("FFFFFFFF", "FF000000"), 1) == 21.0
    text = palette.file({"lm_text": "FF000000", "white": "FF000000", "red": "FFFF0000"}, {"background": "FF000001", "surface": "FF000002", "outline": "1F000003", "text": "FF00FF04",
                                                                                      "textMuted": "B3000005", "accent": "FF000006"}, {"white": "text"})
    assert '<color name="lm_text">FF00FF04</color>' in text and '<color name="white">FF00FF04</color>' in text and '<color name="red">FFFF0000</color>' in text
    assert text.startswith("<colors>") and "lm_primaryRest" in text


@piece("S3")
def test_s3_the_system_theme():
    assert [module("palette").system(word) for word in ("1", "2", "0", "", "(<<uint32 2>>,)")] == ["dark", "light", "dark", "dark", "light"]


@piece("S3")
def test_s3_the_page_offers_both():
    from builder.areas import settings
    assert "theme_system" in {row["id"] for row in settings.page_rows("theme")}
    assert "theme_custom" in {row["id"] for row in settings.page_rows("appearance")}


@piece("S4")
def test_s4_order_of_the_libraries():
    order = module("order")
    assert order.read("") == ["movies", "music", "radio", "series"] and order.read("4213") == ["radio", "series", "movies", "music"]
    assert order.read("44") == order.read("") and order.read("1234x") == order.read("")


@piece("S4")
def test_s4_chips_exist_for_every_order(skin_built):
    text = (skin_built /"uhd/Includes_LexMedia_Home.xml").read_text()
    assert len(set(re.findall(r'<include name="LM_Chips_[01]_(\d{4})">', text))) == 24


@piece("S5")
def test_s5_settings_are_there():
    kept("rewind_on_resume", how="skin", kind="number", name="resume_rewind", min=0, max=10)
    kept("sleep_timer_duration", how="skin", kind="number", name="sleep_minutes", min=5, max=240, default=30)
    kept("shuffle_starts_from_beginning", how="skin", kind="bool", name="shuffle_from_start")
    kept("intro_pattern", how="skin", kind="text", name="intro_pattern")
    kept("credits_pattern", how="skin", kind="text", name="credits_pattern")
    kept("resume_music_on_launch", how="skin", kind="bool", name="resume_music")
    kept("match_content_resolution", how="kodi", kind="bool", setting="videoscreen.whitelist")


@piece("S5")
def test_s5_rewind_and_the_sleep_choices():
    playback = module("playback")
    assert playback.rewound(1200, 7) == 1193 and playback.rewound(5, 7) is None and playback.rewound(1200, 0) is None
    assert playback.sleep_choices(30) == [5, 10, 15, 30, 45, 60] and playback.sleep_choices(25) == [5, 10, 15, 25, 30, 45, 60]


@piece("S5")
def test_s5_the_music_session():
    playback = module("playback")
    files = [f"/fixtures/Music/{n}.mp3" for n in range(3)]
    kept_text = playback.session(files, 1, 63)
    assert playback.restored(kept_text) == (files, 1, 63)
    assert playback.restored("") is None and playback.restored("{") is None and playback.restored(playback.session([], 0, 0)) is None


@piece("S7")
def test_s7_the_keys_can_be_reset():
    from builder.areas import settings
    assert "keys_reset" in settings.surface_xml("xml")


WINDOWS = {  # piece: {window: ids Kodi's code looks for}
    "D2": {"DialogExtendedProgressBar": {30, 31, 32}, "DialogAddonSettings": {2, 3, 5, 6, 10, 20, 28, 29, 30}, "SettingsCategory": {2, 3, 5, 6, 10, 20}},
    "D3": {"DialogSubtitles": {100, 110, 120, 130, 140, 150, 160}, "DialogPlayerProcessInfo": set(), "DialogFullScreenInfo": set(),
           "DialogAddonInfo": {6, 7, 8, 9, 10, 12, 13, 14, 50}},
    "D4": {"FileBrowser": {411, 412, 413, 414, 415, 416, 450, 451}, "DialogMediaSource": {2, 10, 11, 12, 13, 14, 18, 19, 20}, "FileManager": {12, 13, 20, 21, 101, 102}},
    "D5": {"DialogMusicInfo": {6, 7, 8, 10, 12, 50}, "DialogPVRInfo": {4, 5, 6, 7, 8, 9, 10, 11}, "DialogPVRChannelsOSD": {11}},
    "D6": {"DialogPVRChannelManager": {4, 5, 6, 7, 8, 9, 12, 13, 14, 20, 30, 31, 34, 35}, "DialogPVRGroupManager": {11, 12, 13, 20, 21, 22, 25, 26, 27, 28, 29, 34, 35}},
    "D7": {"LoginScreen": {2, 3, 52}, "SettingsProfile": {2, 4, 5}, "SettingsSystemInfo": {*range(2, 14), *range(94, 101)}, "EventLog": set()},
    "D8": {"AddonBrowser": {5, 7, 8, 9}, "SmartPlaylistEditor": {2, 10, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24}, "SmartPlaylistRule": {15, 16, 17, 18, 19, 20}},
}


@pytest.mark.parametrize("name, window, ids", [pytest.param(name, window, ids, marks=piece(name), id=f"{name}-{window}") for name, group in WINDOWS.items() for window, ids in group.items()])
def test_windows_are_ours_and_keep_what_kodi_looks_for(skin_built, name, window, ids):
    assert (ROOT / f"src/areas/dialogs/windows/{window}.xml").exists(), "still the stock window"
    from builder import check
    target = skin_built
    for canvas in ("uhd", "xml"):
        text = (target / canvas / f"{window}.xml").read_text()
        found = {int(number) for number in re.findall(r'<control[^>]* id="(\d+)"', text) + re.findall(r'<param name="id">(\d+)</param>', text)}
        assert ids <= found, (canvas, sorted(ids - found))
        assert "font13" not in text and "button_focus" not in text
    assert check.faults(target) == []


@piece("P1")
def test_p1_the_power_button(skin_built):
    built = [p.read_text() for p in (skin_built / "uhd").glob("*.xml")]
    menu = next(text for text in built if 'id="9010"' in text)
    at = menu.index('id="9010"')
    part = menu[at - 2500:at + 1500]
    assert "icons/Power.png" in part and "FF4527A0" not in part and "icons/Person.png" not in part


@piece("P7b")
def test_p7b_the_sleep_timer_pauses():
    music = module("music")
    alarm = music.sleep_alarm(30)
    assert "sleep_end" in alarm and "Stop" not in alarm and "30:00" in alarm


@piece("E1")
def test_e1_metadata_editor_basic_info():
    edit, menu = module("edit"), module("menu")
    assert dict(edit.sections("movie"))["basic"] == ["title", "titleSort", "originalTitle", "originallyAvailableAt", "contentRating", "studio", "tagline", "summary"]
    assert dict(edit.sections("tvshow"))["basic"] == ["title", "titleSort", "originalTitle", "originallyAvailableAt", "contentRating", "studio", "summary"]
    assert dict(edit.sections("episode"))["basic"] == ["title", "originallyAvailableAt", "summary"]
    assert dict(edit.sections("season"))["basic"] == ["title"]
    item = {"title": "Alien", "sorttitle": "", "originaltitle": "Alien", "premiered": "1979-05-25", "mpaa": "R", "studio": ["Brandywine", "20th Century Fox"], "tagline": "", "plot": "In space"}
    values = edit.values(item, "movie")
    assert values["studio"] == "Brandywine, 20th Century Fox" and values["titleSort"] == "" and edit.shown(values["titleSort"]) is None
    assert edit.save_call("movie", 7, values, dict(values, title="Alien (1979)", studio="Brandywine")) == ("VideoLibrary.SetMovieDetails", {"movieid": 7, "title": "Alien (1979)", "studio": ["Brandywine"]})
    assert edit.save_call("movie", 7, values, dict(values)) is None
    assert edit.save_call("episode", 3, {"originallyAvailableAt": ""}, {"originallyAvailableAt": "2020-03-05"}) == ("VideoLibrary.SetEpisodeDetails", {"episodeid": 3, "firstaired": "2020-03-05"})
    assert edit.dialog_date("1979-05-25") == "25/05/1979" and edit.dialog_date("") == ""
    assert edit.stored_date(" 5/ 3/2020") == "2020-03-05" and edit.stored_date("") is None
    assert menu.entries({}, "season") == ["watched", "rate", "shuffle", "addto", "edit"]
    assert menu.TEXT["en"]["edit"] == "Edit details"


@piece("E2")
def test_e2_tags_and_quick_tag():
    edit, tags, menu = module("edit"), module("tags"), module("menu")
    assert dict(edit.sections("movie"))["tags"] == ["genre", "director", "writer", "country", "collection", "label"]
    assert dict(edit.sections("tvshow"))["tags"] == ["genre", "label"]
    assert dict(edit.sections("episode"))["tags"] == ["director", "writer"]
    assert "tags" not in dict(edit.sections("season"))
    values = edit.values({"title": "A", "tag": ["kids"], "genre": ["Drama"], "set": ""}, "movie")
    assert values["label"] == ["kids"] and values["collection"] == "" and values["director"] == []
    assert edit.save_call("movie", 7, values, dict(values, label=["kids", "Lab"], collection="Alien")) == ("VideoLibrary.SetMovieDetails", {"movieid": 7, "tag": ["kids", "Lab"], "set": "Alien"})
    assert edit.save_call("movie", 7, values, dict(values, label=[" kids "])) is None
    assert tags.added(["Kids"], " kids ") is None and tags.added(["Kids"], " war ") == ["Kids", "war"] and tags.added([], "  ") is None
    assert tags.removed(["a", "b"], 0) == ["b"]
    assert tags.merged(["new", "Kids"], ["drama", "kids", "Drama"], ["kids"]) == ["new", "drama"]
    assert tags.visible([str(n) for n in range(30)], ["0"]) == [str(n) for n in range(1, 13)]
    assert tags.recent({"label": ["a", "b"]}, "label", ["B", "c"]) == {"label": ["B", "c", "a"]}
    assert len(tags.recent({}, "genre", [str(n) for n in range(30)])["genre"]) == 20
    assert tags.same(["a", "b"], [" b", "a", ""]) and not tags.same(["a"], ["a", "c"])
    assert menu.entries({}, "movie")[-4:] == ["edit", "quicktag", "match", "delete"]
    assert menu.entries({}, "tvshow")[-3:] == ["edit", "quicktag", "match"]


@piece("E3")
def test_e3_artwork_picker():
    edit, art = module("edit"), module("artwork")
    assert dict(edit.sections("movie"))["artwork"] == ["poster", "background", "logo"]
    assert dict(edit.sections("episode"))["artwork"] == ["poster", "background"]
    assert dict(edit.sections("season"))["artwork"] == ["poster"]
    assert [name for name, _ in edit.sections("movie")] == ["basic", "tags", "artwork"]
    assert art.art_type("poster", "episode") == "thumb" and art.art_type("background", "movie") == "fanart" and art.art_type("logo", "tvshow") == "clearlogo"
    assert art.grid("poster", "movie") == (3, 2 / 3) and art.grid("poster", "episode") == (2, 16 / 9) and art.grid("logo", "movie") == (2, 2.5)
    assert art.preview("poster", "movie") == (40, 60, False) and art.preview("logo", "movie") == (80, 32, True)
    assert art.unwrapped("image://http%3a%2f%2fx%2fp.jpg/") == "http://x/p.jpg" and art.unwrapped("/a/b.jpg") == "/a/b.jpg"
    found = [{"url": "a", "previewurl": "image://a/"}, {"url": "b"}]
    assert art.tiles(found, "b") == [{"thumb": "image://a/", "url": "a", "selected": ""}, {"thumb": "b", "url": "b", "selected": "1"}]
    assert len(art.tiles([{"url": str(n)} for n in range(50)], "")) == 40
    assert art.set_call("season", 4, "poster", " http://x/p.jpg ") == ("VideoLibrary.SetSeasonDetails", {"seasonid": 4, "art": {"poster": "http://x/p.jpg"}})
    assert art.set_call("movie", 1, "fanart", "  ") is None
