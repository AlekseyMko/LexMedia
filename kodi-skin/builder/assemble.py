"""src + reference/tokens.json -> a Kodi skin add-on and the script add-on beside it."""
import json
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from functools import cache
from pathlib import Path

from . import areas, calls, fonts, shapes, stock as stock_style
from .areas import AREAS, collected, merged
from .fontmetrics import load
from .template import SCALE, fill
from .tokens import ROOT, tokens

sys.path.insert(0, str(ROOT / "script/resources/lib"))
from lexmedia import languages, palette, shortcuts, translations  # noqa: E402

ADDON = "skin.lexmedia"
MODIFICATION = "Modified for LexMedia on 2026-12-19."
FONT_FILES = {"Regular": "LexMediaSans-Regular.ttf", "Bold": "LexMediaSans-Bold.ttf"}
NOTO_FILES = {"Regular": "NotoSans-Regular.ttf", "Bold": "NotoSans-Bold.ttf"}  # same advances as LexMedia Sans for Latin, Cyrillic and Greek but the cursor |, and small to read
THEMES = {"oled": "defaults", "dark": "dark", "light": "light", "ember": "ember", "glacier": "glacier", "forest": "forest",
          "plum": "plum", "paper": "paper"}
STOCK_COLOURS = {"background": "background", "button_focus": "primaryRest", "dialog_tint": "surface", "primary_background": "surface",
                 "white": "text", "grey": "textMuted", "selected": "accent"}
SIX = ("background", "surface", "outline", "text", "textMuted", "accent")
ICON_SIZE = 108
FINE = 3.0
LINE = 1.362  # height of a line of Noto Sans as a share of its size
MEASURED = [*range(0x20, 0x7F), *range(0xA0, 0x250), *range(0x400, 0x530), *range(0x1E00, 0x1F00), *range(0x2010, 0x2027), 0x2116]
WIDE_FROM = 0x2E80  # the characters of the Chinese, Japanese and Korean fonts, which Noto Sans does not have


def when_spoken(code):
    if code == "en":
        return "![" + " | ".join(f"$EXP[{languages.expression_name(other)}]" for other in languages.CODES if other != "en") + "]"
    return f"String.IsEqual(System.Language,{languages.KODI_NAMES[code]})"


LANGUAGE_EXPRESSIONS = tuple((languages.expression_name(code), when_spoken(code)) for code in languages.CODES)
LANGUAGES = tuple((number, f"$EXP[{languages.expression_name(code)}]") for number, code in enumerate(languages.CODES))  # (place in languages.CODES, when it is spoken)


class BuildError(ValueError):
    pass


def text_width(text, size, spacing=0.0, bold=False):
    face = "Bold" if bold else "Regular"
    path = fonts.merged(face) if any(ord(char) >= WIDE_FROM or ord(char) == fonts.CURSOR for char in text) else ROOT / "src/fonts" / NOTO_FILES[face]
    return load(path).width(text, size) + spacing * len(text)


def said(number, language):
    """A text of ours in a language of LANGUAGES, for boxes that are as wide as their text."""
    return all_strings()[str(number)][languages.CODES[language]]


def widest(number, size, spacing=0.0, bold=False):
    return max(text_width(said(number, language), size, spacing, bold) for language, _ in LANGUAGES)


def counted_values(info, forms):
    """The values of a variable that writes a number and the word of its form: forms are the string numbers of the first, the second and the third form."""
    first, second, third = forms
    equal = f"String.IsEqual({info},%s)"

    def ends(*tails):
        return "[" + " | ".join(f"String.EndsWith({info},{tail})" for tail in tails) + "]"
    rows = [(f"{equal % 1} | [$EXP[lm_rule_zero_one] + {equal % 0}]", first),
            (f"$EXP[{languages.expression_name('ru')}] + {ends(11, 12, 13, 14)}", third),
            (f"$EXP[{languages.expression_name('ru')}] + {ends(1)}", first),
            (f"$EXP[{languages.expression_name('ru')}] + {ends(2, 3, 4)}", second),
            (f"$EXP[{languages.expression_name('ru')}]", third),
            (f"$EXP[{languages.expression_name('pl')}] + {ends(12, 13, 14)}", third),
            (f"$EXP[{languages.expression_name('pl')}] + {ends(2, 3, 4)}", second),
            (f"$EXP[{languages.expression_name('pl')}]", third),
            (f"$EXP[{languages.expression_name('cs')}] + [{' | '.join(equal % few for few in (2, 3, 4))}]", second),
            (f"$EXP[{languages.expression_name('cs')}]", third),
            ("", second)]
    return "\n".join(f'\t\t<value{f" condition={chr(34)}{condition}{chr(34)}" if condition else ""}>$INFO[{info}] $LOCALIZE[{form}]</value>' for condition, form in rows)


