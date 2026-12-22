import re
import sys
import xml.etree.ElementTree as ET
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path[:0] = [str(ROOT), str(ROOT / "script/resources/lib")]

from builder import assemble  # noqa: E402
from builder.areas import home, settings, shared  # noqa: E402
from lexmedia import music  # noqa: E402


def test_chips_follow_the_order_with_cartoons_before_movies():
    chain = home.chip_chain("3142")
    assert [chip[0] for chip in chain] == [113, 111, 112, 114, 115, 116, 117]
    assert chain[0][5] == 9000 and chain[-1][6] == "noop" and chain[2][5] == 111 and chain[2][6] == 114


def test_home_manage_libraries_is_after_refresh_in_every_order(skin_built):
    for digits in shared.orders():
        chain = home.chip_chain(digits)
        refresh, manage = chain[-2:]
        assert refresh[:4] == (116, 31952, "Refresh", "LexMedia(refresh,all)")
        assert manage[:4] == (117, 31280, "Edit", "LexMedia(manage_libraries)")
        assert refresh[6] == 117 and manage[5:] == (116, "noop")

        ways = {chip: (left, right) for chip, left, right in home.chip_ways(digits)}
        assert ways[116][1] == ((117, "true"),)
        assert ways[117][0][0] == (116, "true") and ways[117][1] == ()
        assert all(condition == f"!Skin.HasSetting({home.CHIP_FLAGS[chip]})" for chip, condition in ways[116][0])

    for canvas in ("xml", "uhd"):
        folder = skin_built / canvas
        row = ET.parse(folder / "Home.xml").find(".//control[@id='110']")
        width, gap = float(row.findtext("width")), float(row.findtext("itemgap"))
        includes = ET.parse(folder / "Includes_LexMedia_Home.xml")
        for variant in includes.findall("include"):
            if not variant.get("name", "").startswith("LM_Chips_"):
                continue
            groups = variant.findall("control")
            assert [group.get("id") for group in groups[-2:]] == ["1116", "1117"]
            button = groups[-1].find("control[@id='117']")
            assert any(action.text == "NotifyAll(script.lexmedia,manage_libraries)" for action in button.findall("onclick"))
            assert sum(float(group.findtext("width")) for group in groups) + gap * (len(groups) - 1) <= width


def test_the_music_sheet_follows_the_order_and_leaves_hidden_ones_out():
    names = lambda order, hidden=(): [row["label"] for row in music.sheet("library", music.texts("en"), arrangement=order, hidden=lambda flag: flag in hidden)[1]]
    assert names("") == ["Cartoons", "Movies", "Music", "Radio", "TV shows"]
    assert names("4213") == ["Radio", "TV shows", "Cartoons", "Movies", "Music"]
    assert names("2431", ("hide_movies", "hide_cartoons", "hide_radio")) == ["TV shows", "Music"]


def test_the_menu_passes_over_a_library_that_is_not_shown():
    ups, downs = shared.menu_ways("1342", 2)
    assert [target for _, target in ups] == [9022, 9021] and [target for _, target in downs] == [9024, 9025]
    assert all(condition.startswith("$EXP[lm_menulib_") for condition, _ in ups + downs)
    assert [target for _, target in shared.menu_ways("1342", 5)[0]] == [9025, 9024, 9023, 9022, 9021]
    assert [target for _, target in shared.menu_ways("2431", None)[1]] == [9025, 9024, 9023, 9021, 9022]


def test_every_order_has_its_side_menu_page_and_circles(skin_built):
    built = skin_built
    shared_text = (built / "uhd/Includes_LexMedia_Shared.xml").read_text()
    settings_text = (built / "uhd/Includes_LexMedia_Settings.xml").read_text()
    assert len(set(re.findall(r'<include name="LM_MenuLibs_(\d{4})">', shared_text))) == 24
    assert len(set(re.findall(r'<include name="LM_Order_(\d{4})">', settings_text))) == 24
    assert len(set(re.findall(r'<include name="LM_OrderCircles_(\d{4})">', settings_text))) == 24


def test_the_libraries_page_has_a_row_and_two_circles_by_place():
    rows = settings.page_rows("manage_libraries", "3142")
    assert [row["key"] for row in rows] == ["music", "movies", "radio", "series"]
    assert [row["control"] for row in rows] == [101, 102, 103, 104] and [row["right"] for row in rows] == [301, 202, 203, 204]
    assert settings.circle_ways("up", 4)[1:] == ("noop", 203, "noop") and settings.circle_ways("down", 1)[0] == 101
    assert 'LexMedia(order_library,music,down)' in settings.library_circles_xml("3142", "uhd")


def test_the_switch_for_the_side_menu_is_after_quick_jumps_and_on_when_unset():
    rows = {row["id"]: row for row in settings.page_rows("appearance")}
    assert rows["menu_libraries"]["state"] == "!Skin.HasSetting(no_menu_libraries)"
    assert rows["menu_libraries"]["control"] > rows["quick_jumps"]["control"]


