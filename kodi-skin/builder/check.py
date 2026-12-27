"""Faults Kodi would only log or hide: broken XML, names and files that do not exist, focus that leads nowhere."""
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from lexmedia import languages

from .fontmetrics import load
from .tokens import ROOT

NAVIGATION = ("onup", "ondown", "onleft", "onright")
KODI_FONT = "arial.ttf"
OUR_LANGUAGES = tuple(languages.FOLDERS.values())
FOCUSABLE = ("button", "radiobutton", "list", "panel", "slider")
NAME = r"\$%s\[([\w.]+)"


def stuck(tree, in_grouplists=frozenset()):
    """Kodi follows only a control's own directions; a grouplist gives them to its direct children alone.
    An include in in_grouplists is only ever used directly in a grouplist, so the controls it defines get them too."""
    parents = {child: parent for parent in tree.iter() for child in parent}
    for node in tree.iter("control"):
        if node.get("type") not in FOCUSABLE or not node.get("id"):
            continue
        missing = [tag for tag in NAVIGATION if node.find(tag) is None]
        above = parents.get(node)
        if above is not None and above.tag == "definition" and parents[above].get("name") in in_grouplists:
            continue
        if missing and (above is None or above.get("type") != "grouplist"):
            yield node.get("id"), missing


def only_in_grouplists(trees):
    """The includes whose every use sits directly in a grouplist."""
    places = {}
    for tree in trees:
        parents = {child: parent for parent in tree.iter() for child in parent}
        for use in tree.iter("include"):
            name = use.get("content") or (use.text or "").strip()
            if name and not use.get("name"):
                places.setdefault(name, set()).add(parents[use].get("type") if use in parents else None)
    return frozenset(name for name, kinds in places.items() if kinds == {"grouplist"})


def our_files(skin):
    windows = {file.name for file in ROOT.glob("src/areas/*/windows/*.xml")}
    return [file for file in sorted((skin / "xml").glob("*.xml")) if file.name in windows or "LexMedia" in file.name]


def missing_glyphs(skin):
    """Every character of our texts and labels must be in our font: Kodi draws an empty box for one that is not."""
    glyphs = load(skin / "fonts/LexMediaSans-Bold.ttf").glyphs.keys() & load(skin / "fonts/LexMediaSans-Regular.ttf").glyphs.keys()
    for file in sorted(skin.glob("language/*/strings.po")):
        for number, english, other in re.findall(r'msgctxt "#(\d+)"\nmsgid "(.*)"\nmsgstr "(.*)"', file.read_text()):
            if lost := {char for char in english + other if ord(char) not in glyphs} - {"\n"}:
                yield f"{file.parent.name}: string {number} has {''.join(sorted(lost))}, which the font does not have"
    for file in our_files(skin):
        for label in re.findall(r"<label>([^<]*)</label>", file.read_text()):
            if lost := {char for char in label if ord(char) not in glyphs}:
                yield f"xml/{file.name}: a label has {''.join(sorted(lost))}, which the font does not have"


def given_twice(trees):
    """Kodi keeps the first of a name and says nothing of the others."""
    names = Counter((kind, node.get("name")) for tree in trees for kind in ("variable", "expression", "constant", "include") for node in tree.iter(kind) if node.get("name"))
    return [f"{kind} {name} is there twice" for (kind, name), count in sorted(names.items()) if count > 1]


def custom_ids(trees):
    """Kodi refuses a custom window whose id another one has, and writes that to its log."""
    seen = {}
    for file, tree in trees.items():
        if file.name.lower().startswith("custom"):
            number = tree.get("id") or tree.findtext("id")
            place = f"xml/{file.name}"
            if number in seen:
                yield f"{place}: window {number} is already {seen[number]}"
            seen.setdefault(number, place)


def ids_of(tree, includes, seen=()):
    """Ids of a window and of everything it includes."""
    ids = {node.get("id") for node in tree.iter() if node.get("id")}
    ids |= {node.text.strip() for node in tree.iter("param") if node.get("name") in ("id", "group") and node.text}
    for node in tree.iter("include"):
        name = node.get("content") or (node.text or "").strip()
        if name in includes and name not in seen:
            ids |= ids_of(includes[name], includes, (*seen, name))
    return ids