def joined_values(info, separator, before, suffix="", when=""):
    """The values of a variable that writes a fact after the facts `before` it: the separator stands there only when one of them does."""
    alone, own = " + ".join(f"String.IsEmpty({earlier})" for earlier in before), f"{when} + " if when else ""
    return (f'\t\t<value condition="{own}{alone}">$INFO[{info},,{suffix}]</value>\n'
            f'\t\t<value{f" condition={chr(34)}{when}{chr(34)}" if when else ""}>$INFO[{info},{separator},{suffix}]</value>')


def joined_variables(name, separator, *facts):
    """The variable `name` with these facts in one line, a separator between those that are there. A fact is an info, (info, suffix) or
    (info, suffix, when), which only the last one can be: the facts after it do not look at its condition."""
    facts = [(*fact, "")[:3] if isinstance(fact, tuple) else (fact, "", "") for fact in facts]
    parts = "".join(f"$VAR[{name}_{number}]" for number in range(2, len(facts) + 1))
    lines = [f'\t<variable name="{name}">', f"\t\t<value>$INFO[{facts[0][0]},,{facts[0][1]}]{parts}</value>", "\t</variable>"]
    for number, (info, suffix, when) in enumerate(facts[1:], 2):
        lines += [f'\t<variable name="{name}_{number}">', joined_values(info, separator, [earlier for earlier, *_ in facts[:number - 1]], suffix, when), "\t</variable>"]
    return "\n".join(lines)


def language_ids(*prefixes):
    """The control numbers a prefix gets in every language: the prefix followed by the place of the language."""
    return tuple(int(f"{prefix}{number}") for prefix in prefixes for number, _ in LANGUAGES)


def names():
    return collected("NAMES") | {"HEADS": collected("HEADS"), "text": text_width, "said": said, "widest": widest, "counted_values": counted_values, "joined_values": joined_values,
                                 "joined_variables": joined_variables, "language_ids": language_ids, "LANGUAGES": LANGUAGES, "NO_WORDS": (0, "true"),
                                 "LANGUAGE_EXPRESSIONS": LANGUAGE_EXPRESSIONS}


@cache
def area_files(name):
    """(area, text) of one file that every area has."""
    return [(area, (ROOT / "src/areas" / area / name).read_text()) for area in AREAS]


def area_json(kind, name):
    return merged(kind, ((area, json.loads(text)) for area, text in area_files(name)))


def icons():
    return area_json("icon", "icons.json")


def inside(text, tag):
    """What stands between <tag> and </tag>."""
    return text[text.index(f"<{tag}>") + len(tag) + 2:text.rindex(f"</{tag}>")].strip("\n") + "\n"


FOCUSED_ROW = re.compile(r'(<focusedlayout\b[^>]*?)(?: infoupdate="\d+")?>(.*?</focusedlayout>)', re.S)
ROW_FILL = re.compile(r'colordiffuse="\$VAR\[LM_\w*Fill\]"')  # these change when the mouse pointer appears or leaves


def with_menu(text):
    """Every window with the side menu can be opened from it with the focus staying there."""
    return text.replace("<controls>", "<include>LM_MenuGoesAlong</include>\n\t<controls>", 1) if "LM_SideMenu" in text else text


def with_fresh_fills(text):
    """Focused rows whose fill follows the pointer. In a list Kodi renews the colour of a text with every frame, but that of a picture
    only when the row changes or after `infoupdate` milliseconds: without it the text turns white while its row is still white."""
    return FOCUSED_ROW.sub(lambda row: f'{row[1]} infoupdate="50">{row[2]}' if ROW_FILL.search(row[2]) else row[0], text)


