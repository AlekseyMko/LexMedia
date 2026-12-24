"""The values of the settings pages and of Kodi, without the build tools, so that these tests also run on Python 3.8."""
import json
import sys
from pathlib import Path
from unittest.mock import Mock, call, patch

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
sys.path.insert(0, str(LIB))

from lexmedia import panel, settingmap  # noqa: E402

ENTRIES = json.loads((LIB / "lexmedia/settings_map.json").read_text(encoding="utf-8"))["entries"]


def entry(name):
    return ENTRIES[name]


USUAL_STEPS = "-600,-300,-180,-60,-30,-10,10,30,60,180,300,600"


@pytest.mark.parametrize("size, given, before, after", [
    ("small", "15", USUAL_STEPS, "-600,-300,-180,-60,-30,-15,15,30,60,180,300,600"),
    ("large", "45", USUAL_STEPS, "-600,-300,-180,-60,-45,-10,10,45,60,180,300,600"),
    ("large", "90", USUAL_STEPS, "-600,-300,-180,-90,-10,10,90,180,300,600"),  # 60 would be the second step otherwise
    ("small", "30", USUAL_STEPS, "-600,-300,-180,-60,-30,30,60,180,300,600"),
    ("small", "60", "-30,-10,10,30", "-60,60"),
    ("large", "10", USUAL_STEPS, USUAL_STEPS),  # no longer than the short one
    ("large", "45", "-10,10", "-45,-10,10,45"),
    ("small", "15", "-60,60", "-60,-15,15,60"),  # the one step was the long jump too, and that stays
    ("large", "10", "-20,-7,30,60", "-20,-7,30,60"),  # no longer than the short one that is shown
    ("small", "15", "-20,-7,30,60", "-20,-15,15,60")])  # somebody goes back in other steps than forward
def test_a_jump_changes_its_own_step_and_keeps_the_others(size, given, before, after):
    """Kodi takes the next step with every further press, and its own page of settings offers all of them."""
    assert settingmap.writes(entry(f"seek_time_{size}"), given, {"videoplayer.seeksteps": before}) == {"videoplayer.seeksteps": after}


@pytest.mark.parametrize("steps, small, large", [(USUAL_STEPS, "10", "30"), ("-60,60", "60", "60"), ("-20,-7,30,60", "30", "60"), ("-20,-7", "7", "20"), ("", "", "")])
def test_the_jumps_are_the_first_two_steps_forward(steps, small, large):
    assert [settingmap.to_original(entry(f"seek_time_{size}"), steps) for size in ("small", "large")] == [small, large]


def test_style_bits_are_one_setting_for_bold_and_italic():
    assert settingmap.to_original(entry("subtitle_bold"), "3") == "1"
    assert settingmap.to_original(entry("subtitle_italic"), "1") == ""
    assert settingmap.writes(entry("subtitle_italic"), "1", {"subtitles.style": "1"}) == {"subtitles.style": "3"}
    assert settingmap.writes(entry("subtitle_bold"), "", {"subtitles.style": "3"}) == {"subtitles.style": "2"}


def test_background_opacity_turns_the_box_on_and_off():
    assert settingmap.writes(entry("subtitle_background_opacity"), "60", {}) == {"subtitles.bgopacity": "60", "subtitles.backgroundtype": "2"}
    assert settingmap.writes(entry("subtitle_background_opacity"), "0", {}) == {"subtitles.bgopacity": "0", "subtitles.backgroundtype": "0"}


@pytest.mark.parametrize("name, kodi, given", [
    ("subtitle_position", "4.95", "90"), ("subtitle_position", "0", "100"), ("subtitle_border_size", "25", "3"),
    ("display_switch_delay", "10", "1"), ("display_switch_delay", "0", "0"), ("display_switch_delay", "4", "1"), ("display_switch_delay", "70", "7"), ("audio_channel_limit", "8", "SURROUND_51"), ("auto_play_next_episode", "1,2", "1"),
    ("auto_play_next_episode", "", ""), ("match_refresh_rate", "0", ""), ("match_refresh_rate", "2", "1"),
    ("subtitle_use_margins", "2", "1"), ("subtitle_use_margins", "1", ""), ("startup_section", "10025", "LIBRARIES"), ("startup_section", "10700", "LIVE_TV"),
    ("language", "resource.language.ru_ru", "ru"), ("sub_ass_override", "3", "FORCE")])
def test_kodi_values_become_the_original_ones(name, kodi, given):
    assert settingmap.to_original(entry(name), kodi) == given


