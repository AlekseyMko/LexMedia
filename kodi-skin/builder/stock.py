"""Theme the native Kodi windows that borrow their layout from the stock skin."""
import xml.etree.ElementTree as ET

import numpy as np

from . import shapes


UNTOUCHED = {"SettingsScreenCalibration.xml", "Pointer.xml", "SlideShow.xml", "Custom_1104_Fanart.xml"}
TEXTURES = {
    "lists/focus.png": ("xml/ring12", "lm_focusFill", 18),
    "lists/panel.png": ("xml/box12", "lm_surface", 18),
    "lists/panel-mediamenu.png": ("xml/box12", "lm_surface", 18),
    "dialogs/dialog-bg.png": ("xml/box12", "lm_surface", 18),
    "dialogs/dialog-bg-nobo.png": ("xml/box12", "lm_surface", 18),
    "buttons/button-fo.png": ("stock/action_focus", "lm_focusFill", 35),
    "buttons/dialogbutton-fo.png": ("stock/action_focus", "lm_focusFill", 35),
    "buttons/button-nofo.png": ("stock/action_rest", "lm_surfaceHigh", 35),
    "buttons/dialogbutton-nofo.png": ("stock/action_rest", "lm_surfaceHigh", 35),
    "buttons/button-alt-nofo.png": ("stock/action_rest", "lm_surfaceHighest", 35),
    "buttons/roundbutton-fo.png": ("circle", "lm_primaryRest", None),
    "osd/fullscreen/buttons/button-fo.png": ("circle", "lm_primaryRest", None),
    "frame/InfoBar.png": ("stock/chrome", "lm_background", None),
    "dialogs/separator-grey.png": ("white", "lm_outline", None),
    "dialogs/close.png": ("icons/Close", "lm_text", None),
}
TEXTURE_TAGS = {"texture", "texturefocus", "texturenofocus", "alttexturefocus", "alttexturenofocus"}


def action_texture(focused):
    size, padding, radius = 80, 10, 25
    inner = shapes.rounded(size - 2 * padding, size - 2 * padding, radius)
    if focused:
        inner = np.maximum(shapes.ring(*inner.shape, radius, 3), inner * 0.10)
    return shapes.tinted(np.pad(inner, padding))


def textures():
    chrome = shapes.ramp(128, [(0, 1), (0.62, 1), (1, 0)])[:, None].repeat(4, 1)
    return {"stock/chrome": shapes.tinted(chrome), "stock/action_rest": action_texture(False),
            "stock/action_focus": action_texture(True)}


def texture(node, path, colour, border=None):
    node.text = f"lexmedia/{path}.png"
    node.set("colordiffuse", colour)
    if border is None:
        node.attrib.pop("border", None)
    else:
        node.set("border", str(border))


def shared_chrome(root):
    root.find("include[@name='BreadcrumbsLabel']/font").text = "lm_header"
    metadata = root.find("include[@name='TopBar']/.//control[@id='18900']")
    ET.SubElement(metadata, "font").text = "lm_caption"
    ET.SubElement(metadata, "textcolor").text = "lm_textMuted"
    dialog = root.find("include[@name='DialogBackgroundCommons']")
    header = dialog.find(".//control[@id='$PARAM[header_id]']")
    header.find("font").text = "lm_header"
    header.find("shadowcolor").text = "text_shadow"
    for tag in ("textureradioofffocus", "textureradioonfocus", "textureradiooffnofocus", "textureradioonnofocus"):
        for node in dialog.iter(tag):
            texture(node, "icons/Close", "lm_text" if tag.endswith("offfocus") or tag.endswith("onfocus") else "lm_textMuted")


def side_menu(root):
    items = root.find("include[@name='MediaMenuItemsCommon']")
    for tag in ("texturefocus", "alttexturefocus"):
        texture(items.find(tag), "xml/pill40", "lm_primaryRest", 30)
    items.find("textoffsetx").text = "30"
    heading = root.find("include[@name='MediaMenuLabelCommon']")
    heading.find("font").text = "lm_caption"
    heading.find("textcolor").text = "lm_textMuted"
    heading.find("textoffsetx").text = "30"


def style(xml):
    for file in sorted(xml.glob("*.xml")):
        if file.name in UNTOUCHED:
            continue
        tree = ET.parse(file, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
        root = tree.getroot()
        before = ET.tostring(root)
        for node in root.iter():
            if node.tag in TEXTURE_TAGS and node.text in TEXTURES:
                path, colour, border = TEXTURES[node.text]
                if node.get("colordiffuse") == "button_alt_focus":
                    colour = "lm_accent"
                texture(node, path, colour, border)
            elif node.tag == "textcolor" and node.text == "button_focus":
                node.text = "lm_accent"
        if file.name == "Includes.xml":
            shared_chrome(root)
        elif file.name == "Includes_MediaMenu.xml":
            side_menu(root)
        elif file.name == "Defaults.xml":
            for name in ("label", "fadelabel", "button", "togglebutton", "textbox", "radiobutton", "edit"):
                root.find(f"default[@type='{name}']/font").text = "lm_body"
            for name in ("button", "radiobutton", "edit", "spincontrolex", "sliderex"):
                root.find(f"default[@type='{name}']/textoffsetx").text = "20"
        if ET.tostring(root) != before:
            tree.write(file, encoding="UTF-8", xml_declaration=True)
