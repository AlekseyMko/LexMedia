import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(ROOT))

KEPT_IDS = {
    "DialogSelect": {1, 3, 5, 6, 7, 8},
    "DialogConfirm": {1, 9, 10, 11, 12, 20},
    "DialogSettings": {2, 5, 7, 8, 9, 11, 12, 13, 14, 28, 29, 30},
    "DialogSlider": {10, 11, 12, 13, 14},
    "DialogNumeric": {1, 4, 10, 19, 21, 23},
    "DialogKeyboard": {300, 301, 311, 312, 100, 132, 8, 32},
    "DialogNotification": {400, 401, 402},
    "DialogColorPicker": {1, 6, 7},
    "DialogTextViewer": {1, 5, 1000},
    "DialogButtonMenu": {9000},
    "SettingsCategory": {2, 3, 5, 6, 10, 20},
    "DialogAddonSettings": {2, 3, 5, 6, 10, 20, 28, 29, 30},
    "DialogExtendedProgressBar": {30, 31, 32},
}


@pytest.fixture(scope="module")
def skin(skin_built):
    return skin_built


def test_versions_guards_only_the_running_skin(skin):
    root = ET.parse(skin / "xml" / "DialogAddonInfo.xml")
    pills = {p.findtext("param[@name='id']"): p for p in root.findall(".//include[@content='LM_Pill']")}
    matches = "String.IsEqual(ListItem.Property(Addon.ID),skin.lexmedia)"
    assert pills["14"].findtext("param[@name='visible']") == "!" + matches
    guarded = pills["5014"]
    assert guarded.findtext("param[@name='visible']") == matches
    assert guarded.findtext("param[@name='label']") == pills["14"].findtext("param[@name='label']")
    assert guarded.findtext("param[@name='onclick']") == "Notification($LOCALIZE[24069],$LOCALIZE[31791],6000)"
    for control in ("8", "10", "12"):
        assert pills[control].find("param[@name='visible']") is None


def test_install_guards_only_the_running_skin(skin):
    """The entry of the running skin in the list of another repository: Kodi 21.3 crashed there in 5 of 7 tries. The same button uninstalls and updates."""
    root = ET.parse(skin / "xml" / "DialogAddonInfo.xml")
    pills = {p.findtext("param[@name='id']"): p for p in root.findall(".//include[@content='LM_Pill']")}
    installs = "String.IsEqual(ListItem.Property(Addon.ID),skin.lexmedia) + String.IsEqual(Control.GetLabel(6),$LOCALIZE[24038])"
    assert pills["6"].findtext("param[@name='visible']") == f"![{installs}]"
    guarded = pills["5006"]
    assert guarded.findtext("param[@name='visible']") == installs
    assert guarded.findtext("param[@name='label']") == "$LOCALIZE[24038]"
    assert guarded.findtext("param[@name='onclick']") == "Notification($LOCALIZE[24038],$LOCALIZE[31791],6000)"


def test_the_guarded_install_gets_the_focus_that_kodi_gives_to_the_hidden_one(skin):
    """The dialog stays in the memory with the label of the last time, so 6 is hidden from the start when it opens again, and Kodi drops the focus."""
    timer = next(node for node in ET.parse(skin / "xml/Timers.xml").iter("timer") if node.findtext("name") == "lm_install_guard")
    lost = "!ControlGroup(9000).HasFocus + !Control.HasFocus(5000) + !Control.HasFocus(50)"
    pointer = ET.parse(skin / "xml/Includes_LexMedia_Shared.xml").findtext("expression[@name='lm_pointer']")
    assert timer.findtext("start") == f"Window.IsActive(addoninformation) + Control.IsVisible(5006) + ![{pointer}] + {lost}", "a pointer beside the buttons leaves none with the focus"
    assert [node.text for node in timer.findall("onstart")] == ["SetFocus(5006)"]


@pytest.mark.parametrize("window", sorted(KEPT_IDS))
def test_a_window_keeps_the_controls_kodi_expects(skin, window):
    text = (skin / "xml" / f"{window}.xml").read_text()
    ids = {int(number) for number in re.findall(r'<control[^>]* id="(\d+)"', text)}
    ids |= {int(number) for number in re.findall(r'<param name="id">(\d+)</param>', text)}
    assert KEPT_IDS[window] <= ids, KEPT_IDS[window] - ids


@pytest.mark.parametrize("window, key", [("DialogNumeric", "23"), ("DialogKeyboard", "8")])
def test_backspace_is_a_sign_and_not_squeezed(skin, window, key):
    button = ET.parse(skin / "xml" / f"{window}.xml").find(f".//control[@id='{key}']")
    signs = {button.findtext(f"textureradio{state}{focus}") for state in ("on", "off") for focus in ("focus", "nofocus")}
    assert signs == {"lexmedia/icons/Backspace.png"} and button.find("label") is None
    width, height, left, top = (float(button.findtext(name)) for name in ("radiowidth", "radioheight", "radioposx", "radioposy"))
    assert width == height
    assert abs(left * 2 + width - float(button.findtext("width"))) <= 1 and abs(top * 2 + height - float(button.findtext("height"))) <= 1
    assert (skin / "media/lexmedia/icons/Backspace.png").exists()


