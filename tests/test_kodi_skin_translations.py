"""Every text a user sees goes through a table in every language of the skin: the tables, the XML labels and the Python that builds text."""
import ast
import json
import re
import sys
from pathlib import Path

import pytest

SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path[:0] = [str(SKIN), str(SKIN / "script/resources/lib")]

from lexmedia import languages, menu, music, shortcuts, titles, translations  # noqa: E402
from builder.areas import settings  # noqa: E402

LEXMEDIA = SKIN / "script/resources/lib/lexmedia"
PYTHON = [*sorted(LEXMEDIA.glob("*.py")), *sorted((SKIN / "builder").rglob("*.py"))]
SOURCE_XML = sorted((SKIN / "src/areas").rglob("*.xml"))
JSON_MAPS = [translations.ROOT / "choices.json", SKIN / "src/areas/settings/mapping.json"]
STRINGS = sorted((SKIN / "src/areas").glob("*/strings.json"))
CYRILLIC = re.compile("[А-Яа-яЁё]")
FIELD = re.compile(r"\{[^{}]*\}")
LABEL_TAGS = ("label", "label2", "altlabel", "hinttext", "heading", "text", "title", "summary")
ARGUMENT = re.compile(r"\$(?:LOCALIZE|INFO|VAR|PARAM|ADDON|ESCINFO|NUMBER|EXP|COMMA)(?:\[[^\[\]]*(?:\[[^\[\]]*\][^\[\]]*)*\])?|\[/?(?:COLOR[^\]]*|B|I|CR|UPPERCASE|LOWERCASE|LIGHT)\]|\$FEATURE\[[^\]]*\]|\$[A-Z]+")

SAME_IN_RU = {"Kodi": "brand", "LexMedia": "brand", "CoreELEC": "brand", "LibreELEC": "brand", "OLED": "acronym", "English": "language name", "S": "symbol", "E": "symbol",
              "Enter": "keycap", "Backspace": "keycap", "Tab": "keycap", "Esc": "keycap", "Ctrl": "keycap", "Shift": "keycap", "Alt": "keycap"}
LABEL_LITERALS = {"LexMedia": "brand", "LibreELEC": "brand", "Git:": "technical field name"}
SUFFIX_LITERALS = {"x": "symbol", "p": "symbol", " AR": "term", "&amp;asked=": "address", "&amp;at=": "address", "&amp;page=": "address", "&amp;stamp=": "address"}
COMMENT = re.compile(r"<!--.*?-->", re.S)
IDENTIFIER = re.compile(r"[a-z0-9_.]+")
SKIN_IDS = (31000, 31999)
RU_COMPARISON_OK = {"texts"}
LITERAL_TEXT_OK = {("library.py", "date_rule"): "Kodi rule syntax"}


def parsed(file):
    return ast.parse(file.read_text())


def literal_keys(node):
    keys = [key.value if isinstance(key, ast.Constant) and isinstance(key.value, str) else None for key in node.keys]
    return dict(zip(keys, node.values))


def letters_of(text):
    return re.sub(r"[^A-Za-zА-Яа-яЁё]", "", FIELD.sub("", text))


def checked_pair(en, ru, where, found):
    if isinstance(en, ast.Dict) and isinstance(ru, ast.Dict):
        left, right = literal_keys(en), literal_keys(ru)
        for key in sorted(set(left) ^ set(right), key=str):
            found.append(f"{where}: key {key!r} is only in {'en' if key in left else 'ru'}")
        for key in left.keys() & right.keys():
            checked_pair(left[key], right[key], f"{where}.{key}", found)
    elif isinstance(en, ast.Constant) and isinstance(ru, ast.Constant) and isinstance(en.value, str) and isinstance(ru.value, str):
        checked_text(en.value, ru.value, f"{where}:{en.lineno}", found)
    elif isinstance(en, (ast.Tuple, ast.List)) and isinstance(ru, (ast.Tuple, ast.List)):
        words = [*en.elts, *ru.elts]
        if all(isinstance(one, ast.Constant) and isinstance(one.value, str) and "{}" in one.value for one in words):
            if (len(en.elts), len(ru.elts)) != (languages.form_count("en"), languages.form_count("ru")):
                found.append(f"{where}:{en.lineno}: plural forms are {len(en.elts)} in en and {len(ru.elts)} in ru, not 2 and 3")
            for one, other in zip(en.elts, ru.elts):
                checked_pair(one, other, where, found)
        elif len(en.elts) != len(ru.elts):
            found.append(f"{where}:{en.lineno}: {len(en.elts)} items in en and {len(ru.elts)} in ru")


