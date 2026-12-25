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
    text = " ".join(pages.page_window(page) for page in pages.WINDOWS) + pages.surface_xml()
    assert "given" not in text.lower()


def test_options_of_a_choice_are_in_both_languages():
    options = pages.options(entry("audio_channel_limit"))
    assert [option["value"] for option in options] == ["ORIGINAL", "SURROUND_51", "STEREO"]
    assert options[1]["en"] == "5.1 surround" and options[1]["ru"] == "Объёмный звук 5.1"


def test_a_page_window_is_built_for_every_page_and_is_balanced():
    for text in [*(pages.page_window(page) for page in pages.WINDOWS), pages.surface_xml()]:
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
    return next(node for node in ET.fromstring(pages.surface_xml()).iter("control") if node.get("id") == str(pages.PANE))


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


@pytest.mark.parametrize("system", ["coreelec", "libreelec"])
def test_advanced_offers_the_settings_of_the_system_only_where_their_addon_is_enabled(skin_built, system):
    import xml.etree.ElementTree as ET
    shown = f"System.AddonIsEnabled(service.{system}.settings)"
    row = next(row for row in pages.page_rows("advanced") if row["id"] == f"advanced_{system}")
    window = ET.parse(skin_built / "xml/Includes_LexMedia_Settings.xml")
    button, = (node for node in window.iter("control") if node.get("type") == "button" and node.get("id") == str(row["control"]))
    assert [node.text for node in button.findall("onclick")][-1] == f"RunAddon(service.{system}.settings)"
    assert button.findtext("visible") == shown
    group = next(node for node in window.iter() if button in list(node))
    assert group.findtext("visible") == shown
    siblings = list(next(node for node in window.iter() if group in list(node)))
    assert siblings[siblings.index(group) + 1].findtext("visible") == shown


def test_the_arrows_pass_the_settings_of_a_system_that_is_not_there(skin_built):
    import xml.etree.ElementTree as ET
    rows = {row["id"].removeprefix("advanced_"): str(row["control"]) for row in pages.page_rows("advanced")}
    assert list(rows)[list(rows).index("systemsettings"):][:4] == ["systemsettings", "coreelec", "libreelec", "gamesettings"]
    window = ET.parse(skin_built / "xml/Includes_LexMedia_Settings.xml")
    buttons = {node.get("id"): node for node in window.iter("control") if node.get("type") == "button"}
    core, libre = ((f"System.AddonIsEnabled(service.{system}.settings)", rows[system]) for system in ("coreelec", "libreelec"))
    ways = {name: [(node.get("condition"), node.text) for node in buttons[rows[name]].findall(way)][1:] for name, way in (("systemsettings", "ondown"), ("gamesettings", "onup"))}
    assert ways == {"systemsettings": [core, libre, (None, rows["gamesettings"])], "gamesettings": [libre, core, (None, rows["systemsettings"])]}


def present(name):
    return f"String.IsEmpty(Window(home).Property(lm.absent.{name}))"


def group_of(window, control):
    import xml.etree.ElementTree as ET
    root = ET.parse(window).getroot()
    button, = (node for node in root.iter("control") if node.get("id") == str(control))
    return next(node for node in root.iter("control") if button in list(node))


def notches(group):
    return {image.findtext("texture").rsplit("_", 1)[1].removesuffix(".png"): image.findtext("visible")
            for image in group.findall("control[@type='image']") if "st_notch" in (image.findtext("texture") or "")}


def test_a_row_of_kodi_hides_where_kodi_has_no_such_setting():
    rows = {row["id"]: row for page in pages.PAGES for row in pages.page_rows(page) if row.get("how") == "kodi"}
    stays = {name for name, row in rows.items() if present(name) not in row.get("visible", "")}
    assert stays == set()
    assert rows["display_switch_delay"]["visible"] == f"[{ENTRIES['display_switch_delay']['visible']}] + {present('display_switch_delay')}"


