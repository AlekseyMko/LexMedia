import json
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(SKIN))

from builder import assemble, layout, shapes  # noqa: E402
from builder.areas import AREAS, ClashError, merged  # noqa: E402
from builder.check import faults, only_in_grouplists, stuck  # noqa: E402
from builder.fontmetrics import load  # noqa: E402
from builder.template import TemplateError, fill, units  # noqa: E402


@pytest.fixture(scope="module")
def built(skin_built):
    return skin_built


def test_dp_become_the_units_of_the_windows():
    assert units(88) == "132"
    assert units(5) == "7.5"
    assert units(177.3333) == "266"
    assert units(-10) == "-15"


@pytest.mark.parametrize("text, filled", [
    ("<w>{{2+1}}</w>", "<w>4.5</w>"),
    ('<repeat d="1..3">[[d]]</repeat>', "123"),
    ('<repeat a,b="(1,\'x\'),(2,\'y\')">[[a]][[b]] </repeat>', "1x 2y "),
    ('<repeat a="(1,2)"><repeat b="(3,4)">[[a*b]] </repeat></repeat>', "3 4 6 8 "),
    ('<set name="w" value="5"/>[[w]]', "5"),
    ("$VAR[[[name]]]", "$VAR[art]"),
    ('<repeat n="()">gone</repeat>', ""),
])
def test_template_forms(text, filled):
    assert fill(text, {"name": "art"}) == filled


@pytest.mark.parametrize("text", ['<repeat d="1..2">', "</repeat>", "[[unknown]]", "[[__import__('os')]]", '<repeat a="3">x</repeat>'])
def test_template_faults_are_reported(text):
    with pytest.raises(TemplateError):
        fill(text, {})


@pytest.mark.parametrize("density, width", [(1, 177.33), (2, 216), (3, 274), (4, 274), (5, 370.67)])
def test_poster_width_follows_the_density(density, width):
    assert layout.size("poster", density)[0] == pytest.approx(width, abs=0.01)


def test_focus_growth_is_limited_to_eight_dp_a_side():
    assert layout.growth(48, 48) == 106
    width, height = layout.size("poster", 1)
    assert height * (layout.growth(width, height) / 100 - 1) / 2 == pytest.approx(8, abs=0.02)


def test_rounded_mask_is_full_inside_and_clear_at_the_corner():
    mask = shapes.rounded(100, 60, 20)
    assert mask[30, 50] == mask[0, 50] == mask[30, 0] == 1
    assert mask[0, 0] == 0
    assert np.allclose(mask, mask[::-1, ::-1])


def test_ring_is_hollow():
    ring = shapes.ring(40, 40, 12, 2)
    assert ring[0, 20] == ring[1, 20] == 1
    assert ring[3, 20] == ring[20, 20] == 0


def test_icon_paths_with_holes_and_arcs():
    assert shapes.icon("M0,0h24v24h-24z", 12).min() == 1
    hollow = shapes.icon("M0,0h24v24h-24z M6,6v12h12v-12z", 24)
    assert hollow[12, 12] == 0 and hollow[2, 2] == 1
    disc = shapes.icon("M12,2a10,10 0 1,0 0,20a10,10 0 1,0 0,-20z", 48)
    assert disc.sum() == pytest.approx(np.pi * 20 ** 2, rel=0.01)


def test_text_widths_come_from_the_font():
    font = load(SKIN / "src/fonts/NotoSans-Bold.ttf")
    assert font.width("00", 10) == pytest.approx(2 * font.width("0", 10))
    assert font.width("Ш", 16) > font.width("і", 16) > 0


def test_characters_written_by_the_skin_are_in_its_font():
    glyphs = load(SKIN / "src/fonts/NotoSans-Bold.ttf").glyphs
    assert all(ord(char) in glyphs for char in "–·:0123456789+-сАЯ")


