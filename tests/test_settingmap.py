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
    ("small", "15", "-20,-7,30,60", "-20,-15,15,60"),  # somebody goes back in other steps than forward
    ("small", "10", "-60,-20,-5,10,30,60", "-60,-20,-5,10,30,60"),  # what is shown already
    ("large", "30", "-60,-20,-5,10,30,60", "-60,-20,-5,10,30,60"),
    ("small", "7", "-20,-7", "-20,-7"),
    ("small", "12", "-60,-20,-5,10,30,60", "-60,-20,-12,12,30,60")])
def test_a_jump_changes_its_own_step_and_keeps_the_others(size, given, before, after):
    """Kodi takes the next step with every further press, and its own page of settings offers all of them."""
    assert settingmap.writes(entry(f"seek_time_{size}"), given, {"videoplayer.seeksteps": before}) == {"videoplayer.seeksteps": after}


@pytest.mark.parametrize("steps, small, large", [(USUAL_STEPS, "10", "30"), ("-60,60", "60", "60"), ("-20,-7,30,60", "30", "60"), ("-20,-7", "7", "20"), ("", "", "")])
def test_the_jumps_are_the_first_two_steps_forward(steps, small, large):
    assert [settingmap.to_original(entry(f"seek_time_{size}"), steps) for size in ("small", "large")] == [small, large]


@pytest.mark.parametrize("name, held", [("display_switch_delay", "4"), ("display_switch_delay", "25"), ("subtitle_position", "4.7"), ("subtitle_border_size", "27"), ("subtitle_font_size", "42")])
def test_a_number_confirmed_as_it_is_shown_changes_nothing(name, held):
    """Kodi keeps finer steps than the row shows."""
    row = entry(name)
    assert settingmap.writes(row, settingmap.to_original(row, held), {row["setting"]: held}) == {row["setting"]: held}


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
    ("audio_passthrough", "", {"audiooutput.passthrough": "false"}),
    ("auto_play_next_episode", "1", {"videoplayer.autoplaynextitem": "1,2"}), ("match_refresh_rate", "", {"videoplayer.adjustrefreshrate": "0"}),
    ("audio_channel_limit", "STEREO", {"audiooutput.channels": "1"}), ("startup_section", "LIVE_TV", {"lookandfeel.startupwindow": "10700"})])
def test_original_values_become_kodis(name, given, written):
    assert settingmap.writes(entry(name), given, {}) == written


def test_the_value_of_a_number_is_kept_in_its_range():
    assert settingmap.writes(entry("subtitle_font_size"), "500", {}) == {"subtitles.fontsize": "74"}
    assert settingmap.writes(entry("display_switch_delay"), "99", {}) == {"videoscreen.delayrefreshchange": "200"}


@pytest.mark.parametrize("held, given, written, shown", [
    ("", "1", "1,2", ""), ("0", "1", "0,1,2", ""), ("0,3,4", "1", "0,1,2,3,4", ""), ("2", "1", "1,2", "1"),
    ("0,1,2,3", "", "0,3", "1"), ("1,2", "", "", "1"), ("0", "", "0", ""), ("1", "", "", "")])
def test_auto_play_adds_and_takes_out_only_tv_shows_and_episodes(held, given, written, shown):
    name, setting = "auto_play_next_episode", "videoplayer.autoplaynextitem"
    assert settingmap.writes(entry(name), given, {setting: held}) == {setting: written}
    assert settingmap.to_original(entry(name), held) == shown


@pytest.mark.parametrize("held, on, off, shown", [("0", "2", "0", ""), ("1", "2", "1", ""), ("2", "2", "1", "1"), ("3", "4", "3", ""), ("4", "4", "3", "1")])
def test_the_margins_switch_keeps_the_text_at_the_top_or_at_the_bottom(held, on, off, shown):
    name = "subtitle_use_margins"
    assert settingmap.writes(entry(name), "1", {"subtitles.align": held}) == {"subtitles.align": on}
    assert settingmap.writes(entry(name), "", {"subtitles.align": held}) == {"subtitles.align": off}
    assert settingmap.to_original(entry(name), held) == shown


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


