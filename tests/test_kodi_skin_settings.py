import json
import re
import sys
from pathlib import Path

import pytest

SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(SKIN / "script/resources/lib"))
sys.path.insert(0, str(SKIN))

from builder.areas import settings as pages  # noqa: E402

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
    text = " ".join(pages.page_window(page, "xml") for page in pages.WINDOWS) + pages.surface_xml("xml")
    assert "given" not in text.lower()


def test_options_of_a_choice_are_in_both_languages():
    options = pages.options(entry("audio_channel_limit"))
    assert [option["value"] for option in options] == ["ORIGINAL", "SURROUND_51", "STEREO"]
    assert options[1]["en"] == "5.1 surround" and options[1]["ru"] == "Объёмный звук 5.1"


def test_a_page_window_is_built_for_every_page_and_is_balanced():
    for text in [*(pages.page_window(page, "xml") for page in pages.WINDOWS), pages.surface_xml("xml")]:
        assert text.count("<control ") == text.count("</control>") + len(re.findall(r"<control [^>]*/>", text))
        assert "{{" not in text


def test_every_row_can_be_reached_with_the_remote():
    for page in pages.PAGES:
        rows = pages.page_rows(page)
        ids = [row["control"] for row in rows if row["control"]]
        assert len(ids) == len(set(ids))


@pytest.mark.parametrize("name, unit", [
    ("seek_time_small", "s"), ("seek_time_large", "s"), ("rewind_on_resume", "s"), ("play_next_countdown", "s"), ("auto_skip_delay", "s"), ("display_switch_delay", "s"),
    ("sleep_timer_duration", "min"), ("subtitle_position", "%"), ("subtitle_background_opacity", "%"), ("subtitle_font_size", ""), ("subtitle_border_size", "")])
def test_a_number_opens_its_list_and_is_shown_with_its_unit(name, unit):
    import xml.etree.ElementTree as ET
    row = next(row for page in pages.tree() for row in pages.page_rows(page) if row["id"] == name)
    assert row["opens"] == f"pick_{name}" and len(pages.page_rows(row["opens"])) > 3
    shown = ET.fromstring(f"<all>{pages.value_variables()}</all>").find(f"variable[@name='LMV_{name}']")
    said = f" {pages.text_label(pages.own('unit_' + unit))}" if unit in ("s", "min") else unit
    assert next(value.text for value in shown.findall("value") if value.get("condition") == f"!String.IsEmpty({pages.number_source(row)})") == f"$INFO[{pages.number_source(row)}]{said}"


def test_every_number_setting_is_in_the_test_above():
    assert {name for name, one in ENTRIES.items() if one.get("kind") == "number"} == {
        case[0] for case in test_a_number_opens_its_list_and_is_shown_with_its_unit.pytestmark[0].args[1]}


def hub_pane():
    import xml.etree.ElementTree as ET
    return next(node for node in ET.fromstring(pages.surface_xml("xml")).iter("control") if node.get("id") == str(pages.PANE))


def test_library_reentry_restores_the_shortcut_section(skin_built):
    import xml.etree.ElementTree as ET

    for name in ("Custom_1140_LexMediaLibrary", "Custom_1142_LexMediaSheet"):
        root = ET.parse(skin_built / f"xml/{name}.xml")
        assert any(n.text == "NotifyAll(script.lexmedia,manage_libraries)" for n in root.iter("param"))


def test_left_pane_is_a_grouplist_of_buttons_with_two_group_headings():
    pane = hub_pane()
    assert pane.get("type") == "grouplist"
    buttons = {node.get("id"): node for node in pane.iter("control") if node.get("type") == "button"}
    assert len(buttons) == 1 + sum(row["shape"] == "page" for row in pages.page_rows("hub"))  # the profile and the rows without a switch
    labels = [node for node in pane.iter("control") if node.get("type") == "label" and node.get("id") is None and (node.findtext("label") or "").startswith("$LOCALIZE[")]
    headings = [node for node in labels if node.findtext("font") == "lm_set_head"]
    assert len(headings) == 2
    assert all(node.get("type") != "label" or node.get("id") is None for node in headings)


def test_left_pane_skips_the_auto_hide_row_while_it_is_off():
    pane = hub_pane()
    rows = pages.page_rows("hub")
    ids = {row["id"]: row["control"] for row in rows}
    buttons = {node.get("id"): node for node in pane.iter("control") if node.get("id")}
    dimmed, above, below = (buttons[str(ids[name])] for name in ("auto_hide_playback_info", "show_playback_info", "advanced"))
    assert "playback_info" in dimmed.findtext("enable")
    assert [(node.get("condition"), node.text) for node in above.findall("ondown")] == [(rows[7]["enabled"], str(ids["auto_hide_playback_info"])), (None, str(ids["advanced"]))]
    assert [(node.get("condition"), node.text) for node in below.findall("onup")] == [(rows[7]["enabled"], str(ids["auto_hide_playback_info"])), (None, str(ids["show_playback_info"]))]


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
@pytest.mark.parametrize("source", ["Includes_LexMedia_Settings.xml"])
def test_advanced_offers_the_coreelec_settings_only_where_the_addon_is_enabled(skin_built, canvas, source):
    import xml.etree.ElementTree as ET
    shown = "System.AddonIsEnabled(service.coreelec.settings)"
    rows = pages.page_rows("advanced")
    names = [row["id"] for row in rows]
    assert names.index("advanced_coreelec") == names.index("advanced_systemsettings") + 1
    window = ET.parse(skin_built / canvas / source)
    buttons = {node.findall("onclick")[-1].text: node for node in window.iter("control") if node.get("type") == "button" and node.find("onclick") is not None}
    row = buttons["RunAddon(service.coreelec.settings)"]
    assert row.findtext("visible") == shown
    above = {child: node for node in window.iter() for child in node}
    group = above[row]
    assert group.findtext("visible") == shown
    siblings = list(next(node for node in window.iter() if group in list(node)))
    assert siblings[siblings.index(group) + 1].findtext("visible") == shown
    assert (skin_built / "media/lexmedia/icons/SetCoreelec.png").is_file()
    above, below = buttons["ActivateWindow(systemsettings)"], buttons["ActivateWindow(gamesettings)"]
    assert [(node.get("condition"), node.text) for node in above.findall("ondown")] == [(None, "SetProperty(lm.settings.way,1,home)"), (shown, row.get("id")), (None, below.get("id"))]
    assert [(node.get("condition"), node.text) for node in below.findall("onup")] == [(None, "SetProperty(lm.settings.way,1,home)"), (shown, row.get("id")), (None, above.get("id"))]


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
