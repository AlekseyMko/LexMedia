"""Text and icons take their colour from the theme. A colour that is written down is the same in every theme, so it may stand only
where the ground is the same too: a video, a picture, a dark circle of its own."""
import re
import xml.etree.ElementTree as ET

import pytest

FIXED = re.compile(r"(?!00)[0-9A-F]{8}")
INK_TAGS = ("textcolor", "focusedcolor", "selectedcolor", "disabledcolor")
SAME_GROUND = {
    "LM_FullCardText": "the dark fade over a card",
    "LM_GenreLayout": "the coloured tile of a genre",
    "LM_Episodes": "the number on the fade over an episode's picture, and the icon on its dark circle",
    "LM_MusicRow": "the bars on the darkened cover of the playing song",
    "LM_MusicGrid": "the same",
    **dict.fromkeys(("LM_QueueRows_below", "LM_QueueRows_beside"), "the same"),
    "DialogPVRChannelGuide": "the same",
    "DialogPVRChannelsOSD": "the same",
    "Custom_1141_LexMediaPage": "the icons on the dark circles of a title's page",
    "DialogVideoInfo": "the same",
    "LM_WatchedInk": "the same",
    "LM_MenuName": "a dark ground of its own",
    "LM_Sheet": "a sheet over a video; elsewhere it takes the theme's colours",
    **dict.fromkeys(("LM_InfoLine", "LM_TvBanner", "LM_Prompt", "LM_PlayerColour", "LM_RowInk", "LM_RowMuted", "Custom_1131_LexMediaPanel", "DialogFullScreenInfo",
                     "DialogPlayerProcessInfo", "DialogSeekBar", "DialogVolumeBar", "VideoFullScreen", "VideoOSD", "VideoOSDBookmarks"), "over a video"),
}
ESTUARYS_OWN = ("MyGames", "MyPics", "BottomBar", "ListThumbInfoPanel", "RepeatButtonColordiffuseVar")


def inks(node, place):
    """Every ink of the skin with the include, the variable or the window it stands in."""
    for child in node:
        name, text = child.get("name") or "", (child.text or "").strip()
        here = re.sub(r"_\d+$", "", name) if child.tag in ("include", "variable") and name else place
        if child.tag in INK_TAGS or child.tag == "value" and re.search("Ink|Colour|Muted|Faint", here):
            yield here, text
        elif child.tag == "param" and name.endswith("ink"):
            yield here, child.get("value") or text
        elif "/icons/" in text and child.get("colordiffuse") and not text.endswith("/SetPerson.png"):  # the person on the violet circle of the profile
            yield here, child.get("colordiffuse")
        yield from inks(child, here)


@pytest.fixture(scope="module")
def windows(skin_built):
    """Without the lines that show a theme in the settings: each stands on the ground of that theme."""
    strings = (skin_built / "language/resource.language.en_gb/strings.po").read_text(encoding="utf-8")
    sample = f"$LOCALIZE[{re.search(r'#([0-9]+)[^#]*?msgid .This is how it looks.', strings)[1]}]"
    roots = {path.stem: ET.parse(path).getroot() for path in sorted((skin_built / "xml").glob("*.xml"))}
    for group in [group for root in roots.values() for group in root.iter()]:
        for control in [control for control in group.findall("control") if control.findtext("label") == sample]:
            group.remove(control)
    return roots


def test_ink_that_no_theme_changes_stands_only_on_a_ground_that_no_theme_changes(windows):
    fixed = {re.sub(r"^LM_Sheet\w+$", "LM_Sheet", place) for stem, root in windows.items() for place, colour in inks(root, stem) if FIXED.fullmatch(colour)}
    assert fixed - {*SAME_GROUND, *ESTUARYS_OWN} == set()


def test_the_colours_of_a_row_over_a_video_stay_over_a_video(windows):
    users = {stem for stem, root in windows.items() for node in root.iter() for text in (node.text or "", *node.attrib.values()) if re.search(r"\$VAR\[LM_Row(Fill|Ink|Muted)\]", text)}
    assert users and {SAME_GROUND.get(stem) for stem in users} == {"over a video"}, users


def test_the_name_of_a_season_takes_its_ink_from_the_theme(windows):
    buttons = [button for root in windows.values() for button in root.iter("control") if button.get("type") == "button" and (button.findtext("label") or "").startswith("$VAR[LM_Season_")]
    assert buttons
    assert {re.sub(r"\d+", "", button.findtext("textcolor")) for button in buttons} == {"$VAR[LM_SeasonInk_]"}


def ground_and_ink(root):
    """The colour of every round ground and of the icon that lies on it."""
    for button in root.iter("include"):
        given = {param.get("name"): param.get("value") or param.text for param in button.findall("param")}
        if button.get("content") == "LM_RoundButton" and "rest" in given:
            yield given["rest"], given.get("rest_ink", "lm_text")
    for group in root.iter():
        textures = [texture for control in group.findall("control") for texture in control.findall("texture")]
        for ground, icon in zip(textures, textures[1:]):
            if ground.text == "lexmedia/circle.png" and "/icons/" in (icon.text or ""):
                yield ground.get("colordiffuse"), icon.get("colordiffuse")


def test_an_icon_on_a_dark_circle_is_light_in_every_theme(windows):
    pairs = {pair for root in windows.values() for pair in ground_and_ink(root)}
    assert {ink for ground, ink in pairs if ground.endswith("1F1F1F")} == {"FFEDEDED"}
    assert {ink for ground, ink in pairs if ground == "$VAR[LM_WatchedRest]"} == {"$VAR[LM_WatchedInk]"}


@pytest.mark.parametrize("place", ["LM_FileRows", "LM_DetailRows", "FileBrowser"])
def test_kodis_own_white_icons_take_the_ink_of_their_row(windows, place):
    """Kodi draws DefaultFolder.png and its kin in white; the picture of a file or an add-on keeps its colours."""
    root = windows.get(place) or next(node for tree in windows.values() for node in tree.findall("include") if node.get("name") == place)
    layouts = [layout for kind in ("itemlayout", "focusedlayout") for layout in root.iter(kind)]
    drawn = [{control.findtext("visible"): control.find("texture").get("colordiffuse") for control in layout.findall("control") if control.findtext("texture") == "$INFO[ListItem.Icon]"} for layout in layouts]
    drawn = [(layout, icons) for layout, icons in zip(layouts, drawn) if icons]
    assert len(drawn) == 2
    for layout, icons in drawn:
        ink = next(layout.iter("textcolor")).text
        assert icons == {"String.StartsWith(ListItem.Icon,Default)": ink, "!String.IsEmpty(ListItem.Icon) + !String.StartsWith(ListItem.Icon,Default)": None}