def test_modified_estuary_files_have_dated_notices(built):
    notice = "Modified for LexMedia on 2026-12-19."
    for name in ("addon.xml", "xml/Includes.xml", "xml/Home.xml"):
        declaration, comment = (built / name).read_text().splitlines()[:2]
        assert declaration.startswith("<?xml ")
        assert comment == f"<!-- {notice} -->"
    assert (built / "colors/ember.xml").read_text().startswith(f"<!-- {notice} -->\n")
    for po in (built / "language").glob("*/strings.po"):
        assert po.read_text().startswith(f"# {notice}\n")
    unchanged = "xml/Includes_Animations.xml"
    assert (built / unchanged).read_bytes() == (SKIN / "src/estuary" / unchanged).read_bytes()


def test_built_skin_has_no_faults(built):
    assert faults(built) == []


def control(built, number):
    """A control of home, wherever its include is kept."""
    files = [built / "xml/Home.xml", *sorted((built / "xml").glob("Includes_LexMedia_*.xml"))]
    return next(found for file in files if (found := ET.parse(file).getroot().find(f".//control[@id='{number}']")) is not None)


def test_home_keeps_the_side_menu_that_the_remote_focuses(built):
    assert "LM_SideMenu" in {node.get("content") for node in ET.parse(built / "xml/Home.xml").getroot().iter("include")}
    assert control(built, 9000).get("type") == "group"


def test_windows_the_media_api_reads_list_their_views(built):
    for name in ("MyVideoNav.xml", "MyPVRChannels.xml"):
        assert ET.parse(built / "xml" / name).getroot().find("views").text


def test_addon_is_ours(built):
    text = (built / "addon.xml").read_text()
    root = ET.fromstring(text)
    assert root.get("id") == "skin.lexmedia"
    assert "plezy" not in text.lower()
    resolutions = root.find("extension[@point='xbmc.gui.skin']").findall("res")
    assert [res.get("folder") for res in resolutions if res.get("default") == "true"] == ["xml"]


def test_every_resolution_has_the_same_folder_of_windows(built):
    """A film can switch the screen. With a second folder Kodi would mix the windows of one with the includes of the other."""
    resolutions = ET.parse(built / "addon.xml").getroot().find("extension[@point='xbmc.gui.skin']").findall("res")
    assert {res.get("folder") for res in resolutions} == {"xml"}


def test_every_fine_texture_is_named_by_a_window(built):
    named = {name for file in (built / "xml").glob("*.xml") for name in re.findall(r"(?<=[>\"])lexmedia/[^<\"$]+?\.png", file.read_text())}
    fine = {f"lexmedia/fine/{file.name}" for file in (built / "media/lexmedia/fine").iterdir()}
    assert fine and fine <= named


def test_skin_requires_the_helper_version_of_the_helper(monkeypatch, tmp_path):
    (tmp_path / "script").mkdir()
    helper = (SKIN / "script/addon.xml").read_text()
    own = ET.fromstring(helper.encode()).get("version")
    (tmp_path / "script/addon.xml").write_text(helper.replace(f'version="{own}"', 'version="7.8.9"', 1))
    stock = (SKIN / "src/estuary/addon.xml").read_text()
    monkeypatch.setattr(assemble, "ROOT", tmp_path)
    required = ET.fromstring(assemble.addon_xml(stock).encode()).find("requires/import[@addon='script.lexmedia']")
    assert required.get("version") == "7.8.9"


@pytest.mark.parametrize("addon_id", ["skin.lexmedia", "script.lexmedia"])
def test_kodi_catalog_assets(built, addon_id):
    addon = built.parent / addon_id
    metadata = ET.parse(addon / "addon.xml").find("extension[@point='xbmc.addon.metadata']")
    for tag, format_name, size in (("icon", "PNG", (512, 512)), ("fanart", "JPEG", (1920, 1080))):
        path = metadata.findtext(f"assets/{tag}")
        assert path
        with Image.open(addon / path) as image:
            assert (image.format, image.size, image.mode) == (format_name, size, "RGB")
            image.verify()
    previews = metadata.findall("assets/screenshot")
    assert len({preview.text for preview in previews}) >= 3
    for preview in previews:
        path = addon / preview.text
        assert path.read_bytes() == (SKIN.parent / "docs/images" / path.name).read_bytes()
    notice = "estuary/LICENSE.txt" if addon_id == "skin.lexmedia" else "licenses/GPL-2.0.txt"
    assert (addon / "LICENSE.txt").read_bytes() == (SKIN / "src" / notice).read_bytes()