@cache
def filled_includes():
    """(area, text) of the includes of every area."""
    return [(area, fill(text, names())) for area, text in area_files("includes.xml")]


@cache
def expressions():
    """{name: condition} of the areas' includes."""
    return {name: text for _, includes in filled_includes() for name, text in re.findall(r'<expression name="(\w+)">(.*?)</expression>', includes)}


def without_expressions(timers):
    """Kodi knows no $EXP in the timers, so each is written out there."""
    while "$EXP[" in timers:
        timers = re.sub(r"\$EXP\[(\w+)\]", lambda use: f"[{expressions()[use[1]]}]", timers)
    return timers


SHEET_SETTLING = "!String.IsEmpty(Window(home).Property(lm.sheet.settling))"


def with_ready(timers):
    """Timers that place a first focus say with <pending> when they still will; lm.ready stands while none will.

    `start`, alone or leading `start | ...`, stands for the timer's own start condition. Kodi does not know <pending>, so it is left out of the output."""
    pending = []
    for block in re.findall(r"<timer>.*?</timer>", timers, re.S):
        condition = re.search(r"<pending>(.*?)</pending>", block, re.S)
        if condition:
            start = re.search(r"<start>(.*?)</start>", block, re.S).group(1)
            text = condition.group(1)
            pending.append(start if text == "start" else re.sub(r"^start \|", lambda _: f"[{start}] |", text))
    pending.append(SHEET_SETTLING)
    settled = " + ".join(f"![{condition}]" for condition in pending)
    busy = " | ".join(f"[{condition}]" for condition in pending)
    ready = ("\t<timer>\n\t\t<name>lm_ready</name>\n"
             "\t\t<description>No first focus is still to come: a key now lands where the screen shows</description>\n"
             "\t\t<start>!Skin.TimerIsRunning(lm_busy)</start>\n\t\t<stop>Skin.TimerIsRunning(lm_busy)</stop>\n"
             "\t\t<onstart>SetProperty(lm.ready,1,home)</onstart>\n"
             "\t\t<onstart>SetProperty(lm.signals,1,home)</onstart>\n\t</timer>\n"
             "\t<timer>\n\t\t<name>lm_busy</name>\n"
             "\t\t<description>A first focus is still to come; set on start, since Kodi drops timers without their onstop on a reload</description>\n"
             f"\t\t<start>{busy}</start>\n\t\t<stop>{settled}</stop>\n"
             "\t\t<onstart>ClearProperty(lm.ready,home)</onstart>\n\t</timer>\n")
    return re.sub(r"[ \t]*<pending>.*?</pending>\n", "", timers, flags=re.S) + ready


def with_remote(section):
    found = shortcuts.for_remote(dict(re.findall(r"<(\w+)>([^<]+)</", inside(section, "keyboard")))) if "<keyboard>" in section else {}
    if not found:
        return section
    buttons = "".join(f"      <{button}>{action}</{button}>\n" for button, action in found.items())
    if "<remote>\n" in section:
        return section.replace("<remote>\n", f"<remote>\n{buttons}", 1)
    return f"{section}    <remote>\n{buttons}    </remote>\n"


def keymap():
    """One keymap of the areas' sections. A window belongs to one area: Kodi would merge two sections of it without a word."""
    sections = merged("keymap section", ((area, dict(re.findall(r"^  <(\w+)>\n(.*?)^  </\1>\n", text, re.S | re.M)))
                                         for area, text in area_files("keymap.xml")))
    head = area_files("keymap.xml")[0][1].split("<keymap>")[0]
    return calls.written(head + "<!-- LexMedia writes this file at every start. Keys of your own go into another file beside it. -->\n<keymap>\n" + "".join(f"  <{name}>\n{with_remote(body)}  </{name}>\n" for name, body in sections.items()) + "</keymap>\n")


