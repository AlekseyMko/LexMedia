import json
import re
import sys
from pathlib import Path

import pytest

SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(SKIN / "script/resources/lib"))
sys.path.insert(0, str(SKIN))

from builder.areas import settings as pages  # noqa: E402
from lexmedia import settingmap  # noqa: E402

ENTRIES = pages.entries()


def entry(name):
    return ENTRIES[name]


def test_every_entry_of_the_reference_has_a_decision():
    reference = json.loads((SKIN / "reference/settings.json").read_text())["settings"]
    assert len(reference) == 135
    assert {row["id"] for row in reference} == set(ENTRIES)
    assert all(ENTRIES[name]["how"] in pages.HOWS for name in ENTRIES)


def test_table_lists_every_entry_and_is_current():
    table = (SKIN / "SETTINGS.md").read_text()
    assert table == pages.table()
    for name in ENTRIES:
        assert f"| `{name}` |" in table


def test_every_implemented_entry_is_on_a_page():
    shown = {row["id"] for page in pages.PAGES for row in pages.page_rows(page)}
    wanted = {name for name, item in ENTRIES.items() if item["how"] in ("skin", "kodi", "page", "kodi_page")}
    assert wanted - shown == set()


def test_no_entry_is_dropped_without_a_reason():
    assert [name for name, item in ENTRIES.items() if item["how"] == "dropped" and not item.get("why")] == []


def test_every_generated_file_is_current():
    stale = [str(path) for path, text in pages.files().items() if path.read_text() != text]
    assert stale == []


def test_nothing_of_the_original_is_named_in_the_pages():
    text = " ".join(pages.page_window(page, "xml") for page in pages.PAGES)
    assert "given" not in text.lower()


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
    ("display_switch_delay", "10", "1"), ("audio_channel_limit", "8", "SURROUND_51"), ("auto_play_next_episode", "1,2", "1"),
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
    assert settingmap.writes(entry("display_switch_delay"), "9", {}) == {"videoscreen.delayrefreshchange": "20"}


@pytest.mark.parametrize("value, command", [("LIST", "Skin.SetBool(library_list)"), ("GRID", "Skin.Reset(library_list)")])
def test_default_library_view_reloads_cached_item_layouts(monkeypatch, value, command):
    from unittest.mock import Mock, call, patch

    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_settings

        builtin = Mock()
        home = Mock()
        home.getProperty.return_value = "view_mode"
        monkeypatch.setattr(area_settings, "entries", lambda: json.loads(pages.script_map())["entries"])
        monkeypatch.setattr(area_settings, "xbmc", Mock(executebuiltin=builtin))
        monkeypatch.setattr(area_settings.kodi, "home", lambda: home)
        area_settings.pick(value)
        assert builtin.call_args_list == [call("Dialog.Close(1168)"), call(command), call("ReloadSkin()")]


def test_themes_map_to_kodis_colour_files_and_back():
    assert settingmap.theme_to_kodi("oled") == "SKINDEFAULT"
    assert settingmap.theme_to_kodi("ember") == "ember"
    assert settingmap.theme_from_kodi("SKINDEFAULT") == "oled"
    assert settingmap.theme_from_kodi("paper") == "paper"


def test_options_of_a_choice_are_in_both_languages():
    options = pages.options(entry("audio_channel_limit"))
    assert [option["value"] for option in options] == ["ORIGINAL", "SURROUND_51", "STEREO"]
    assert options[1]["en"] == "5.1 surround" and options[1]["ru"] == "Объёмный звук 5.1"
    assert options[1]["detail"]["en"] == "Mix audio down to at most six channels"


def test_a_page_window_is_built_for_every_page_and_is_balanced():
    for page in pages.PAGES:
        text = pages.page_window(page, "xml")
        assert text.count("<control ") == text.count("</control>") + len(re.findall(r"<control [^>]*/>", text))
        assert "{{" not in text


def test_every_row_can_be_reached_with_the_remote():
    for page in pages.PAGES:
        rows = pages.page_rows(page)
        ids = [row["control"] for row in rows if row["control"]]
        assert len(ids) == len(set(ids))


