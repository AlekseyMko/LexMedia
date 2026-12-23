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
    text = " ".join(pages.page_window(page, "xml") for page in pages.PAGES)
    assert "given" not in text.lower()


def test_options_of_a_choice_are_in_both_languages():
    options = pages.options(entry("audio_channel_limit"))
    assert [option["value"] for option in options] == ["ORIGINAL", "SURROUND_51", "STEREO"]
    assert options[1]["en"] == "5.1 surround" and options[1]["ru"] == "Объёмный звук 5.1"
    assert options[1]["detail"]["en"] == "Mix audio down to at most six channels"


def test_card_size_labels_match_the_slider_direction():
    from builder import assemble

    row = entry("library_density")
    assert row["title"] == pages.DENSITY_WORD == assemble.all_strings()["31980"]
    left, right = row["endLabels"]
    assert (row["title"]["en"], left["en"], right["en"]) == ("Card size", "Smaller cards", "Larger cards")
    assert (row["title"]["de"], left["de"], right["de"]) == ("Kartengröße", "Kleinere Karten", "Größere Karten")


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


@pytest.mark.parametrize("name, unit", [
    ("seek_time_small", "s"), ("seek_time_large", "s"), ("rewind_on_resume", "s"), ("play_next_countdown", "s"), ("auto_skip_delay", "s"), ("display_switch_delay", "s"),
    ("sleep_timer_duration", "min"), ("subtitle_position", "%"), ("subtitle_background_opacity", "%"), ("subtitle_font_size", ""), ("subtitle_border_size", "")])
def test_a_number_opens_its_list_and_is_shown_with_its_unit(name, unit):
    import xml.etree.ElementTree as ET
    row = next(row for page in pages.PAGES for row in pages.page_rows(page) if row["id"] == name)
    assert pages.click_of(row) == f"LexMedia(choice,{name})"
    shown = ET.fromstring(f"<all>{pages.setting_variables()}</all>").find(f"variable[@name='LMV_{name}']")
    source = f"Skin.String({row['name']})" if row["how"] == "skin" else f"Skin.String(k_{name})"
    said = f" $VAR[{pages.text_variable(pages.own('unit_' + unit))}]" if unit in ("s", "min") else unit
    assert next(value.text for value in shown.findall("value") if value.get("condition") == f"!String.IsEmpty({source})") == f"$INFO[{source}]{said}"


def test_every_number_setting_is_in_the_test_above():
    assert {name for name, one in ENTRIES.items() if one.get("kind") == "number"} == {
        case.args[0] if hasattr(case, "args") else case[0]
        for case in test_a_number_opens_its_list_and_is_shown_with_its_unit.pytestmark[0].args[1]}


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
@pytest.mark.parametrize("page", [page for page in pages.PAGES if page not in ("hub", "manage_libraries")])
def test_the_parts_of_a_settings_row_stand_in_its_middle(page, canvas):
    import xml.etree.ElementTree as ET
    root = ET.fromstring(f"<all>{pages.page_window(page, canvas).split('?>', 1)[1]}{pages.section_includes(canvas)}</all>")
    shapes = {str(row["control"]): row["shape"] for row in pages.page_rows(page) if row["control"]}
    checked = 0
    for group in root.iter("control"):
        button = group.find("control[@type='button']")
        if group.get("type") != "group" or button is None or shapes.get(button.get("id")) in (None, "slider"):
            continue
        middle = float(group.findtext("height")) / 2
        spans = lambda nodes: [(float(node.findtext("top") or 0), float(node.findtext("top") or 0) + float(node.findtext("height"))) for node in nodes]
        signs = [node for node in group.findall("control[@type='image']") if "lexmedia/icons/" in node.findtext("texture")]
        values = [node for node in group.findall("control[@type='label']") if node.findtext("align") == "right"]
        texts = [node for node in group.findall("control[@type='label']") if node not in values]
        for block in [[span] for span in spans(signs + values)] + ([spans(texts)] if texts else []):
            assert (min(top for top, _ in block) + max(end for _, end in block)) / 2 == pytest.approx(middle, abs=2), (button.get("id"), block)
            checked += 1
    assert checked >= len([shape for shape in shapes.values() if shape != "slider"])


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_a_choice_stands_in_the_middle_of_its_row(canvas):
    import xml.etree.ElementTree as ET
    from builder import assemble, calls, template

    source = SKIN / "src/areas/settings/windows/Custom_1168_LexMediaSettingsSheet.xml"
    window = ET.fromstring(calls.written(template.fill(source.read_text(), assemble.names(canvas), canvas)))
    for name in ("itemlayout", "focusedlayout"):
        layout = window.find(f".//control[@id='50']/{name}")
        only = next(node for node in layout.iter("control") if node.findtext("visible") == "String.IsEmpty(ListItem.Label2)")
        tick = next(node for node in layout.iter("control") if node.findtext("visible") == "String.IsEqual(ListItem.Property(chosen),true)")
        pair = [node for node in layout.findall("control[@type='label']") if node is not only]
        middle = float(layout.get("height")) / 2
        for block in ([only], [tick], pair):
            tops = [float(node.findtext("top") or 0) for node in block]
            ends = [top + float(node.findtext("height")) for top, node in zip(tops, block)]
            assert (min(tops) + max(ends)) / 2 == pytest.approx(middle, abs=1)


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