def checked_text(en, ru, where, found):
    if CYRILLIC.search(en):
        found.append(f"{where}: Cyrillic in English {en!r}")
    if letters_of(ru) and not CYRILLIC.search(ru) and en not in SAME_IN_RU and not IDENTIFIER.fullmatch(ru):
        found.append(f"{where}: Russian {ru!r} has no Cyrillic (English {en!r})")


CYRILLIC_LANGUAGES = {"ru", "bg", "kk"}
NATIVE_NAMES = {"Русский"}
CJK = re.compile("[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7a3]")
SCRIPT_OF = {"ru": CYRILLIC, "bg": CYRILLIC, "kk": CYRILLIC, "ja": CJK, "ko": CJK, "zh": CJK, "zh-Hant": CJK}


def shape(node):
    if isinstance(node, ast.Dict):
        return {key: shape(value) for key, value in literal_keys(node).items()}
    if isinstance(node, (ast.Tuple, ast.List)):
        if all(isinstance(one, ast.Constant) and isinstance(one.value, str) and "{}" in one.value for one in node.elts):
            return "plural"
        return ("list", len(node.elts))
    return "text"


def script_fault(code, text, where):
    if code not in CYRILLIC_LANGUAGES and CYRILLIC.search(text) and text not in NATIVE_NAMES:
        return f"{where}: Cyrillic in {code} {text!r}"
    if code in SCRIPT_OF and text not in NATIVE_NAMES and letters_of(text) and not SCRIPT_OF[code].search(text) and not IDENTIFIER.fullmatch(text) and not re.fullmatch(r"[A-Za-z0-9 .+/{}%-]*", text):
        return f"{where}: {code} {text!r} has no letter of its script"
    return None


def whole_language_faults(by_code, where, found):
    """by_code: {code: node} of one table. Every language, the same shape as English, plurals sized by the rule, no empty text."""
    for code in languages.CODES:
        if code not in by_code:
            found.append(f"{where}: no {code}")
            continue
        node = by_code[code]
        if shape(node) != shape(by_code["en"]):
            found.append(f"{where}: {code} has another shape than en")
            continue
        english = [one.value for one in ast.walk(by_code["en"]) if isinstance(one, ast.Constant)]
        for at, leaf in enumerate(one for one in ast.walk(node) if isinstance(one, ast.Constant)):
            if isinstance(leaf.value, str):
                if not leaf.value and english[at]:
                    found.append(f"{where}:{leaf.lineno}: {code} is empty")
                elif fault := script_fault(code, leaf.value, f"{where}:{leaf.lineno}"):
                    found.append(fault)
        if isinstance(node, (ast.Tuple, ast.List)) and shape(node) == "plural" and len(node.elts) != languages.form_count(code):
            found.append(f"{where}:{node.lineno}: {code} has {len(node.elts)} plural forms, its rule has {languages.form_count(code)}")
        if isinstance(node, ast.Dict):
            for key, value in literal_keys(node).items():
                if isinstance(value, (ast.Tuple, ast.List)) and shape(value) == "plural" and len(value.elts) != languages.form_count(code):
                    found.append(f"{where}.{key}:{value.lineno}: {code} has {len(value.elts)} plural forms, its rule has {languages.form_count(code)}")


def python_table_faults():
    found = []
    trees = [(file.name, parsed(file)) for file in PYTHON]
    trees.extend((name, ast.parse(repr(table), mode="eval")) for name, table in
                 (("helper.json", translations.HELPER), ("captions.json", settings.CAPTIONS)))
    for name, tree in trees:
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                keys = literal_keys(node)
                if {"en", "ru"} <= keys.keys():
                    checked_pair(keys["en"], keys["ru"], name, found)
                    whole_language_faults(keys, f"{name}:{node.lineno}", found)
    return found


def json_pairs(node, where, found, whole=True):
    """whole: every language too; the source map of the settings holds English and Russian, the rest comes from languages.json."""
    if isinstance(node, dict):
        if isinstance(node.get("en"), str) and isinstance(node.get("ru"), str) and not where.endswith("/values"):
            if "/language/options" not in where:
                checked_text(node["en"], node["ru"], where, found)
            if whole:
                found += [f"{where}: no {code}" for code in languages.CODES if not isinstance(node.get(code), str) or not node[code]]
        for key, value in node.items():
            json_pairs(value, f"{where}/{key}", found, whole)
    elif isinstance(node, list):
        for at, value in enumerate(node):
            json_pairs(value, f"{where}[{at}]", found, whole)