def textures():
    made = areas.textures() | stock_style.textures()
    for folder, scale, drawn in (("xml", SCALE, areas.shape_textures), ("fine", FINE, areas.module("library").fine_textures)):
        def px(dp):
            return int(dp * scale + 0.5)
        made |= {f"{folder}/{name}": alpha if alpha.ndim == 3 else shapes.tinted(alpha) for name, alpha in drawn(px).items()}
    return made | {f"icons/{name}": shapes.tinted(shapes.icon(path, ICON_SIZE)) for name, path in icons().items()}


def colours(palette):
    ours = {f"lm_{name}": value for name, value in palette.items() if isinstance(value, str) and re.fullmatch("[0-9A-F]{8}", value)}
    return ours | {stock: palette[role] for stock, role in STOCK_COLOURS.items()}


def colour_file(stock, palette):
    given = dict(re.findall(r'<color name="([^"]+)">([^<]+)</color>', stock)) | colours(palette)
    return f"<!-- {MODIFICATION} -->\n<colors>\n" + "".join(f'\t<color name="{name}">{value}</color>\n' for name, value in given.items()) + "</colors>\n"


def profile_colours(target, defaults):
    roles = {name: name.removeprefix("lm_") for name in colours(defaults) if name.startswith("lm_")} | STOCK_COLOURS
    names = "|".join(roles)
    token = re.compile(rf'(<(?:\w*color|colordiffuse|value|param)\b[^<>]*>|colordiffuse=")({names})(?=<|")')
    variables = "".join(
        f'<variable name="LM_Profile_{role}">\n'
        f'\t<value condition="String.IsEqual(Skin.CurrentColourTheme,custom) + !String.IsEmpty(Skin.String(custom_{role}))">'
        f'$INFO[Skin.String(custom_{role})]</value>\n\t<value>lm_{role}</value>\n</variable>\n'
        for role in sorted(set(roles.values())))
    for file in (target / "xml").glob("*.xml"):
        text = file.read_text()
        updated = token.sub(lambda m: f"{m[1]}$VAR[LM_Profile_{roles[m[2]]}]", text)
        if file.name == include_file("shared"):
            updated = insert(updated, "</includes>", variables)
        if updated != text:
            file.write_text(updated)


def font_entries():
    roles = {role[0]: role for role in tokens()["type"]["roles"]}
    out = []
    for name, (role, stretch, *special) in collected("FONTS").items():
        options = special[0] if special else {}
        size, drawn = options.get("size", roles[role][1][2]), options.get("drawn", roles[role][4].split(";")[0])
        line = f"\t\t\t<linespacing>{options['line'] / (round(size) * LINE):.4f}</linespacing>\n" if "line" in options else ""
        out.append(f"\t\t<font>\n\t\t\t<name>{name}</name>\n\t\t\t<filename>{FONT_FILES[drawn]}</filename>\n"
                   f"\t\t\t<size>{round(size)}</size>\n\t\t\t<aspect>{stretch}</aspect>\n{line}\t\t</font>\n")
    return "".join(out)


def widths():
    """Advance widths of the skin's faces for the script, which has to know how many lines a text takes."""
    out = {}
    for face, name in NOTO_FILES.items():
        font = load(ROOT / "src/fonts" / name)
        out[face] = {chr(code): round(font.advance(chr(code)), 4) for code in MEASURED if code in font.glyphs}
        out[face][chr(fonts.CURSOR)] = round(load(fonts.merged(face)).advance(chr(fonts.CURSOR)), 4)
    return out


def insert(text, before, piece, count=1):
    if text.count(before) < 1:
        raise BuildError(f"{before!r} is not in the stock file")
    return text.replace(before, piece + before, count)


def po_text(text):
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


@cache
def all_strings():
    """{number: {language code: text}} of the skin's own strings: the areas' strings.json and the settings texts."""
    strings = area_json("string", "strings.json")
    translations.merge(strings, json.loads((ROOT / "src/overrides.json").read_text(encoding="utf-8")))
    for number, texts in areas.module("settings").strings().items():
        if str(number) in strings:
            raise BuildError(f"string {number} is in strings.json and in the settings")
        strings[str(number)] = texts
    return strings


def english_filled(po):
    """The stock English strings as the text of a language the stock skin has no file for: Kodi then shows English there, not nothing."""
    return re.sub(r'(msgctxt "#\d+"\nmsgid "(.*)"\n)msgstr ""', lambda found: f'{found[1]}msgstr "{found[2]}"', po)