@pytest.mark.parametrize("name, given, written", [
    ("subtitle_position", "100", {"subtitles.marginvertical": "0"}), ("subtitle_border_size", "5", {"subtitles.bordersize": "42"}),
    ("display_switch_delay", "2", {"videoscreen.delayrefreshchange": "20"}), ("audio_passthrough", "1", {"audiooutput.passthrough": "true"}),
    ("audio_passthrough", "", {"audiooutput.passthrough": "false"}), ("subtitle_use_margins", "", {"subtitles.align": "1"}),
    ("auto_play_next_episode", "1", {"videoplayer.autoplaynextitem": "1,2"}), ("match_refresh_rate", "", {"videoplayer.adjustrefreshrate": "0"}),
    ("audio_channel_limit", "STEREO", {"audiooutput.channels": "1"}), ("startup_section", "LIVE_TV", {"lookandfeel.startupwindow": "10700"})])
def test_original_values_become_kodis(name, given, written):
    assert settingmap.writes(entry(name), given, {}) == written


def test_the_value_of_a_number_is_kept_in_its_range():
    assert settingmap.writes(entry("subtitle_font_size"), "500", {}) == {"subtitles.fontsize": "74"}
    assert settingmap.writes(entry("display_switch_delay"), "99", {}) == {"videoscreen.delayrefreshchange": "200"}


CHOICES = json.loads((LIB.parent / "i18n/choices.json").read_text(encoding="utf-8"))["entries"]


def ask(monkeypatch, typed):
    """number("auto_skip_delay") with these answers of the number pad: what the pad showed in grey, what was written, what was told."""
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings
        properties, grey, answers = {}, [], iter(typed)
        home = Mock(setProperty=properties.__setitem__, clearProperty=properties.pop)

        def numeric(kind, title, default=""):
            assert (kind, default) == (0, ""), "nothing to delete before a number is typed"
            grey.append(properties["lm.number"])
            return next(answers)

        dialog = Mock(numeric=numeric)
        monkeypatch.setattr(area_settings, "entries", lambda: {name: {**one, **CHOICES[name]} for name, one in ENTRIES.items()})
        monkeypatch.setattr(area_settings, "skin_string", lambda name: "7")
        monkeypatch.setattr(area_settings.kodi, "home", lambda: home)
        monkeypatch.setattr(area_settings.kodi, "spoken", lambda: "en")
        monkeypatch.setattr(area_settings.kodi, "xbmcgui", Mock(Dialog=lambda: dialog))
        monkeypatch.setattr(area_settings, "xbmcgui", Mock(Dialog=lambda: dialog))
        written = []
        monkeypatch.setattr(area_settings, "mirror", lambda name, value: written.append((name, value)))
        area_settings.number("auto_skip_delay")
    assert properties == {}
    return grey, written, dialog.ok.call_count


@pytest.mark.parametrize("typed, grey, written, told", [
    (["12"], ["7"], [("skip_delay", "12")], 0), ([""], ["7"], [], 0), (["99", "9"], ["7", "7"], [("skip_delay", "9")], 1), (["99", ""], ["7", "7"], [], 1)])
def test_the_number_pad_starts_empty_with_the_old_number_in_grey(monkeypatch, typed, grey, written, told):
    assert ask(monkeypatch, typed) == (grey, written, told)


@pytest.mark.parametrize("given, shown", [({}, "0"), ({"value": 80}, "80"), ({"value": 0}, "0")])
def test_the_background_is_off_while_kodi_hides_its_opacity(monkeypatch, given, shown):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings

        written = {}
        monkeypatch.setattr(area_settings, "entries", lambda: {name: ENTRIES[name] for name in ("subtitle_background_opacity", "subtitle_font_size")})
        monkeypatch.setattr(area_settings.kodi, "call", lambda method, params: given if params["setting"] == "subtitles.bgopacity" else {})
        monkeypatch.setattr(area_settings.kodi, "home", Mock())
        monkeypatch.setattr(area_settings, "mirror", written.__setitem__)
        for name in ("sync_theme", "custom_sync", "library_folders", "kodi_pages", "xbmc"):
            monkeypatch.setattr(area_settings, name, Mock())
        area_settings.sync()
    assert written == {"k_subtitle_background_opacity": shown}


@pytest.mark.parametrize("name, given, accepts, steps, shown", [
    ("seek_time_large", "90", True, [-600, -90, -10, 10, 90, 600], ("10", "90")), ("seek_time_small", "60", True, [-600, -60, 60, 600], ("60", "600")),
    ("seek_time_large", "10", True, [-600, -30, -10, 10, 30, 600], ("10", "30")), ("seek_time_small", "15", False, [-600, -30, -10, 10, 30, 600], ("10", "30"))])