@pytest.mark.parametrize("given, kind, shown", [({}, 0, "0"), ({"value": 80}, 2, "80"), ({"value": 0}, 2, "0")])
def test_the_background_is_off_while_kodi_hides_its_opacity(monkeypatch, given, kind, shown):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings

        written = {}
        monkeypatch.setattr(area_settings, "entries", lambda: {name: ENTRIES[name] for name in ("subtitle_background_opacity", "subtitle_font_size")})
        monkeypatch.setattr(area_settings.kodi, "call", lambda method, params: {"subtitles.bgopacity": given, "subtitles.backgroundtype": {"value": kind}}.get(params["setting"], {}))
        monkeypatch.setattr(area_settings.kodi, "home", Mock())
        monkeypatch.setattr(area_settings, "mirror", written.__setitem__)
        monkeypatch.setattr(area_settings.library_list, "tell_skin", lambda shown, said=None: written.update(shown))
        monkeypatch.setattr(area_settings.kodi, "skin_strings", lambda names: {})
        for name in ("sync_theme", "custom_sync", "library_folders", "kodi_pages", "xbmc"):
            monkeypatch.setattr(area_settings, name, Mock())
        monkeypatch.setattr(area_settings.library_list, "tell_again", Mock())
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
            return {"value": held.get(params["setting"])}

        monkeypatch.setattr(area_settings, "entries", lambda: ENTRIES)
        monkeypatch.setattr(area_settings.kodi, "home", Mock())
        monkeypatch.setattr(area_settings.kodi, "call", call)
        monkeypatch.setattr(area_settings, "mirror", mirrored.__setitem__)
        monkeypatch.setattr(area_settings.library_list, "tell_skin", lambda shown, said=None: mirrored.update(shown))
        monkeypatch.setattr(area_settings.kodi, "skin_strings", lambda names: {})
        area_settings.apply(entry(name), given)
    assert held == {"videoplayer.seeksteps": steps}
    assert (mirrored["k_seek_time_small"], mirrored["k_seek_time_large"]) == shown


OFFERED = ["0192001080060.00000pstd", "0192001080050.00000pstd", "0384002160023.97602pstd"]
OWN = [OFFERED[2], OFFERED[0]]


class Settings:
    """Kodi's settings: it neither changes nor tells one that it hides, and it hides the background's opacity and colour while there is none or a shadow."""

    def __init__(self, monkeypatch, area_settings, held, hidden=(), frozen=(), strings=()):
        self.held, self.hidden, self.frozen, self.strings = held, set(hidden), set(frozen), dict(strings)
        monkeypatch.setattr(area_settings, "entries", lambda: ENTRIES)
        monkeypatch.setattr(area_settings, "mirror", self.strings.__setitem__)
        monkeypatch.setattr(area_settings.library_list, "tell_skin", lambda shown, said=None: self.strings.update(shown))
        monkeypatch.setattr(area_settings.kodi, "skin_strings", lambda names: {})
        monkeypatch.setattr(area_settings, "skin_string", lambda name: self.strings.get(name, ""))
        monkeypatch.setattr(area_settings.kodi, "call", self.call)
        monkeypatch.setattr(area_settings, "xbmc", Mock())

    def call(self, method, params):
        if method == "Settings.GetSettings":
            return {"settings": [{"id": "videoscreen.whitelist", "definition": {"options": [{"value": value} for value in OFFERED]}}]}
        setting = params["setting"]
        by_type = setting in ("subtitles.bgopacity", "subtitles.bgcolorpick") and self.held.get("subtitles.backgroundtype") in (0, 1)
        if by_type or setting in self.hidden or setting not in self.held:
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
        kept = before if refuses == "hidden" else "1" if value else ""  # a hidden row is not on the screen
        assert kodi.held == {setting: value} and kodi.strings[f"k_{name}"] == kept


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


@pytest.mark.parametrize("chosen", [2, 3])
def test_the_background_keeps_the_type_that_kodi_has(monkeypatch, area_settings, chosen):
    held = {"subtitles.bgopacity": 80, "subtitles.backgroundtype": chosen}
    Settings(monkeypatch, area_settings, held)
    for given, opacity, kind in (("60", 60, chosen), ("0", 60, 0), ("0", 60, 0), ("40", 40, chosen)):  # Kodi takes no opacity without a background
        area_settings.apply(entry("subtitle_background_opacity"), given)
        assert held == {"subtitles.bgopacity": opacity, "subtitles.backgroundtype": kind}


def test_a_background_that_was_never_there_becomes_a_box(monkeypatch, area_settings):
    held = {"subtitles.bgopacity": 0, "subtitles.backgroundtype": 0}
    Settings(monkeypatch, area_settings, held)
    area_settings.apply(entry("subtitle_background_opacity"), "60")
    assert held == {"subtitles.bgopacity": 60, "subtitles.backgroundtype": 2}