def json_table_faults():
    found = []
    for file in JSON_MAPS:
        json_pairs(json.loads(file.read_text()), file.name, found, whole=file.name != "mapping.json")
    json_pairs(json.loads((SKIN / "src/areas/settings/languages.json").read_text()), "languages.json", found)
    for file in STRINGS:
        for number, texts in json.loads(file.read_text()).items():
            where = f"{file.parent.name}/strings.json {number}"
            if not (isinstance(texts, dict) and set(texts) == set(languages.CODES)):
                found.append(f"{where}: not a text in each of the {len(languages.CODES)} languages")
            elif not all(isinstance(text, str) and text for text in texts.values()):
                found.append(f"{where}: an empty text")
            else:
                checked_text(texts["en"], texts["ru"], where, found)
                found += [fault for code, text in texts.items() if (fault := script_fault(code, text, f"{where} {code}"))]
    return found


def test_python_tables_hold_the_same_words_in_both_languages():
    assert python_table_faults() == []


def test_json_tables_hold_the_same_words_in_both_languages():
    assert json_table_faults() == []


def test_settings_entries_match_the_pages_they_open():
    from builder import assemble
    from lexmedia import palette

    entries = settings.entries()
    home = assemble.all_strings()["31940"]
    startup = next(option for option in settings.options(entries["startup_section"]) if option["value"] == "DISCOVER")
    assert settings.said(startup) == home == entries["continue_watching_action"]["sectionTitle"]
    assert entries["video_player_controls"]["title"] == settings.page_title("keyboard_shortcuts")
    skin = next(row for row in settings.page_rows("advanced") if row["id"] == "advanced_skinsettings")
    assert set(skin["title"].values()) == {"LexMedia"}
    themes = {row["id"]: row["title"] for row in settings.theme_rows()}
    assert settings.theme_labels()["custom"] == settings.own("custom") == settings.page_title("custom_theme")
    assert themes["theme_oled"] == palette.THEME_NAMES["oled"]
    assert set(themes["theme_oled"].values()) == {"OLED"}


def test_player_panel_titles_and_switches_match_their_labels(built_xml):
    import xml.etree.ElementTree as ET
    from builder import assemble
    from lexmedia import panel

    strings = assemble.all_strings()
    player = ET.fromstring(built_xml[assemble.include_file("player")])
    title = player.find("variable[@name='LM_PanelTitle']")
    for kind, number in (("speed", "31978"), ("queue", "31977")):
        assert title.findtext(f"value[@condition='String.IsEqual(Window(home).Property(lm.panel),{kind})']") == f"$LOCALIZE[{number}]"
        assert strings[number] == {code: panel.texts(code)[kind] for code in languages.CODES}
    for code in languages.CODES:
        words = panel.texts(code)
        assert words["show_info"] == strings["31979"][code] == settings.entries()["show_playback_info"]["title"][code]
        assert words["autoplay"] == settings.entries()["auto_play_next_episode"]["title"][code]


def test_search_music_and_library_terms_match_in_every_language():
    from builder import assemble
    from builder.areas.library import SORTS
    from lexmedia import edit, filter_rows, search

    strings = assemble.all_strings()
    sorts = dict(SORTS)
    for code in languages.CODES:
        words = music.texts(code)
        assert words["root_title"] == settings.own("station_songs")[code]
        assert words["name"] == strings["31401"][code]
        assert words["date"] == strings["31402"][code]
        assert search.texts(code)["songs"] == strings["31259"][code]
        assert search.texts(code)["stations"] == strings["31265"][code]
        actions, fields = menu.texts(code), edit.texts(code)
        assert actions["select_collection"] == actions["collection"] == fields["collection"] == strings["31278"][code]
        assert fields["label"] == fields["tags"] == strings["31297"][code]
        assert fields["contentRating"] == filter_rows.texts(code)["mpaa"]
        for field in ("mpaa", "rating"):
            assert filter_rows.texts(code)[field] == strings[str(sorts[field])][code]
        for index, phrase in enumerate(words["tracks"]):
            assert phrase.replace("{}", "").strip() == strings[str(31407 + index)][code]


def test_track_search_placeholders_and_station_actions():
    from builder import assemble

    strings = assemble.all_strings()
    assert strings["31250"]["en"] == "Find a movie, show or track…"
    assert strings["31250"]["de"] == "Film, Serie oder Track suchen…"
    for code, action in (("en", "Play tracks"), ("de", "Tracks wiedergeben")):
        assert strings["31259"][code] == "Tracks"
        assert strings["31417"][code] == action
    assert music.texts("ru")["name"] == "Название"
    assert music.texts("cs")["name"] == "Název"