def add_strings(po, code):
    out = [f"# {MODIFICATION}", po.rstrip("\n"), "\n# LexMedia translations (GPL-2.0-only)\n# See licenses/lexmedia-notice.txt"]
    for number, texts in all_strings().items():
        if f'msgctxt "#{number}"' in po:
            raise BuildError(f"string {number} is taken by the stock skin")
        out.append(f'\nmsgctxt "#{number}"\nmsgid "{po_text(texts["en"])}"\nmsgstr "{po_text(texts.get(code, texts["en"])) if code != "en" else ""}"')
    return "\n".join(out) + "\n"


def helper_strings(code):
    """The words that Kodi itself draws for the helper, which it reads only from a language file."""
    texts = translations.HELPER["music"]["STATION_PAGE"]
    return (f'# LexMedia translations (GPL-2.0-only)\nmsgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n"Language: {code}\\n"\n'
            f'\nmsgctxt "#30000"\nmsgid "{po_text(texts["en"])}"\nmsgstr "{po_text(texts.get(code, texts["en"])) if code != "en" else ""}"\n')


def patch(target):
    for change in (change for _, text in area_files("patches.json") for change in json.loads(text)):
        file = target / change["file"]
        text = file.read_text()
        if text.count(change["find"]) != 1:
            raise BuildError(f"{change['file']}: the text to change is there {text.count(change['find'])} times")
        file.write_text(text.replace(change["find"], change["put"]))


def helper_version():
    return ET.parse(ROOT / "script/addon.xml").getroot().get("version")


def addon_xml(stock):
    text = re.sub(r'<addon id="skin.estuary"[^>]*>',
                  f'<addon id="{ADDON}" version="0.4.0" name="LexMedia" provider-name="Alex (Oleksii Mykhailenko)">', stock, count=1)
    text = insert(text, "\t</requires>", f'\t\t<import addon="script.lexmedia" version="{helper_version()}"/>\n')
    head, _ = text.split('<extension point="xbmc.addon.metadata">')
    return head + """<extension point="xbmc.addon.metadata">
		<platform>all</platform>
		<assets>
			<icon>resources/icon.png</icon>
			<fanart>resources/fanart.jpg</fanart>
			<screenshot>resources/home.jpg</screenshot>
			<screenshot>resources/movies.jpg</screenshot>
			<screenshot>resources/records.jpg</screenshot>
		</assets>
		<license>GPL-2.0-only (code and LexMedia translations), CC BY-SA 4.0 (Estuary artwork)</license>
		<summary lang="en_GB">Films, music and radio in one place, easy to reach with a remote</summary>
		<description lang="en_GB">A skin for people who'd rather be watching. It uses Kodi's own library and player, so your existing library works as it is. Based on Estuary by phil65 and Ichabod Fletchman (Team Kodi). Icons: Material Icons by Google, Apache License 2.0. Font: LexMedia Sans, made from Noto Sans and the Noto fonts of other scripts (Google, Noto Project Authors, Adobe), SIL Open Font License 1.1. All licences are in the folder licenses.</description>
	</extension>
</addon>
"""


def include_file(area):
    return f"Includes_LexMedia_{area.capitalize()}.xml"


def mark_modified_xml(file):
    text = file.read_text()
    start = re.match(r"\ufeff?(?:<\?xml\s.*?\?>\n?)?", text, re.S).end()
    file.write_text(text[:start] + f"<!-- {MODIFICATION} -->\n" + text[start:])