def test_playback_menu_has_the_two_switches_and_they_are_commands():
    from lexmedia import panel
    rows = panel.settings_rows(1.0, panel.texts("en"), True, info_on=True, autoplay_on=False)
    switches = {row["choice"]: row["chosen"] for row in rows if row["choice"].startswith("toggle:")}
    assert switches == {"toggle:autoplay": False, "toggle:info": True}
    assert panel.command("toggle:info") == ("toggle", "info")
    assert panel.command("toggle:other") is None


def test_setting_sheet_items_select_their_own_values():
    import xml.etree.ElementTree as ET
    from builder import assemble, calls, template

    source = SKIN / "src/areas/settings/windows/Custom_1168_LexMediaSettingsSheet.xml"
    window = ET.fromstring(calls.written(template.fill(source.read_text(), assemble.names("xml"), "xml")))
    control = window.find(".//control[@id='50']")
    items = control.findall("content/item")
    assert len(items) == 24
    for row, item in enumerate(items):
        assert item.findtext("onclick") == f"NotifyAll(script.lexmedia,pick_row|{row})"
    assert control.find("onclick") is None


def hub_pane():
    import xml.etree.ElementTree as ET
    root = ET.fromstring(pages.page_window("hub", "xml").split("?>", 1)[1])
    return next(node for node in root.iter("control") if node.get("id") == str(pages.PANE))


def test_settings_sections_switch_in_place():
    import xml.etree.ElementTree as ET

    xml = pages.page_window("hub", "xml")
    for include in ET.fromstring(f"<includes>{pages.section_includes('xml')}</includes>"):
        xml = xml.replace(f"<include>{include.get('name')}</include>", ET.tostring(include[0], encoding="unicode"))
    root = ET.fromstring(xml)
    assert not root.findall("animation")
    ids = [node.get("id") for node in root.iter("control") if node.get("id")]
    assert len(ids) == len(set(ids))
    for index, row in enumerate(pages.pane_rows()):
        if not row.get("opens"):
            continue
        button = root.find(f".//control[@id='{pages.pane_control(index)}']")
        assert f"SetProperty(lm.settings.section,{row['opens']},home)" in [n.text for n in button.findall("onfocus")]
        assert button.findtext("onright") == button.findtext("onclick")
        assert button.findtext("onclick").startswith("SetFocus(")
        assert any(f"Property(lm.settings.section),{row['opens']})" in node.text for node in root.iter("visible"))


def test_direct_settings_entry_does_not_reset_the_section_on_native_return():
    import xml.etree.ElementTree as ET

    for page, window in pages.WINDOWS.items():
        if page == "hub":
            continue
        root = ET.fromstring(pages.page_window(page, "xml"))
        setter = next(node for node in root.findall("onload") if node.text.startswith("SetProperty(lm.settings.section,"))
        assert f"!String.IsEqual(Window(home).Property(lm.settings.page),{window})" in setter.get("condition", "")


def test_library_reentry_restores_the_shortcut_section(skin_built):
    import xml.etree.ElementTree as ET

    for name in ("Custom_1140_LexMediaLibrary", "Custom_1142_LexMediaSheet"):
        root = ET.parse(skin_built / f"xml/{name}.xml")
        assert any(n.text == "NotifyAll(script.lexmedia,manage_libraries)" for n in root.iter("param"))


def test_left_pane_is_a_grouplist_of_buttons_with_two_group_headings():
    pane = hub_pane()
    assert pane.get("type") == "grouplist"
    buttons = {node.get("id"): node for node in pane.iter("control") if node.get("type") == "button"}
    assert len(buttons) == len(pages.pane_rows())
    labels = [node for node in pane.iter("control") if node.get("type") == "label" and node.get("id") is None and "LMT_" in (node.findtext("label") or "")]
    headings = [node for node in labels if node.findtext("font") == "lm_set_head"]
    assert len(headings) == 2
    assert all(node.get("type") != "label" or node.get("id") is None for node in headings)