@pytest.mark.parametrize("code, term", [("en", "collection"), ("de", "Sammlung")])
def test_collection_actions_use_the_same_term_as_the_picker(code, term):
    actions = menu.texts(code)
    for key in ("collection_name", "collection_created", "collection_added", "removeset", "remove_confirm", "removed", "remove_failed"):
        assert term.casefold() in actions[key].casefold()


def calls_in_scope(tree):
    stack = [(tree, "<module>")]
    while stack:
        node, scope = stack.pop()
        for child in ast.iter_child_nodes(node):
            inner = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else scope
            yield child, inner
            stack.append((child, inner))


def test_the_language_is_compared_only_inside_texts():
    found = []
    for file in PYTHON:
        for node, scope in calls_in_scope(parsed(file)):
            if isinstance(node, ast.Compare) and any(isinstance(one, ast.Constant) and one.value == "ru" for one in [node.left, *node.comparators]):
                if scope not in RU_COMPARISON_OK and file.parent.name != "builder" and file.parent.name != "areas":
                    found.append(f"{file.name}:{node.lineno} in {scope}")
    assert found == []


def literal_faults():
    found = []
    word = re.compile(r"(^|\s)[A-Za-z]{3,}(\s|$)|\b[SE]\{\}\s?[SE]\{\}|\b[SE]\{\}\b[A-Z]\{\}")
    for file in sorted(LEXMEDIA.glob("*.py")):
        tree = parsed(file)
        logged = {id(argument) for node in ast.walk(tree) if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "log" for argument in node.args}
        for node, scope in calls_in_scope(tree):
            if isinstance(node, ast.JoinedStr) and scope != "<module>" and id(node) not in logged:
                text = "".join(part.value if isinstance(part, ast.Constant) else "{}" for part in node.values)
                if word.search(text) and (file.name, scope) not in LITERAL_TEXT_OK:
                    found.append(f"{file.name}:{node.lineno} {text!r}")
    return found


def test_no_text_for_the_screen_is_spelled_in_a_python_string():
    assert literal_faults() == []


def test_the_texts_the_skin_builds_follow_the_language():
    assert shortcuts.name_of(0xF020, "ru") == "Пробел"
    assert shortcuts.name_of(0x83, "ru") == "Вправо"
    assert shortcuts.name_of(0x1B, "ru") == "Esc"
    assert shortcuts.name_of(0x0D, "ru") == "Enter"
    assert shortcuts.name_of(0x1F041, "ru") == "Ctrl + A"
    assert shortcuts.name_of(0xF020, "en") == "Space"
    assert titles.counted(22, "ru", "item") == "22 элемента"
    assert titles.counted(5, "ru", "title") == "5 названий"
    assert titles.counted(5, "en", "item") == "5 items"
    assert menu.size(1536, "ru") == "2 КиБ" and menu.size(1536, "en") == "2 KiB"
    assert [titles.episode_code(1, 2, "ru"), titles.episode_code(1, 2, "en")] == ["S1 E2", "S1 E2"]


def stripped(text):
    return ARGUMENT.sub("", text)


def info_arguments(text):
    """(prefix, suffix) of every $INFO[name,prefix,suffix]."""
    out = []
    for start in (found.start() for found in re.finditer(r"\$INFO\[", text)):
        depth, at, parts, current = 1, start + 6, [], ""
        while at < len(text) and depth:
            char = text[at]
            depth += (char == "[") - (char == "]")
            if depth == 1 and char == "," and current.count("(") == current.count(")"):
                parts.append(current)
                current = ""
            elif depth:
                current += char
            at += 1
        parts.append(current)
        out += parts[1:3]
    return out


@pytest.fixture(scope="module")
def built_xml(skin_built):
    return {file.name: COMMENT.sub("", file.read_text()) for file in sorted((skin_built / "xml").glob("*.xml"))}


def skin_owned(name):
    return name.startswith("Includes_LexMedia_") or any((area / "windows" / name).exists() for area in (SKIN / "src/areas").iterdir())


def label_faults(built_xml):
    found = []
    pattern = re.compile(rf"<(?:{'|'.join(LABEL_TAGS)})>([^<]*)</|<param name=\"(?:label|label2|heading|text|title)\">([^<]*)</param>")
    for name, text in built_xml.items():
        for match in pattern.finditer(text):
            body = match.group(1) if match.group(1) is not None else match.group(2)
            words = re.sub(r"[^A-Za-zА-Яа-яЁё]+", " ", stripped(body)).split()
            if [word for word in words if len(word) >= 2] and body.strip() not in LABEL_LITERALS and not re.fullmatch(r"#[0-9A-F]{6}", body):
                found.append(f"{name}: {body!r}")
    return found