def test_checker_sees_a_missing_texture_and_a_dead_end(built, tmp_path):
    copy = shutil.copytree(built, tmp_path / "skin")
    (copy / "media/lexmedia/icons/Home.png").unlink()
    home = copy / "xml/Home.xml"
    dead_end = '<control type="button" id="5298"><ondown>777</ondown></control>\n<control type="group" id="5110">'
    home.write_text(home.read_text().replace('<control type="group" id="5110">', dead_end))
    found = "\n".join(faults(copy))
    assert "no texture lexmedia/icons/Home.png" in found
    assert "leads to 777" in found


def test_changed_stock_file_stops_the_build(tmp_path):
    (tmp_path / "xml").mkdir()
    for change in ("xml/Custom_1109_TopBarOverlay.xml", "xml/Timers.xml", "xml/DialogButtonMenu.xml", "xml/Includes_DialogSelect.xml"):
        (tmp_path / change).write_text("<window/>")
    with pytest.raises(assemble.BuildError):
        assemble.patch(tmp_path)


def test_keymap_pauses_on_ok_and_opens_the_panel_on_up_and_down():
    keys = ET.fromstring(assemble.keymap()).find("FullscreenVideo/keyboard")
    short = {node.tag: node.text for node in keys if not node.get("mod")}
    assert short["return"] == short["enter"] == "PlayPause"
    assert short["up"] == short["down"] == "OSD"
    assert short["browser_back"] == short["escape"] == "Stop"


def test_music_held_back_and_escape_dispatch_once_instead_of_repeating():
    keys = ET.fromstring(assemble.keymap()).find("Music/keyboard")
    for key in ("escape", "browser_back"):
        assert {k.get("mod"): k.text for k in keys.findall(key)} == {
            None: "NotifyAll(script.lexmedia,music_back)", "longpress": "NotifyAll(script.lexmedia,music_back)"}


def test_keymap_opens_the_home_menu_on_a_held_ok_and_leaves_a_short_one_to_kodi():
    keys = ET.fromstring(assemble.keymap()).find("Home/keyboard")
    menu = keys.find("menu").text
    held = {node.tag: node.text for node in keys if node.get("mod") == "longpress"}
    assert held["return"] == held["enter"] == menu
    assert not [node.tag for node in keys if node.tag in ("return", "enter") and not node.get("mod")]


@pytest.mark.parametrize("window", ["window1140", "window1143", "window1107"])
def test_keymap_opens_the_page_menu_on_a_held_ok_and_never_a_click(window):
    keys = ET.fromstring(assemble.keymap()).find(f"{window}/keyboard")
    menu = keys.find("menu").text
    held = {node.tag: node.text for node in keys if node.get("mod") == "longpress"}
    short = {node.tag: node.text for node in keys if not node.get("mod")}
    assert held["return"] == held["enter"] == menu
    assert short["return"] == short["enter"] == "Select"


@pytest.mark.parametrize("window", ["Music", "MusicPlaylist"])
def test_keymap_opens_the_music_menu_on_a_held_enter_and_keeps_the_short_press(window):
    keys = ET.fromstring(assemble.keymap()).find(f"{window}/keyboard")
    held = {node.tag: node.text for node in keys if node.get("mod") == "longpress"}
    short = {node.tag: node.text for node in keys if not node.get("mod")}
    assert held["return"] == held["enter"] == short["menu"]
    assert short["return"] == short["enter"]
    assert short["return"].endswith({"Music": "music_ok)", "MusicPlaylist": "queue_select)"}[window])


def test_keymap_leaves_the_click_to_kodi():
    """A click taken by the keymap presses what has the focus, not what lies under the pointer."""
    assert not ET.fromstring(assemble.keymap()).findall(".//mouse/leftclick")