def test_both_jumps_show_what_kodi_holds_after_the_change(monkeypatch, name, given, accepts, steps, shown):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings

        held, mirrored = {"videoplayer.seeksteps": [-600, -30, -10, 10, 30, 600]}, {}

        def call(method, params):
            if method == "Settings.SetSettingValue" and accepts:
                assert all(isinstance(step, int) for step in params["value"]), "Kodi refuses a step that is text"
                held[params["setting"]] = params["value"]
            return {"value": held[params["setting"]]}

        monkeypatch.setattr(area_settings, "entries", lambda: ENTRIES)
        monkeypatch.setattr(area_settings.kodi, "call", call)
        monkeypatch.setattr(area_settings, "mirror", mirrored.__setitem__)
        area_settings.apply(entry(name), given)
    assert held == {"videoplayer.seeksteps": steps}
    assert mirrored == {"k_seek_time_small": shown[0], "k_seek_time_large": shown[1]}


OFFERED = ["0192001080060.00000pstd", "0192001080050.00000pstd", "0384002160023.97602pstd"]
OWN = [OFFERED[2], OFFERED[0]]


class Settings:
    """Kodi's settings: it neither changes nor tells one that it hides, but for a condition that asks whether one is on."""

    def __init__(self, monkeypatch, area_settings, held, hidden=(), frozen=(), strings=()):
        self.held, self.hidden, self.frozen, self.strings = held, set(hidden), set(frozen), dict(strings)
        monkeypatch.setattr(area_settings, "entries", lambda: ENTRIES)
        monkeypatch.setattr(area_settings, "mirror", self.strings.__setitem__)
        monkeypatch.setattr(area_settings, "skin_string", lambda name: self.strings.get(name, ""))
        monkeypatch.setattr(area_settings.kodi, "call", self.call)
        monkeypatch.setattr(area_settings, "xbmc", Mock(getCondVisibility=lambda condition: self.held.get(condition[len("System.GetBool("):-1]) is True))

    def call(self, method, params):
        if method == "Settings.GetSettings":
            return {"settings": [{"id": "videoscreen.whitelist", "definition": {"options": [{"value": value} for value in OFFERED]}}]}
        setting = params["setting"]
        if setting in self.hidden or setting not in self.held:
            return {}
        if method == "Settings.SetSettingValue":
            if setting in self.frozen:
                return False
            self.held[setting] = params["value"]
            return True
        return {"value": self.held[setting]}


@pytest.fixture
def area_settings():
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings
        yield area_settings


@pytest.mark.parametrize("refuses", ["hidden", "frozen"])
@pytest.mark.parametrize("name, value", [("audio_passthrough", False), ("hardware_decoding", False), ("audio_passthrough", True)])
def test_a_switch_that_kodi_refuses_shows_what_kodi_holds(monkeypatch, area_settings, name, value, refuses):
    """Also one that shows the wrong state already."""
    setting = entry(name)["setting"]
    for before in ("", "1"):
        kodi = Settings(monkeypatch, area_settings, {setting: value}, **{refuses: [setting]}, strings={f"k_{name}": before})
        area_settings.toggle(name)
        assert kodi.held == {setting: value} and kodi.strings[f"k_{name}"] == ("1" if value else "")


@pytest.mark.parametrize("name, given, held, shown", [
    ("match_refresh_rate", "1", 0, ""), ("match_content_resolution", "1", [], ""), ("auto_play_next_episode", "", [1, 2], "1"), ("subtitle_bold", "1", 2, ""),
    ("subtitle_use_margins", "1", "1", ""), ("audio_channel_limit", "STEREO", 10, "ORIGINAL"), ("startup_section", "LIVE_TV", "10000", "DISCOVER"),
    ("subtitle_font_size", "60", 38, "38"), ("subtitle_text_color", "FF000000", "FFFFFFFF", "FFFFFFFF")])
def test_every_kind_of_setting_shows_what_kodi_holds_after_a_refusal(monkeypatch, area_settings, name, given, held, shown):
    setting = entry(name)["setting"]
    kodi = Settings(monkeypatch, area_settings, {setting: held}, frozen=[setting])
    area_settings.apply(entry(name), given)
    assert kodi.held == {setting: held} and kodi.strings[f"k_{name}"] == shown


def test_a_value_that_kodi_hides_and_does_not_tell_stays_as_it_was_shown(monkeypatch, area_settings):
    kodi = Settings(monkeypatch, area_settings, {"subtitles.bgcolorpick": "FF000000"}, hidden=["subtitles.bgcolorpick"], strings={"k_subtitle_background_color": "FF000000"})
    area_settings.apply(entry("subtitle_background_color"), "FFABCDEF")
    assert kodi.strings["k_subtitle_background_color"] == "FF000000"


@pytest.mark.parametrize("name, held, off, on", [
    ("audio_passthrough", False, False, True), ("match_refresh_rate", 0, 0, 1), ("auto_play_next_episode", [], [], [1, 2]), ("subtitle_bold", 2, 2, 3),
    ("match_content_resolution", [], [], OFFERED)])