def test_a_shadow_stays_and_has_neither_opacity_nor_colour(started):
    held = {**{one["setting"]: 0 for one in ENTRIES.values() if one["how"] == "kodi"}, "subtitles.backgroundtype": 1}
    kodi, properties = started(held)
    assert absent(properties) == {"subtitle_background_opacity", "subtitle_background_color"}
    assert "k_subtitle_background_opacity" not in kodi.strings and kodi.held["subtitles.backgroundtype"] == 1


def test_the_start_corrects_a_switch_that_shows_the_wrong_state(monkeypatch, area_settings):
    kodi = Settings(monkeypatch, area_settings, {"audiooutput.passthrough": False, "videoscreen.whitelist": []},
                    strings={"k_audio_passthrough": "1", "k_match_content_resolution": "1", "k_subtitle_border_size": "3"})
    for name in ("sync_theme", "custom_sync", "library_folders", "kodi_pages"):
        monkeypatch.setattr(area_settings, name, Mock())
    monkeypatch.setattr(area_settings.library_list, "tell_again", Mock())
    monkeypatch.setattr(area_settings.kodi, "home", Mock())
    area_settings.sync()
    assert (kodi.strings["k_audio_passthrough"], kodi.strings["k_match_content_resolution"], kodi.strings["k_subtitle_border_size"]) == ("", "", "3")


@pytest.fixture
def started(monkeypatch, area_settings):
    """sync() over these settings of Kodi: the properties of Home that it leaves."""
    def start(held, hidden=()):
        properties = {}
        kodi = Settings(monkeypatch, area_settings, held, hidden=hidden)
        for name in ("sync_theme", "custom_sync", "library_folders", "kodi_pages"):
            monkeypatch.setattr(area_settings, name, Mock())
        monkeypatch.setattr(area_settings.library_list, "tell_again", Mock())
        monkeypatch.setattr(area_settings.kodi, "home", lambda: Mock(setProperty=properties.__setitem__, getProperty=lambda name: properties.get(name, "")))
        area_settings.sync()
        return kodi, properties
    return start


@pytest.mark.parametrize("name, held", [
    *(("audio_channel_limit", layout) for layout in (2, 3, 4, 5, 6, 7, 9)),
    *(("startup_section", window) for window in (10001, 10002, 10003, 10004, 10060, 10502, 10702, 10705, 10707, 12600, 10024)),
    ("language", "resource.language.fi_fi")])
def test_a_value_that_our_list_lacks_is_told_as_it_is_and_nothing_is_written(monkeypatch, area_settings, started, name, held):
    """Kodi writes settings itself when it is asked for the options of a category: the sound device when it is gone, a start window that it does not know."""
    asked, answer = [], Settings.call
    monkeypatch.setattr(Settings, "call", lambda self, method, params: asked.append(method) or answer(self, method, params))
    kodi, _ = started({entry(name)["setting"]: held})
    assert kodi.strings == {f"k_{name}": str(held)}
    assert set(asked) == {"Settings.GetSettingValue"} and kodi.held == {entry(name)["setting"]: held}
    given = next(iter(entry(name)["values"]))
    area_settings.xbmc.getCondVisibility.return_value = True
    area_settings.set_value(name, given)
    assert kodi.strings[f"k_{name}"] == given


def test_a_page_of_the_settings_that_opens_asks_no_label_for_its_values(monkeypatch, area_settings):
    """Kodi loads the window at that moment, see kodi.skin_strings."""
    held = {one["setting"]: "0" for one in ENTRIES.values() if one["how"] == "kodi"}
    asked, told, xbmc = [], {}, sys.modules["xbmc"]
    # Kodi saves a name in small letters when a condition named it first
    known = {"settings": [{"id": name, "type": "string", "value": "0"} for one in ENTRIES for name in (f"k_{one}", f"k_{one}_hex")]}
    six = dict.fromkeys(area_settings.palette.SIX, "FF101010")
    known["settings"] += [{"id": name.lower(), "type": "string", "value": "FF101010"} for name in [f"custom_{role}" for role in area_settings.palette.whole(six)] + [f"custom_{role}_hex" for role in six] + ["custom_contrast"]]
    monkeypatch.setattr(area_settings.kodi, "call", lambda method, params: known if method == "Settings.GetSkinSettings" else {"value": held.get(params["setting"], "0")})
    monkeypatch.setattr(area_settings.kodi, "home", Mock())
    monkeypatch.setattr(area_settings.kodi, "run", lambda command: told.update({command: 1}))
    monkeypatch.setattr(area_settings.kodi, "spoken", lambda: "en")
    monkeypatch.setattr(area_settings, "saved_six", lambda: six)
    xbmc.getInfoLabel, xbmc.getCondVisibility = (lambda name: asked.append(name) or ""), lambda _: False
    area_settings.show_rows()
    area_settings.custom_sync()
    assert asked == [] and told, "what differs is told all the same"