def test_keymap_keeps_every_rule_of_the_deployed_one():
    theirs = ET.parse(Path(__file__).parent / "fixtures/legacy-keymap.xml").getroot()
    ours = ET.fromstring(assemble.keymap())

    def rules(tree):
        return {(window.tag, key.tag, key.get("mod")): key.text for window in tree for key in window.find("keyboard")}

    def here(action):
        """The same keys module, run inside the script add-on that is awake anyway."""
        return action.replace("RunScript(special://profile/scripts/keys.py,", "NotifyAll(script.lexmedia,keys|") if action else action
    missing = {rule: action for rule, action in rules(theirs).items() if rules(ours).get(rule) != here(action)}
    # Back goes to the categories first there, like in the other settings of Kodi.
    assert missing == {("PVRSettings", key, None): "PreviousMenu" for key in ("browser_back", "escape")}


def test_checker_sees_a_button_that_traps_the_remote():
    button = '<control type="button" id="2"/>'
    nested = f'<window><control type="grouplist" id="1"><control type="group" id="3">{button}</control></control></window>'
    assert list(stuck(ET.fromstring(nested))) == [("2", ["onup", "ondown", "onleft", "onright"])]
    assert list(stuck(ET.fromstring(f'<window><control type="grouplist" id="1">{button}</control></window>'))) == []


def test_checker_lets_an_include_used_only_in_grouplists_leave_the_directions_to_them():
    pill = '<includes><include name="Pill"><definition><control type="button" id="$PARAM[id]"/></definition></include></includes>'
    in_list = '<window><control type="grouplist" id="1"><include content="Pill"/></control></window>'
    in_group = '<window><control type="group" id="1"><include content="Pill"/></control></window>'
    assert only_in_grouplists([ET.fromstring(pill), ET.fromstring(in_list)]) == {"Pill"}
    assert only_in_grouplists([ET.fromstring(pill), ET.fromstring(in_list), ET.fromstring(in_group)]) == set()
    assert list(stuck(ET.fromstring(pill), frozenset({"Pill"}))) == []
    assert list(stuck(ET.fromstring(pill))) == [("$PARAM[id]", ["onup", "ondown", "onleft", "onright"])]


def copy_of(built, tmp_path):
    return Path(shutil.copytree(built, tmp_path / "skin"))


@pytest.mark.parametrize("file, old, new, fault", [
    ("xml/VideoFullScreen.xml", "<font>lm_caption</font>", "<font>lm_gone</font>", "xml/VideoFullScreen.xml: no font lm_gone"),
    ("xml/DialogButtonMenu.xml", "$LOCALIZE[13014]", "$LOCALIZE[31999]", "xml/DialogButtonMenu.xml: no string 31999"),
    ("xml/Home.xml", "$LOCALIZE[31950]", "$LOCALIZE[31998]", "xml/Home.xml: no string 31998"),
    ("xml/Custom_1109_TopBarOverlay.xml", "$VAR[SeekLabel]", "$VAR[SeekGone]", "xml/Custom_1109_TopBarOverlay.xml: no variable SeekGone"),
    ("xml/Font.xml", "LexMediaSans-Bold.ttf", "Gone.ttf", "xml/Font.xml: no font file Gone.ttf"),
    ("xml/Includes_LexMedia_Music.xml", 'variable name="LM_MusicSortIcon"', 'variable name="LM_SortIcon"', "variable LM_SortIcon is there twice"),
])
def test_checker_covers_stock_files_fonts_and_strings(built, tmp_path, file, old, new, fault):
    copy = copy_of(built, tmp_path)
    text = (copy / file).read_text()
    assert old in text
    (copy / file).write_text(text.replace(old, new))
    assert fault in faults(copy)


def test_string_must_be_in_both_languages(built, tmp_path):
    copy = copy_of(built, tmp_path)
    po = copy / "language/resource.language.ru_ru/strings.po"
    po.write_text(po.read_text().replace('msgctxt "#31950"', 'msgctxt "#31997"'))
    assert "xml/Home.xml: no string 31950" in faults(copy)