KODI_VALUE = r"((?:Skin\.String|Window\(home\)\.Property)\([\w.]+\))"


def actions(button, tag, values):
    """What Kodi runs for a press or for the focus: it checks every condition before it runs the first action."""
    def holds(condition):
        text = re.sub(rf"String\.IsEqual\({KODI_VALUE},([^)]*)\)", lambda found: str(values.get(found[1], "") == found[2]), condition)
        text = re.sub(rf"String\.IsEmpty\({KODI_VALUE}\)", lambda found: str(not values.get(found[1])), text)
        for sign, word in (("!", " not "), ("[", "("), ("]", ")"), ("|", " or "), ("+", " and ")):
            text = text.replace(sign, word)
        return eval(text.strip(), {"__builtins__": {}})
    return [node.text for node in button.findall(tag) if holds(node.get("condition", "True"))]


def give_focus(button, values):
    for action in actions(button, "onfocus", values):
        name, value = re.fullmatch(r"SetProperty\(([\w.]+),(\w+),home\)", action).groups()
        values[f"Window(home).Property({name})"] = value
    return tuple(values.get(f"Window(home).Property(lm.settings.{name})") for name in ("section", "row"))


def buttons_of(xml):
    import xml.etree.ElementTree as ET
    return {node.get("id"): node for node in ET.fromstring(f"<controls>{xml}</controls>").iter("control") if node.get("type") == "button"}


@pytest.mark.parametrize("density, left, right", [("", None, 2), ("1", None, 2), ("3", 2, 4), ("5", 4, None)])
def test_one_press_changes_the_card_density_and_applies_it(density, left, right):
    row = next(row for row in pages.page_rows("appearance") if row["id"] == "library_density")
    button = buttons_of(pages.detail_xml(pages.Canvas("xml"), "appearance"))[str(row["control"])]
    for tag, target in (("onleft", left), ("onright", right)):
        wanted = ["noop"] if target is None else [f"Skin.SetString(density,{target})", "ReloadSkin()", f"SetFocus({row['control']})"]
        assert actions(button, tag, {"Skin.String(density)": density}) == wanted


@pytest.mark.parametrize("page", [page for page in pages.PAGES if page != "hub"])
def test_a_control_that_gets_the_focus_opens_its_page(page):
    """A reload of the skin clears the properties of Home, then Kodi gives the focus back to the control that had it."""
    if page == "manage_libraries":
        buttons = buttons_of(pages.library_rows_xml("1342", "xml") + pages.library_stops_xml("1342", "xml") + pages.library_circles_xml("1342", "xml"))
        assert {"101", "105", "401", "405", "202", "301"} <= set(buttons)
    else:
        found = buttons_of(pages.detail_xml(pages.Canvas("xml"), page))
        buttons = {str(row["control"]): found[str(row["control"])] for row in pages.page_rows(page)}
    for ident, button in buttons.items():
        assert give_focus(button, {}) == (page, ident)
        assert give_focus(button, {"Window(home).Property(lm.settings.section)": "general"}) == (page, ident)


def test_right_leads_back_to_the_row_until_another_section_is_chosen():
    import xml.etree.ElementTree as ET
    pane = {node.get("id"): node for node in hub_pane().iter("control") if node.get("type") == "button"}
    general, appearance = pane[str(pages.section_control("general"))], pane[str(pages.section_control("appearance"))]
    first = {page: str(pages.page_rows(page)[0]["control"]) for page in ("general", "appearance")}
    rows = buttons_of(pages.detail_xml(pages.Canvas("xml"), "appearance"))
    lower = str(pages.page_rows("appearance")[9]["control"])
    values = {"Window(home).Property(lm.settings.section)": "general"}
    assert give_focus(general, values) == ("general", first["general"])
    assert give_focus(appearance, values) == ("appearance", first["appearance"])
    assert give_focus(rows[lower], values) == ("appearance", lower)
    assert give_focus(appearance, values) == ("appearance", lower)
    assert give_focus(general, values) == ("general", first["general"])
    assert give_focus(appearance, values) == ("appearance", first["appearance"])
    assert appearance.findtext("onright") == "SetFocus($INFO[Window(home).Property(lm.settings.row)])"
    for page in pages.PAGES:
        window = ET.fromstring(pages.page_window(page, "xml"))
        assert "ClearProperty(lm.settings.row,home)" in [node.text for node in window.findall("onunload")]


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