def test_what_the_viewer_chooses_while_a_page_reads_the_settings_stays(monkeypatch, area_settings):
    """A press between two reads gives Kodi the new value and the skin its string. What was read before that is old by then."""
    rows = [one for one in ENTRIES.values() if one["how"] == "kodi"]
    held, last = {one["setting"]: "FF000000" if one["kind"] == "colour" else "0" for one in rows}, rows[-1]["setting"]
    row, strings = entry("subtitle_bold"), {}
    for one in rows:
        strings.update(area_settings.strings_of(one, area_settings.settingmap.to_original(one, held[one["setting"]])))
    shows = f"k_{row['id']}"
    before = strings[shows]

    def call(method, params):
        if method == "Settings.GetSkinSettings":
            return {"settings": [{"id": name, "type": "string", "value": text} for name, text in strings.items()]}
        if params["setting"] == last:
            strings[shows] = "chosen"
        return {"value": held[params["setting"]]}
    monkeypatch.setattr(area_settings.kodi, "call", call)
    monkeypatch.setattr(area_settings.kodi, "home", Mock())
    told = []
    monkeypatch.setattr(area_settings.kodi, "run", told.append)
    sys.modules["xbmc"].executebuiltin = told.append
    area_settings.show_rows()
    assert strings[shows] == "chosen" != before and told == []


def absent(properties):
    return {name[len("lm.absent."):] for name, value in properties.items() if name.startswith("lm.absent.") and value}


def test_a_row_whose_setting_kodi_lacks_or_hides_is_marked(started):
    held = {**{one["setting"]: "0" for one in ENTRIES.values() if one["how"] == "kodi"}, "subtitles.backgroundtype": "0"}
    del held["videoplayer.usevaapi"]
    _, properties = started(held, hidden=["audiooutput.passthrough", "subtitles.bgopacity"])
    assert absent(properties) == {"hardware_decoding", "audio_passthrough"}


def test_a_row_comes_back_with_the_setting_that_it_depends_on(monkeypatch, area_settings, started):
    held = {one["setting"]: 0 for one in ENTRIES.values() if one["how"] == "kodi"}
    kodi, properties = started(held, hidden=["subtitles.bgcolorpick"])
    assert absent(properties) == {"subtitle_background_color"}
    kodi.hidden.clear()
    held["subtitles.bgcolorpick"] = "FF000000"
    area_settings.apply(entry("subtitle_background_opacity"), "60")
    assert absent(properties) == set() and kodi.strings["k_subtitle_background_color"] == "FF000000"


@pytest.mark.parametrize("name, given, read", [
    ("audio_passthrough", "1", {"audiooutput.passthrough"}), ("subtitle_bold", "1", {"subtitles.style"}),
    ("subtitle_background_opacity", "60", {"subtitles.bgopacity", "subtitles.bgcolorpick", "subtitles.backgroundtype"})])
def test_one_click_reads_only_the_rows_that_it_can_change(monkeypatch, area_settings, name, given, read):
    held = {**{one["setting"]: 0 for one in ENTRIES.values() if one["how"] == "kodi"}, "subtitles.backgroundtype": 0, "audiooutput.passthrough": False}
    kodi = Settings(monkeypatch, area_settings, held)
    asked = []
    monkeypatch.setattr(area_settings.kodi, "home", Mock())
    monkeypatch.setattr(area_settings.kodi, "call", lambda method, params: asked.append((method, params["setting"])) or kodi.call(method, params))
    area_settings.apply(entry(name), given)
    reads = [setting for method, setting in asked if method == "Settings.GetSettingValue"]
    assert set(reads) == read and len(reads) <= 3 * len(read)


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
            if params["setting"] != setting:
                return {}
            if method == "Settings.SetSettingValue":
                held[setting] = params["value"]
            return {"value": held[setting]}

        monkeypatch.setattr(area_settings.kodi, "call", call)
        monkeypatch.setattr(area_settings.kodi, "home", Mock())
        monkeypatch.setattr(area_settings, "mirror", strings.__setitem__)
        monkeypatch.setattr(area_settings.library_list, "tell_skin", lambda shown, said=None: strings.update(shown))
        monkeypatch.setattr(area_settings.kodi, "skin_strings", lambda names: {})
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