def window_faults(skin, tree, includes, in_grouplists=frozenset()):
    """What only our own windows are held to."""
    for node in tree.iter("control"):
        if node.get("type") in ("button", "radiobutton", "list", "panel") and not node.get("id"):
            yield f"a {node.get('type')} without an id: the pointer gives it the focus and the remote cannot leave it"
    for control, directions in stuck(tree, in_grouplists):
        yield f"{control} does not say where {', '.join(directions)} lead"
    for node in tree.iter("control"):
        for direction in NAVIGATION:
            ways = [way for way in node.findall(direction) if (way.text or "").strip().isdigit()]
            if any(not way.get("condition") for way in ways[:-1]):
                yield f"{node.get('id')}: {direction} has a way after one without a condition, and Kodi takes the first that holds"
    for node in tree.iter("param"):
        if node.get("name") == "icon" and node.text.isalnum() and not (skin / f"media/lexmedia/icons/{node.text}.png").exists():
            yield f"no texture lexmedia/icons/{node.text}.png"
    if tree.tag != "window":
        return
    ids = ids_of(tree, includes)
    for node in tree.iter():
        value = (node.text or "").strip()
        if (node.tag in NAVIGATION or node.get("name") in ("up", "down", "prev", "next")) and value.isdigit() and value not in ids:
            yield f"{node.tag} leads to {value}, which is not there"
    for use in tree.iter("include"):
        given = {param.get("name") for param in use.findall("param")}
        for usual in includes[use.get("content")].findall("param") if use.get("content") in includes else ():
            value = (usual.text or "").strip()
            if usual.get("name") in ("up", "down", "prev", "next") and usual.get("name") not in given and value.isdigit() and value not in ids:
                yield f"{use.get('content')} leaves {usual.get('name')} at {value}, which is not there"


def name_faults(skin, text, tree, defined, strings):
    """Names that lead nowhere; stock files are held to this as well."""
    for texture in set(re.findall(r"lexmedia/[\w/]+\.png", text)):
        if not (skin / "media" / texture).exists():
            yield f"no texture {texture}"
    for kind, key in (("variable", "VAR"), ("expression", "EXP")):
        for name in sorted(set(re.findall(NAME % key, text)) - defined[kind]):
            if not any(full.startswith(name) and f"{name}$PARAM" in text for full in defined[kind]):
                yield f"no {kind} {name}"
    for number in sorted(set(re.findall(r"\$LOCALIZE\[(31\d{3})\]", text)) - strings):
        yield f"no string {number}"
    for node in tree.iter():
        value = (node.text or "").strip()
        if node.tag == "include" and not node.get("file"):
            name = node.get("content") or value
            if name and "$" not in name and name not in defined["include"]:
                yield f"no include {name}"
        if node.tag == "font" and value and "$" not in value and value not in defined["font"]:
            yield f"no font {value}"
        colour = node.get("colordiffuse") or (value if node.tag.endswith("color") else "")
        if colour.startswith("lm_") and colour not in defined["colour"]:
            yield f"no colour {colour}"


def faults(skin):
    skin, found, trees = Path(skin), [], {}
    for file in sorted((skin / "xml").glob("*.xml")):
        try:
            trees[file] = ET.parse(file).getroot()
        except ET.ParseError as problem:
            found.append(f"xml/{file.name}: {problem}")
    defined = {kind: {node.get("name") for tree in trees.values() for node in tree.iter(kind) if node.get("name")}
               for kind in ("variable", "expression", "include")}
    includes = {node.get("name"): node for tree in trees.values() for node in tree.iter("include") if node.get("name")}
    found += given_twice(trees.values())
    in_grouplists = only_in_grouplists(trees.values())
    font_tree = trees[skin / "xml/Font.xml"]
    defined["font"] = {node.text for node in font_tree.iter("name")}
    defined["colour"] = {node.get("name") for node in ET.parse(skin / "colors/defaults.xml").getroot()}
    for name in sorted({node.text for node in font_tree.iter("filename")}):
        if not (skin / "fonts" / name).exists() and name != KODI_FONT:
            found.append(f"xml/Font.xml: no font file {name}")
    strings = None
    for file in sorted(skin.glob("language/*/strings.po")):
        held = set(re.findall(r'msgctxt "#(\d+)"', file.read_text()))
        strings = held if strings is None else strings & held if file.parent.name.endswith(OUR_LANGUAGES) else strings
    ours = {file.name for file in our_files(skin)}
    found += custom_ids(trees)
    found += missing_glyphs(skin)
    for file, tree in trees.items():
        place, text = f"xml/{file.name}", file.read_text()
        found += [f"{place}: {fault}" for fault in name_faults(skin, text, tree, defined, strings)]
        if file.name in ours:
            if left := re.findall(r"\{\{|\}\}|<repeat|<set ", text):
                found.append(f"{place}: unfilled {left[0]}")
            found += [f"{place}: {fault}" for fault in window_faults(skin, tree, includes, in_grouplists)]
    return found