def test_left_pane_skips_the_auto_hide_row_while_it_is_off():
    pane = hub_pane()
    rows = pages.pane_rows()
    ids = {row["id"]: pages.PANE + 1 + number for number, row in enumerate(rows)}
    buttons = {node.get("id"): node for node in pane.iter("control") if node.get("type") == "button"}
    dimmed, above, below = (buttons[str(ids[name])] for name in ("auto_hide_playback_info", "show_playback_info", "advanced"))
    assert "playback_info" in dimmed.findtext("enable")
    assert [(node.get("condition"), node.text) for node in above.findall("ondown")] == [(rows[7]["enabled"], str(ids["auto_hide_playback_info"])), (None, str(ids["advanced"]))]
    assert [(node.get("condition"), node.text) for node in below.findall("onup")] == [(rows[7]["enabled"], str(ids["auto_hide_playback_info"])), (None, str(ids["show_playback_info"]))]


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
@pytest.mark.parametrize("source", ["Custom_1167_LexMediaSettingsAdvanced.xml", "Includes_LexMedia_Settings.xml"])
def test_advanced_offers_the_coreelec_settings_only_where_the_addon_is_enabled(skin_built, canvas, source):
    import xml.etree.ElementTree as ET
    shown = "System.AddonIsEnabled(service.coreelec.settings)"
    rows = pages.page_rows("advanced")
    names = [row["id"] for row in rows]
    assert names.index("advanced_coreelec") == names.index("advanced_systemsettings") + 1
    window = ET.parse(skin_built / canvas / source)
    buttons = {node.findtext("onclick"): node for node in window.iter("control") if node.get("type") == "button"}
    row = buttons["RunAddon(service.coreelec.settings)"]
    assert row.findtext("visible") == shown
    group = next(node for node in window.iter("control") if row in node)
    assert group.findtext("visible") == shown
    siblings = list(next(node for node in window.iter() if group in list(node)))
    assert siblings[siblings.index(group) + 1].findtext("visible") == shown
    assert any(node.text == "lexmedia/icons/SetCoreelec.png" for node in group.iter("texture"))
    assert (skin_built / "media/lexmedia/icons/SetCoreelec.png").is_file()
    above, below = buttons["ActivateWindow(systemsettings)"], buttons["ActivateWindow(gamesettings)"]
    assert [(node.get("condition"), node.text) for node in above.findall("ondown")] == [(shown, row.get("id")), (None, below.get("id"))]
    assert [(node.get("condition"), node.text) for node in below.findall("onup")] == [(shown, row.get("id")), (None, above.get("id"))]


PICKER = [("en", "English", "en_gb"), ("az", "Azərbaycanca", "az_az"), ("bg", "Български", "bg_bg"), ("cs", "Čeština", "cs_cz"), ("da", "Dansk", "da_dk"),
          ("de", "Deutsch", "de_de"), ("es", "Español", "es_es"), ("fr", "Français", "fr_fr"), ("hu", "Magyar", "hu_hu"), ("it", "Italiano", "it_it"),
          ("ja", "日本語", "ja_jp"), ("ko", "한국어", "ko_kr"), ("nb", "Norsk bokmål", "nb_no"), ("nl", "Nederlands", "nl_nl"), ("pl", "Polski", "pl_pl"),
          ("pt", "Português (Brasil)", "pt_br"), ("pt_pt", "Português (Portugal)", "pt_pt"), ("ru", "Русский", "ru_ru"), ("sv", "Svenska", "sv_se"),
          ("tr", "Türkçe", "tr_tr"), ("uz", "Oʻzbekcha", "uz_uz"), ("zh", "简体中文", "zh_cn"), ("zh_hant", "繁體中文", "zh_tw")]


def test_the_language_row_offers_every_language_kodi_has_a_pack_for_named_in_itself():
    from lexmedia import languages
    options = pages.options(entry("language"))
    assert [(option["value"], option["en"]) for option in options] == [(key, name) for key, name, _ in PICKER]
    assert all({option[code] for code in languages.CODES} == {option["en"]} for option in options)
    assert entry("language")["values"] == {key: f"resource.language.{folder}" for key, _, folder in PICKER}


def test_a_language_pack_is_named_for_the_choice():
    assert settingmap.language_pack(entry("language"), "fr") == "resource.language.fr_fr"
    assert settingmap.language_pack(entry("audio_channel_limit"), "STEREO") == ""