def build(out):
    target = Path(out) / ADDON
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(ROOT / "src/estuary", target, ignore=shutil.ignore_patterns("addon.xml"))
    (target / "addon.xml").write_text(addon_xml((ROOT / "src/estuary/addon.xml").read_text()))
    fonts.prepare()
    for face, name in FONT_FILES.items():
        shutil.copy(fonts.merged(face), target / "fonts" / name)
    shutil.copytree(ROOT / "src/licenses", target / "licenses")
    (target / "licenses/lexmedia-sans-notice.txt").write_text(fonts.notice())
    patch(target)
    stock_style.style(target / "xml")

    palettes = {theme: given | palette.on_focus(given["background"]) for theme, given in tokens()["themes"]["palettes"].items()}
    stock = (target / "colors/defaults.xml").read_text()
    for file in (target / "colors").glob("*.xml"):
        file.unlink()
    for theme, file in THEMES.items():
        (target / f"colors/{file}.xml").write_text(colour_file(stock, palettes[theme]))

    english = (target / "language/resource.language.en_gb/strings.po").read_text()
    for code, folder in languages.FOLDERS.items():
        stock = target / f"language/resource.language.{folder}/strings.po"
        if not stock.exists():
            stock.parent.mkdir(parents=True)
            stock.write_text(english_filled(english))
        stock.write_text(add_strings(stock.read_text(), code))

    xml = target / "xml"
    (xml / "Includes.xml").write_text(insert((xml / "Includes.xml").read_text(), '\t<include file="Defaults.xml" />',
                                             "".join(f'\t<include file="{include_file(area)}" />\n' for area in AREAS)))
    stock_fonts = (xml / "Font.xml").read_text()
    for face, name in NOTO_FILES.items():
        stock_fonts = stock_fonts.replace(f"<filename>{name}</filename>", f"<filename>{FONT_FILES[face]}</filename>")
    (xml / "Font.xml").write_text(insert(stock_fonts, "\t</fontset>", font_entries(), -1))
    timers = (fill(text, names()) if area in ("shared", "home") else text for area, text in area_files("timers.xml"))
    (xml / "Timers.xml").write_text(insert((xml / "Timers.xml").read_text(), "</timers>", calls.written(without_expressions(with_ready("".join(inside(text, "timers") for text in timers))))))
    windows = merged("window", ((area, {file.name: file for file in sorted((ROOT / f"src/areas/{area}/windows").glob("*.xml"))}) for area in AREAS))
    for area, text in filled_includes():
        (xml / include_file(area)).write_text(with_fresh_fills(calls.written(text)))
    for name, file in windows.items():
        (xml / name).write_text(with_fresh_fills(with_menu(calls.written(fill(file.read_text(), names())))))

    profile_colours(target, palettes["oled"])
    mark_modified_xml(target / "addon.xml")
    for file in xml.glob("*.xml"):
        original = ROOT / "src/estuary/xml" / file.name
        if original.exists() and original.read_bytes() != file.read_bytes():
            mark_modified_xml(file)
    for name, pixels in textures().items():
        file = target / f"media/lexmedia/{name}.png"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(shapes.png(pixels))
    (Path(out) / "lexmedia.xml").write_text(keymap())
    script = Path(out) / "script.lexmedia"
    shutil.rmtree(script, ignore_errors=True)
    shutil.copytree(ROOT / "script", script, ignore=shutil.ignore_patterns("__pycache__"))
    (script / "resources/i18n/choices.json").write_text(areas.module("settings").script_choices(), encoding="utf-8")
    for code, folder in languages.FOLDERS.items():
        words = script / f"resources/language/resource.language.{folder}/strings.po"
        words.parent.mkdir(parents=True)
        words.write_text(helper_strings(code))
    shutil.copytree(ROOT / "src/licenses", script / "licenses")
    shutil.copyfile(script / "licenses/GPL-2.0.txt", script / "LICENSE.txt")
    for addon in (target, script):
        shutil.copytree(ROOT / "src/branding", addon / "resources", dirs_exist_ok=True)
    (script / "resources/lib/lexmedia/keymap.xml").write_text(keymap())
    (script / "resources/lib/lexmedia/widths.json").write_text(json.dumps(widths(), ensure_ascii=False))
    finished = dict(re.findall(r'<color name="([^"]+)">([^<]+)</color>', (target / "colors/defaults.xml").read_text()))
    six = {theme: {role: palettes[theme][role] for role in SIX} for theme in THEMES}
    (target / "colors/custom.xml").write_text(palette.file(finished, six["oled"], STOCK_COLOURS))
    (script / "resources/lib/lexmedia/colours.json").write_text(json.dumps({"themes": six}))
    return target