def test_a_group_keeps_its_corners_and_its_title_goes_with_its_last_row(skin_built):
    import xml.etree.ElementTree as ET
    window = skin_built / "xml/Includes_LexMedia_Settings.xml"
    rows = {row["id"]: row for row in pages.page_rows("video_playback")}
    refresh, resolution, delay = (rows[name]["visible"] for name in ("match_refresh_rate", "match_content_resolution", "display_switch_delay"))
    assert notches(group_of(window, rows["match_refresh_rate"]["control"])) == {"bottom": f"![{resolution}] + ![{delay}]"}
    assert notches(group_of(window, rows["match_content_resolution"]["control"])) == {"top": f"![{refresh}]", "bottom": f"![{delay}]"}
    assert notches(group_of(window, rows["display_switch_delay"]["control"])) == {"top": f"![{refresh}] + ![{resolution}]"}
    root = ET.parse(window).getroot()
    heading = pages.text_label(rows["match_refresh_rate"]["sectionTitle"])
    any_row = f"[{refresh}] | [{resolution}] | [{delay}]"
    titles = [group for group in root.iter("control") if any(label.findtext("label") == heading and label.findtext("font") == "lm_set_head" for label in group.findall("control"))]
    assert any_row in [group.findtext("visible") for group in titles]


def test_the_title_beside_the_page_goes_with_the_first_group(skin_built):
    import xml.etree.ElementTree as ET
    root = ET.parse(skin_built / "xml/Includes_LexMedia_Settings.xml").getroot()
    first = next(row for row in pages.page_rows("video_playback"))
    heading = pages.text_label(first["sectionTitle"])
    beside = [label.findtext("visible") for label in root.iter("control") if label.findtext("label") == heading and "HasPrevious" in (label.findtext("visible") or "")]
    assert beside and all(f"[[{first['visible']}]]" in condition for condition in beside)


def test_a_page_whose_first_row_may_be_gone_gives_the_focus_to_its_list():
    window = pages.page_window("video_playback")
    assert f"<defaultcontrol>{pages.list_of('video_playback')}</defaultcontrol>" in window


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


@pytest.mark.parametrize("made", [False, True])
@pytest.mark.parametrize("theme", [""] + [theme["value"] for theme in pages.reference()["themes"]])
def test_the_row_of_the_theme_page_that_gets_the_focus_is_shown(theme, made):
    def holds(condition):
        terms = {"Skin.HasSetting(custom_made)": made}
        for value in [""] + [one["value"] for one in pages.reference()["themes"]]:
            terms[f"String.IsEqual(Skin.String(k_theme),{value})"] = theme == value
        for term, truth in terms.items():
            condition = condition.replace(term, str(truth))
        for sign, word in (("!", " not "), ("[", "("), ("]", ")"), ("|", " or "), ("+", " and ")):
            condition = condition.replace(sign, word)
        return eval(condition.strip(), {"__builtins__": {}})

    rows = {str(row["control"]): row for row in pages.page_rows("theme")}
    opened = re.findall(r'<onclick(?: condition="([^"]*)")?>SetFocus\((\d+)\)</onclick>', pages.into("onclick", "theme"))
    focused = [rows[control] for condition, control in opened if not condition or holds(condition)]
    assert focused and holds(focused[0].get("visible", "True"))


def test_own_colours_can_be_chosen_again_once_there_are_some(skin_built):
    import xml.etree.ElementTree as ET
    row, = (row for row in pages.page_rows("theme") if row.get("theme") == "custom")
    shown = "Skin.HasSetting(custom_made) | String.IsEqual(Skin.String(k_theme),custom)"
    assert row["visible"] == shown and row["title"] == pages.own("custom")
    window = skin_built / "xml/Includes_LexMedia_Settings.xml"
    group = group_of(window, row["control"])
    button = group.find("control[@type='radiobutton']")
    assert group.findtext("visible") == button.findtext("visible") == shown
    assert button.findtext("selected") == "String.IsEqual(Skin.String(k_theme),custom)"
    assert "NotifyAll(script.lexmedia,theme|custom)" in [node.text for node in button.findall("onclick")]
    colours = [image.find("texture").get("colordiffuse") for image in group.findall("control[@type='image']") if image.findtext("texture") == "lexmedia/circle.png"]
    assert colours == ["$INFO[Skin.String(custom_background)]", "$INFO[Skin.String(custom_accent)]"]
    root = ET.parse(window).getroot()
    drawn = {node.get("colordiffuse") for node in root.iter("texture")}
    assert {f"$INFO[Skin.String(custom_{role})]" for role in ("background", "surface", "accent", "textMuted")} <= drawn