def test_one_icon_per_library_type_in_menu_chips_and_picker():
    icons = shared.LIBRARY_ICONS
    assert icons == {"movies": "Movie", "cartoons": "Movie", "series": "Tv", "music": "MusicNote", "radio": "Radio", "podcasts": "Podcasts"}
    assert {name: row[1] for name, row in shared.MENU_LIBRARIES.items()} == {name: icons[name] for name in shared.MENU_LIBRARIES}
    chips = {111: "cartoons", 112: "movies", 113: "music", 114: "radio", 115: "series"}
    assert {chip: home.CHIPS[chip][1] for chip in chips} == {chip: icons[name] for chip, name in chips.items()}
    assert [row[2] for row in music.LIBRARIES] == [icons[name] for name in ("cartoons", "movies", "music", "radio", "series")]
    for name in ("Radio", "Podcasts"):
        assert name in assemble.icons()


def test_the_libraries_entry_gives_way_to_the_libraries_in_the_menu(skin_built):
    includes = ET.parse(skin_built / "uhd/Includes_LexMedia_Shared.xml")
    variants = [variant for variant in includes.findall("include") if variant.get("name", "").startswith("LM_MenuLibs_")]
    assert len(variants) == 24
    for variant in variants:
        digits = variant.get("name").rsplit("_", 1)[1]
        items = {param_of(item, "id"): item for item in variant.iter("include") if item.get("content") == "LM_MenuItem"}
        params = {key: {param.get("name"): param.text for param in item.findall("param")} for key, item in items.items()}
        entry = params["9003"]
        assert entry["visible"] == "Skin.HasSetting(no_menu_libraries)" and entry["icon"] == "VideoLibrary" and entry["down"] == "9005"
        assert (entry["downif"], entry["downto"]) == ("$EXP[lm_menu_live_tv]", "9004")
        assert (entry["d1if"], entry["d1to"]) == ("$EXP[lm_menu_favourites]", "9007")
        first = [(f"$EXP[lm_menulib_{name}]", str(ident)) for name, ident, *_ in shared.menu_libraries(digits)]
        for above in ("9001", "9002"):
            ways = [(params[above][f"d{n}if"], params[above][f"d{n}to"]) for n in range(1, 9) if f"d{n}if" in params[above]]
            assert ways == [*first, ("$EXP[lm_menu_libs] + $EXP[lm_menu_live_tv]", "9004"),
                            ("$EXP[lm_menu_libs] + $EXP[lm_menu_favourites]", "9007"), ("$EXP[lm_menu_libs]", "9005")]
            assert params[above]["down"] == "9003"
        assert (params["9001"]["downif"], params["9001"]["downto"]) == ("Player.HasAudio", "9002")
        for name, ident, *_ in shared.menu_libraries(digits):
            assert params[str(ident)]["up"] == "9001" and (params[str(ident)]["u6if"], params[str(ident)]["u6to"]) == ("Player.HasAudio", "9002")
        search = params["9005"]
        assert (search["u7if"], search["u7to"], search["u8if"], search["u8to"]) == ("$EXP[lm_menu_libs] + Player.HasAudio", "9002", "$EXP[lm_menu_libs]", "9001")
        assert search["up"] == "9003" and params["9004"]["label"] == "$LOCALIZE[31942]"
        assert params["9024"]["click"] == "NotifyAll(script.lexmedia,radio)"
        assert params["9004"]["click"] == "NotifyAll(script.lexmedia,live_tv)"


def test_up_and_down_follow_every_visible_side_menu_entry(skin_built):
    for canvas in ("xml", "uhd"):
        includes = ET.parse(skin_built / canvas / "Includes_LexMedia_Shared.xml")
        template = includes.find("include[@name='LM_MenuItem']")
        defaults = {p.get("name"): p.text for p in template.findall("param")}
        # Follow the actions in the order Kodi sees them, including the final unconditional target.
        directions = {}
        for direction in ("up", "down"):
            actions = template.findall(f".//on{direction}")
            directions[direction] = [(a.get("condition", "")[7:-1], a.text[7:-1]) for a in actions if a.text.startswith("$PARAM[")]

        for digits in shared.orders():
            variant = includes.find(f"include[@name='LM_MenuLibs_{digits}']")
            entries = {}
            for item in variant.iter("include"):
                if item.get("content") == "LM_MenuItem":
                    params = defaults | {p.get("name"): p.text for p in item.findall("param")}
                    entries[params["id"]] = params
            libraries = shared.menu_libraries(digits)
            for shortcuts, live_tv, favourites, audio in product((False, True), repeat=4):
                for mask in range(1 << len(libraries) if shortcuts else 1):
                    shown = {"true": True, "false": False, "Player.HasAudio": audio, "Skin.HasSetting(no_menu_libraries)": not shortcuts,
                             "$EXP[lm_menu_libs]": shortcuts, "$EXP[lm_menu_live_tv]": live_tv, "$EXP[lm_menu_favourites]": favourites}
                    for i, (name, *_) in enumerate(libraries):
                        shown[f"$EXP[lm_menulib_{name}]"] = bool(mask & (1 << i))
                    visible = [key for key, entry in entries.items() if shown[entry["visible"]]]
                    for upper, lower in zip(visible, visible[1:]):
                        for key, direction, expected in ((upper, "down", lower), (lower, "up", upper)):
                            entry = entries[key]
                            target = next(entry[to] for condition, to in directions[direction]
                                          if not condition or all(shown[part] for part in entry[condition].split(" + ")))
                            assert target == expected, (canvas, digits, visible, key, direction)