def info_faults(built_xml):
    found = []
    for name, text in built_xml.items():
        for part in info_arguments(text) if skin_owned(name) else []:
            if re.search(r"[A-Za-zА-Яа-яЁё]", stripped(part)) and not re.fullmatch(r"[\w.-]*[/.][\w./-]*", part) and part not in SUFFIX_LITERALS:
                found.append(f"{name}: {part!r}")
    return found


def test_labels_hold_no_literal_word(built_xml):
    assert label_faults(built_xml) == []


def test_info_prefixes_and_suffixes_hold_no_letters(built_xml):
    assert info_faults(built_xml) == []


def russian_in_xml_source():
    return [f"{file.relative_to(SKIN)}:{number}" for file in SOURCE_XML
            for number, line in enumerate(file.read_text().splitlines(), 1) if CYRILLIC.search(line)]


def test_the_xml_of_the_skin_spells_no_russian_word():
    assert russian_in_xml_source() == []


def string_faults(skin_built, built_xml):
    used = {int(number) for text in built_xml.values() for number in re.findall(r"\$LOCALIZE\[(\d+)\]", text) if SKIN_IDS[0] <= int(number) <= SKIN_IDS[1]}
    found = []
    for folder in [f"resource.language.{name}" for name in languages.FOLDERS.values()]:
        po = (skin_built / "language" / folder / "strings.po").read_text()
        entries = {number: msgstr for number, msgstr in re.findall(r'msgctxt "#(\d+)"\nmsgid ".*"\nmsgstr "(.*)"', po)}
        for number in sorted(used):
            if str(number) not in entries:
                found.append(f"{folder}: {number} is not defined")
            elif folder != "resource.language.en_gb" and not entries[str(number)]:
                found.append(f"{folder}: {number} has no text")
    return found


def test_every_string_the_skin_asks_for_is_defined_in_both_languages(skin_built, built_xml):
    assert string_faults(skin_built, built_xml) == []


PLURAL_CASES = {"ru": {1: 0, 21: 0, 2: 1, 24: 1, 5: 2, 11: 2, 12: 2, 112: 2, 0: 2}, "pl": {1: 0, 21: 2, 2: 1, 22: 1, 5: 2, 12: 2, 0: 2},
                "cs": {1: 0, 2: 1, 4: 1, 5: 2, 0: 2}, "fr": {0: 0, 1: 0, 2: 1}, "pt": {0: 0, 1: 0, 2: 1}, "pt-PT": {0: 1, 1: 0, 2: 1},
                "de": {0: 1, 1: 0, 2: 1}, "ja": {0: 0, 1: 0, 7: 0}, "zh": {1: 0, 9: 0}, "ko": {1: 0, 3: 0}, "zh-Hant": {1: 0, 2: 0}}


@pytest.mark.parametrize("code", sorted(PLURAL_CASES))
def test_a_number_takes_the_form_its_language_counts_with(code):
    assert {number: languages.plural_index(code, number) for number in PLURAL_CASES[code]} == PLURAL_CASES[code]


def test_every_language_has_a_kodi_folder_a_name_and_a_rule_with_forms():
    assert len(languages.CODES) == 24 and len(set(languages.FOLDERS.values())) == 24 and len(set(languages.KODI_NAMES.values())) == 24
    assert all(1 <= languages.form_count(code) <= 3 for code in languages.CODES)


def test_chinese_is_told_apart_by_the_name_kodi_gives_its_language():
    assert [languages.code_of(name) for name in ("Chinese (Simple)", "Chinese (Traditional)", "Portuguese", "Portuguese (Brazil)", "French (Canada)")] == ["zh", "zh-Hant", "pt-PT", "pt", "en"]


def test_counted_phrases_follow_every_language():
    table = {"ru": {"x": ("{} a", "{} b", "{} c")}, "fr": {"x": ("{} a", "{} b")}, "ja": {"x": ("{} a",)}}
    assert [music.counted(number, languages.said(table, "ru"), "x") for number in (1, 2, 5)] == ["1 a", "2 b", "5 c"]
    assert [music.counted(number, languages.said(table, "fr"), "x") for number in (0, 1, 2)] == ["0 a", "1 a", "2 b"]
    assert music.counted(7, languages.said(table, "ja"), "x") == "7 a"
    assert [titles.counted(number, "pl", "item").split()[0] for number in (1, 5)] == ["1", "5"]
    assert titles.counted(5, "ja", "item").startswith("5")