def test_the_buttons_below_the_number_pad_keep_one_height(skin):
    window = ET.parse(skin / "xml" / "DialogNumeric.xml")
    done = next(node for node in window.iter("include") if node.get("content") == "LM_Pill")
    assert window.find(".//control[@id='23']").find("animation") is None
    assert done.find("param[@name='grows']").text == "false"
    pill = ET.parse(skin / "xml" / "Includes_LexMedia_Dialogs.xml").find("include[@name='LM_Pill']")
    assert pill.find("param[@name='grows']").text == "true"
    assert pill.find(".//animation").get("condition").startswith("$PARAM[grows] + ")


def test_the_old_number_is_grey_until_one_is_typed(skin):
    window = ET.parse(skin / "xml" / "DialogNumeric.xml")
    typed = window.find(".//control[@id='4']")
    old = next(node for node in window.iter("control") if node.findtext("label") == "$INFO[Window(home).Property(lm.number)]")
    assert old.findtext("visible") == "String.IsEmpty(Control.GetLabel(4))"
    assert old.findtext("textcolor") == "$VAR[LM_SheetMuted]" != typed.findtext("textcolor")
    assert [old.findtext(name) for name in ("left", "top", "width", "height", "font")] == [typed.findtext(name) for name in ("left", "top", "width", "height", "font")]


def test_the_background_progress_stays_while_the_volume_is_shown(skin):
    """Kodi keeps the volume bar open for as long as the sound is muted."""
    assert ET.parse(skin / "xml" / "DialogExtendedProgressBar.xml").find(".//visible") is None


def test_reboot_to_android_requires_an_android_partition(skin):
    import xml.etree.ElementTree as ET

    menu = ET.parse(skin / "xml" / "DialogButtonMenu.xml")
    item = next(node for node in menu.iter("item") if node.findtext("label") == "$LOCALIZE[31790]")
    assert item.findtext("visible") == 'System.PathExist("/dev/system") | System.PathExist("/dev/userdata") | System.PathExist("/dev/data")'


def test_the_stock_pictures_are_drawn_again(skin):
    for name in ("buttons/button-fo.png", "buttons/dialogbutton-nofo.png", "lists/focus.png", "buttons/radio-button-on.png"):
        assert (skin / "media" / name).read_bytes()[:4] == b"\x89PNG"
    assert (skin / "media/buttons/radio-button-on.png").stat().st_size != (ROOT / "src/estuary/media/buttons/radio-button-on.png").stat().st_size


def test_no_dialog_names_plezy(skin):
    for file in skin.rglob("*.xml"):
        assert "plezy" not in file.read_text().lower(), file


def test_a_notification_is_centered_at_every_text_width(skin):
    import xml.etree.ElementTree as ET

    root = ET.parse(skin / "xml" / "DialogNotification.xml").getroot()
    row = next(g for g in root.iter("control") if g.find("control[@id='403']") is not None)
    pill = row.find("control[@id='403']")
    frame = root.find("controls/control")
    assert row.get("type") == "grouplist"
    assert row.findtext("orientation") == "horizontal"
    assert row.findtext("align") == "center"
    assert row.findtext("left") == "0"
    assert row.findtext("width") == frame.findtext("width")
    assert pill.find("centerleft") is None and pill.find("left") is None
    assert pill.findtext("width") == "auto"


def test_a_pill_leaves_left_and_right_to_its_grouplist(skin):
    """Kodi keeps an empty <onleft> as an action, and a grouplist then no longer gives its own: Left from the keyboard's buttons led nowhere."""
    import xml.etree.ElementTree as ET

    includes = ET.parse(skin / "xml" / "Includes_LexMedia_Dialogs.xml").getroot()
    pill = includes.find("include[@name='LM_Pill']/definition/control")
    assert pill.find("onleft") is None and pill.find("onright") is None
    keys = ET.parse(skin / "xml" / "DialogKeyboard.xml").getroot()
    assert keys.find(".//control[@id='95200']").findtext("onleft") == "78500"


def test_minimize_is_not_offered_where_kodi_has_no_desktop_behind_it(skin):
    from builder.areas import settings as pages

    menu = ET.parse(skin / "xml" / "DialogButtonMenu.xml")
    item = next(node for node in menu.iter("item") if node.findtext("label") == "$LOCALIZE[13014]")
    systems = [row["visible"] for row in pages.page_rows("advanced") if row["id"] in ("advanced_coreelec", "advanced_libreelec")]
    assert len(systems) == 2
    assert item.findtext("visible") == " + ".join(f"!{shown}" for shown in systems)