def test_radio_opened_through_libraries_marks_libraries():
    text = (ROOT / "src/areas/shared/includes.xml").read_text()
    section = text.split('<expression name="lm_section_9003">')[1].split("</expression>")[0]
    assert "Window.IsActive(radiochannels)" in section and "Skin.HasSetting(no_menu_libraries)" in section
    tv = text.split('<expression name="lm_section_9004">')[1].split("</expression>")[0]
    assert "Window.IsActive(tvchannels)" in tv and "radiochannels" not in tv


def param_of(item, name):
    return next(param.text for param in item.findall("param") if param.get("name") == name)


def test_the_favourites_switch_is_after_the_side_menu_switch_and_off_when_unset():
    rows = {row["id"]: row for row in settings.page_rows("appearance")}
    assert rows["menu_favourites"]["state"] == "Skin.HasSetting(menu_favourites)"
    assert rows["menu_favourites"]["click"] == "Skin.ToggleSetting(menu_favourites)"
    assert rows["menu_favourites"]["control"] > rows["menu_libraries"]["control"]


def test_the_favourites_entry_stands_before_search_in_every_order(skin_built):
    includes = ET.parse(skin_built / "uhd/Includes_LexMedia_Shared.xml")
    variants = [variant for variant in includes.findall("include") if variant.get("name", "").startswith("LM_MenuLibs_")]
    assert len(variants) == 24
    for variant in variants:
        items = [{param.get("name"): param.text for param in item.findall("param")} for item in variant.iter("include") if item.get("content") == "LM_MenuItem"]
        ids = [item["id"] for item in items]
        assert ids.index("9007") == ids.index("9005") - 1
        entry, search = items[ids.index("9007")], items[ids.index("9005")]
        assert entry["visible"] == "$EXP[lm_menu_favourites]" and entry["click"] == "ActivateWindow(favouritesbrowser)"
        assert (entry["up"], entry["down"]) == ("9003", "9005")
        assert (entry["u6to"], entry["u7to"]) == ("9002", "9001")
        assert (search["upif"], search["upto"]) == ("$EXP[lm_menu_favourites]", "9007")
        for item in items:
            if item["id"].startswith("902"):
                assert (item["d7if"], item["d7to"]) == ("$EXP[lm_menu_favourites]", "9007")


def test_favourites_is_a_section_with_the_side_menu_and_music_cards(skin_built):
    for canvas in ("xml", "uhd"):
        window = ET.parse(skin_built / canvas / "MyFavourites.xml").getroot()
        assert window.findtext("defaultcontrol") == "50" and window.findtext("views") == "50"
        assert any(item.get("content") == "LM_SideMenu" for item in window.iter("include"))
        panel = window.find(".//control[@id='50']")
        assert panel.get("type") == "panel"
        assert sorted(item.get("content") for item in panel.findall("include")) == [f"LM_MusicGrid_{d}" for d in range(1, 6)]
        assert [action.text for action in panel.findall("onleft")][-1] == "9000"
    shared_text = (skin_built / "uhd/Includes_LexMedia_Shared.xml").read_text()
    assert '<expression name="lm_section_9007">Window.IsActive(favouritesbrowser) + $EXP[lm_menu_favourites]</expression>' in shared_text


def test_empty_favourites_show_the_message_instead_of_the_parent_item(skin_built):
    """With no favourites Kodi still lists a ".." item: the panel fades out while the message shows, and stays focusable."""
    for canvas in ("xml", "uhd"):
        window = ET.parse(skin_built / canvas / "MyFavourites.xml").getroot()
        panel = window.find(".//control[@id='50']")
        message = next(group for group in window.iter("control") if group.get("type") == "group" and any(label.findtext("label") == "$LOCALIZE[31945]" for label in group.findall("control")))
        hidden = [node.get("condition") for node in panel.findall("animation") if node.text == "Conditional"]
        assert hidden == [message.findtext("visible")]
        assert panel.find("visible") is None