def test_a_switch_that_kodi_takes_goes_on_and_off(monkeypatch, area_settings, name, held, off, on):
    setting = entry(name)["setting"]
    kodi = Settings(monkeypatch, area_settings, {setting: held})
    area_settings.toggle(name)
    assert kodi.held == {setting: on} and kodi.strings[f"k_{name}"] == "1"
    area_settings.toggle(name)
    assert kodi.held == {setting: off} and kodi.strings[f"k_{name}"] == ""


def test_the_start_corrects_a_switch_that_shows_the_wrong_state(monkeypatch, area_settings):
    kodi = Settings(monkeypatch, area_settings, {"audiooutput.passthrough": False, "videoscreen.whitelist": []}, hidden=["audiooutput.passthrough"],
                    strings={"k_audio_passthrough": "1", "k_match_content_resolution": "1", "k_subtitle_border_size": "3"})
    for name in ("sync_theme", "custom_sync", "library_folders", "kodi_pages"):
        monkeypatch.setattr(area_settings, name, Mock())
    monkeypatch.setattr(area_settings.kodi, "home", Mock())
    area_settings.sync()
    assert (kodi.strings["k_audio_passthrough"], kodi.strings["k_match_content_resolution"], kodi.strings["k_subtitle_border_size"]) == ("", "", "3")


@pytest.mark.parametrize("name, before, off, after, offered", [
    ("match_content_resolution", OWN, [], OWN, OFFERED),  # the list somebody has picked in Kodi
    ("match_content_resolution", OWN, [], OWN[1:], OFFERED[:2]),  # another television since
    ("match_content_resolution", OWN[:1], [], OFFERED[:2], OFFERED[:2]),  # and one that has none of them
    ("match_content_resolution", [], [], OFFERED, OFFERED),
    ("match_content_resolution", OFFERED[1::-1], [], OFFERED, [OFFERED[:2], OFFERED]),  # all of an older television, now a better one
    ("match_refresh_rate", 2, 0, 2, []), ("match_refresh_rate", 1, 0, 1, []), ("match_refresh_rate", 0, 0, 1, [])])
def test_a_switch_turned_off_and_on_gives_back_what_kodi_had(monkeypatch, name, before, off, after, offered):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings

        setting = entry(name)["setting"]
        held, strings = {setting: before}, {}
        lists = list(offered) if offered and isinstance(offered[0], list) else [offered] * 2

        def call(method, params):
            if method == "Settings.GetSettings":
                return {"settings": [{"id": setting, "definition": {"options": [{"value": value} for value in lists[0 if held[setting] == before else 1]]}}]}
            if method == "Settings.SetSettingValue":
                held[params["setting"]] = params["value"]
            return {"value": held[params["setting"]]}

        monkeypatch.setattr(area_settings.kodi, "call", call)
        monkeypatch.setattr(area_settings, "mirror", strings.__setitem__)
        monkeypatch.setattr(area_settings, "skin_string", lambda name: strings.get(name, ""))
        area_settings.apply(entry(name), "")
        assert held == {setting: off}
        area_settings.apply(entry(name), "1")
    assert held == {setting: after}


def test_every_number_is_asked_for_in_the_same_way():
    asking = {path.name for path in (LIB / "lexmedia").glob("*.py") if ".numeric(0" in path.read_text(encoding="utf-8")}
    assert asking == {"kodi.py"}


@pytest.mark.parametrize("value, command", [("LIST", "Skin.SetBool(library_list)"), ("GRID", "Skin.Reset(library_list)")])
def test_default_library_view_reloads_cached_item_layouts(monkeypatch, value, command):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings

        builtin = Mock()
        monkeypatch.setattr(area_settings, "entries", lambda: ENTRIES)
        monkeypatch.setattr(area_settings, "xbmc", Mock(executebuiltin=builtin))
        area_settings.set_value("view_mode", value)
        assert builtin.call_args_list == [call(command), call("ReloadSkin()")]


def test_themes_map_to_kodis_colour_files_and_back():
    assert settingmap.theme_to_kodi("oled") == "SKINDEFAULT"
    assert settingmap.theme_to_kodi("ember") == "ember"
    assert settingmap.theme_from_kodi("SKINDEFAULT") == "oled"
    assert settingmap.theme_from_kodi("paper") == "paper"


def test_playback_menu_has_the_two_switches_and_they_are_commands():
    rows = panel.settings_rows(1.0, panel.texts("en"), True, info_on=True, autoplay_on=False)
    switches = {row["choice"]: row["chosen"] for row in rows if row["choice"].startswith("toggle:")}
    assert switches == {"toggle:autoplay": False, "toggle:info": True}
    assert panel.command("toggle:info") == ("toggle", "info")
    assert panel.command("toggle:other") is None


def test_a_language_pack_is_named_for_the_choice():
    assert settingmap.language_pack(entry("language"), "fr") == "resource.language.fr_fr"
    assert settingmap.language_pack(entry("audio_channel_limit"), "STEREO") == ""
