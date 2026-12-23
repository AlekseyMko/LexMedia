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


def test_seek_steps_read_both_sizes_and_write_both_signs():
    steps = "-600,-300,-180,-60,-30,-10,10,30,60,180,300,600"
    assert settingmap.to_original(entry("seek_time_small"), steps) == "10"
    assert settingmap.to_original(entry("seek_time_large"), steps) == "30"
    written = settingmap.writes(entry("seek_time_small"), "15", {"videoplayer.seeksteps": steps})
    assert written == {"videoplayer.seeksteps": "-30,-15,15,30"}
    written = settingmap.writes(entry("seek_time_large"), "45", {"videoplayer.seeksteps": "-30,-15,15,30"})
    assert written == {"videoplayer.seeksteps": "-45,-15,15,45"}


def test_seek_steps_stay_ordered_when_the_large_one_is_not_larger():
    written = settingmap.writes(entry("seek_time_small"), "60", {"videoplayer.seeksteps": "-30,-10,10,30"})
    assert written == {"videoplayer.seeksteps": "-60,60"}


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


@pytest.mark.parametrize("name, current, language, labels, chosen", [
    ("play_next_countdown", "", "en", ["Off", "3 s", "5 s", "10 s", "15 s", "20 s", "30 s", "Custom"], "5 s"),
    ("play_next_countdown", "0", "ru", ["Выкл.", "3 с", "5 с", "10 с", "15 с", "20 с", "30 с", "Своё значение"], "Выкл."),
    ("play_next_countdown", "7", "en", ["Off", "3 s", "5 s", "7 s", "10 s", "15 s", "20 s", "30 s", "Custom"], "7 s"),
    ("rewind_on_resume", "", "en", ["Off", "3 s", "5 s", "10 s", "Custom"], "Off"),
    ("display_switch_delay", "7", "en", ["Off", "1 s", "2 s", "3 s", "5 s", "7 s", "Custom"], "7 s"),
    ("auto_skip_delay", "", "en", ["1 s", "3 s", "5 s", "10 s", "15 s", "20 s", "30 s", "Custom"], "5 s"),
    ("sleep_timer_duration", "50", "ru", ["5 мин", "10 мин", "15 мин", "30 мин", "45 мин", "50 мин", "60 мин", "90 мин", "120 мин", "180 мин", "240 мин", "Своё значение"], "50 мин"),
    ("seek_time_small", "", "en", ["5 s", "10 s", "15 s", "20 s", "30 s", "45 s", "60 s", "Custom"], None),
    ("subtitle_font_size", "42", "en", ["24", "30", "36", "42", "48", "54", "60", "66", "72", "Custom"], "42"),
    ("subtitle_position", "90", "en", ["Top", *(f"{at}%" for at in range(10, 100, 10)), "Bottom", "Custom"], "90%"),
    ("subtitle_background_opacity", "0", "en", ["Off", "20%", "40%", "60%", "80%", "100%", "Custom"], "Off"),
    ("subtitle_border_size", "3", "en", ["Off", "1", "2", "3", "4", "5"], "3")])
def test_a_number_is_chosen_from_a_list(name, current, language, labels, chosen):
    rows = settingmap.sheet_rows({**entry(name), **CHOICES[name]}, current, language)
    assert [row["label"] for row in rows] == labels
    assert [row["label"] for row in rows if row["chosen"]] == ([chosen] if chosen else [])


def test_every_number_has_a_list_inside_its_range():
    numbers = [one for one in ENTRIES.values() if one["kind"] == "number"]
    assert len(numbers) == 11
    for one in numbers:
        steps = one["steps"]
        assert steps == sorted(set(steps)) and one["min"] <= steps[0] and steps[-1] <= one["max"]
        assert one["how"] == "kodi" or one["default"] in steps
        assert (one["min"] == 0) == (steps[0] == 0), "Off is in the list wherever 0 is allowed"


def ask(monkeypatch, typed):
    """The row to type a number, with these answers of the number pad: what the pad showed in grey, what was written, what was told."""
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings
        properties, grey, answers = {}, [], iter(typed)
        home = Mock(setProperty=properties.__setitem__, clearProperty=properties.pop, getProperty={"lm.set": "auto_skip_delay"}.get)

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
        area_settings.pick(settingmap.OWN_NUMBER)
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
        monkeypatch.setattr(area_settings, "mirror", written.__setitem__)
        for name in ("sync_theme", "custom_sync", "library_folders", "xbmc"):
            monkeypatch.setattr(area_settings, name, Mock())
        area_settings.sync()
    assert written == {"k_subtitle_background_opacity": shown}


@pytest.mark.parametrize("name, given, steps, shown", [
    ("seek_time_large", "10", [-15, 15], {"small": "15", "large": "15"}), ("seek_time_small", "60", [-60, 60], {"small": "60", "large": "60"}),
    ("seek_time_large", "90", [-90, -15, 15, 90], {"small": "15", "large": "90"})])
def test_both_jumps_show_what_kodi_got(monkeypatch, name, given, steps, shown):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings

        written, mirrored = [], {}

        def call(method, params):
            if method == "Settings.SetSettingValue":
                written.append(params)
            return {"value": [-30, -15, 15, 30]}

        monkeypatch.setattr(area_settings, "entries", lambda: ENTRIES)
        monkeypatch.setattr(area_settings.kodi, "call", call)
        monkeypatch.setattr(area_settings, "mirror", mirrored.__setitem__)
        area_settings.apply(entry(name), given)
    assert written == [{"setting": "videoplayer.seeksteps", "value": steps}]
    assert mirrored == {f"k_seek_time_{size}": value for size, value in shown.items()}


def test_every_number_is_asked_for_in_the_same_way():
    asking = {path.name for path in (LIB / "lexmedia").glob("*.py") if ".numeric(0" in path.read_text(encoding="utf-8")}
    assert asking == {"kodi.py"}


@pytest.mark.parametrize("value, command", [("LIST", "Skin.SetBool(library_list)"), ("GRID", "Skin.Reset(library_list)")])
def test_default_library_view_reloads_cached_item_layouts(monkeypatch, value, command):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings

        builtin = Mock()
        home = Mock()
        home.getProperty.return_value = "view_mode"
        monkeypatch.setattr(area_settings, "entries", lambda: ENTRIES)
        monkeypatch.setattr(area_settings, "xbmc", Mock(executebuiltin=builtin))
        monkeypatch.setattr(area_settings.kodi, "home", lambda: home)
        area_settings.pick(value)
        assert builtin.call_args_list == [call("Dialog.Close(1168)"), call(command), call("ReloadSkin()")]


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