def test_only_credit_notices_name_plezy(built):
    addons = (built, built.parent / "script.lexmedia")
    files = [file for addon in addons for file in addon.rglob("*") if file.is_file()]
    assert len(files) > 100
    mentions = {file for file in files if b"plezy" in (file.name.encode() + file.read_bytes()).lower()}
    assert mentions == {addon / "licenses/lexmedia-notice.txt" for addon in addons}


def test_licences_travel_with_the_skin(built):
    assert "Apache License" in (built / "licenses/material-icons-apache-2.0.txt").read_text()
    assert (built / "licenses/noto-sans-ofl-1.1.txt").read_text().startswith("Copyright 2015 Google LLC")


def test_home_first_focus_does_not_depend_on_a_row_with_content(built):
    tree = ET.parse(built / "xml/Home.xml").getroot()
    first, opened_before = "String.IsEmpty(Window(home).Property(lm.home.opened))", "!String.IsEmpty(Window(home).Property(lm.home.opened)) + "
    opening = [(way.get("condition"), way.text[9:-1]) for way in tree.findall("onload") if way.text.startswith("SetFocus(")]
    waits, = [to for condition, to in opening if condition == first]
    assert all(condition == first or condition.startswith(opened_before) for condition, _ in opening)
    header = ET.parse(built / "xml/Includes_LexMedia_Shared.xml").find("include[@name='LM_Header_home']")
    assert "LM_Header_home" in [node.text for node in tree.iter("include")]
    control = header.find(f"control[@id='{waits}']")
    assert control.get("type") == "button" and control.find("visible") is None and control.find("enable") is None


def along_the_bar(built, key, at, *true):
    seen = []
    while at.isdigit() and at not in seen:
        seen.append(at)
        at = next(way.text for way in control(built, at).findall(f"on{key}") if set(way.get("condition", "").split(" + ")) - {""} <= set(true))
    return seen


def test_mini_player_buttons_are_reached_with_right(built):
    radio, waiting = "$EXP[lm_bar_radio]", "$EXP[lm_queue_behind]"
    assert along_the_bar(built, "right", "8000", waiting) == ["8000", "8004", "8005", "8001", "8002", "8006", "8007", "8008", "8003"]
    assert along_the_bar(built, "right", "8000", radio) == ["8000", "8005", "8001", "8002", "8003"]


def test_songs_that_wait_under_the_radio_bring_the_queue_button(built):
    radio, waiting = "$EXP[lm_bar_radio]", "$EXP[lm_queue_behind]"
    buttons = ["8005", "8001", "8002", "8008", "8003"]
    assert along_the_bar(built, "right", "8000", radio, waiting) == ["8000", *buttons]
    assert along_the_bar(built, "left", "8003", radio, waiting)[:6] == [*reversed(buttons), "8000"]
    assert along_the_bar(built, "left", "8003", radio)[:5] == ["8003", "8002", "8001", "8005", "8000"]
    assert control(built, "8008").findtext("visible") == f"!{radio} | {waiting}"


def test_a_name_in_two_areas_is_a_fault():
    with pytest.raises(ClashError, match="string 31950 is in home and in music"):
        merged("string", [("home", {"31950": 1}), ("music", {"31950": 2})])


def test_both_languages_are_complete():
    for area in AREAS:
        for number, texts in json.loads((SKIN / f"src/areas/{area}/strings.json").read_text()).items():
            assert len(texts) == 24 and all(text.strip() for text in texts.values()), f"{area} {number}"


def test_checker_sees_a_character_the_font_does_not_have(built, tmp_path):
    copy = copy_of(built, tmp_path)
    po = copy / "language/resource.language.en_gb/strings.po"
    po.write_text(po.read_text().replace('msgid "Continue watching"', 'msgid "Continue \u0378"'))
    assert any("string 31950 has \u0378" in fault for fault in faults(copy))
