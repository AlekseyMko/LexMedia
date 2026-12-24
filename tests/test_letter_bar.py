"""A letter of the bar brings the titles that Kodi's order puts at that letter."""
import json
import sqlite3
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import unquote

import pytest

SKIN = Path(__file__).parents[1] / "kodi-skin"
sys.path[:0] = [str(SKIN / "script/resources/lib")]

from lexmedia import letters  # noqa: E402

ENGLISH = "<addon><extension><sorttokens><token>The</token></sorttokens></extension></addon>"
FRENCH = "<addon><extension><sorttokens><token separators=\"'\">L</token><token>Le</token><token>La</token><token>Les</token></sorttokens></extension></addon>"
FIELDS = {"title": "title", "sorttitle": "sort"}
LIKE = {"startswith": "{} LIKE '{}%'", "is": "{} LIKE '{}'", "isnot": "{} NOT LIKE '{}'"}


def where(rules):
    """The rules as CDatabaseQueryRule of Kodi 21.3 writes them for SQLite."""
    if "field" in rules:
        field, how = FIELDS[rules["field"]], rules["operator"]
        found = []
        for value in [value for value in rules["value"] if value] or [""]:
            one = LIKE[how].format(field, value.replace("'", "''"))
            if (how == "isnot") == bool(value):
                one += f" OR {field} IS NULL"
            found.append(f"({one})")
        return (" AND " if how == "isnot" else " OR ").join(found)
    (how, inside), = rules.items()
    return {"and": " AND ", "or": " OR "}[how].join(f"({where(rule)})" for rule in inside)


def under(titles, articles=()):
    """{title: the letters that bring it} for (title, sort title) pairs."""
    base = sqlite3.connect(":memory:")
    base.execute("CREATE TABLE films (title TEXT, sort TEXT)")
    base.executemany("INSERT INTO films VALUES (?, ?)", titles)
    out = {title: "" for title, _ in titles}
    for letter in letters.BAR:
        rules = json.loads(unquote(letters.address(letter, articles)))
        for title, in base.execute(f"SELECT title FROM films WHERE {where(rules)}"):
            out[title] += letter
    return out


@pytest.mark.parametrize("title, letter", [
    ("Amber", "A"), ("amber", "A"), ("Élan", "E"), ("élan", "E"), ("Łan", "L"), ("Østen", "O"), ("Ærlig", "A"), ("Œuvre", "O"), ("ßa", "S"), ("Þing", "T"),
    ("Ếch", "E"), ("Əsas", "E"), ("ılık", "I"), ("İlk", "I"), ("Žal", "Z"),
    ("Ёлка", "E"), ("йод", "J"), ("Щука", "S"), ("Їжак", "I"), ("Єдиний", "E"), ("Ґава", "G"), ("Қала", "K"), ("Ұя", "U"), ("Әке", "A"), ("Љето", "L"),
    ("Άνεμος", "A"), ("χιόνι", "C"), ("Ωρα", "O"),
    ("猫", "#"), ("ねこ", "#"), ("고양이", "#"), ("ხე", "#"), ("עץ", "#"), ("شجرة", "#"), ("12 trees", "#"), ("«Tree»", "#"), ("...tree", "#"), ("¡tree!", "#"), ("😀", "#"),
])
def test_a_title_stands_under_the_one_letter_it_is_sorted_at(title, letter):
    assert under([(title, None), ("B", None)])[title] == letter
    assert under([(title, "")])[title] == letter


def test_every_first_character_stands_under_exactly_one_letter():
    signs = [chr(code) for code in (*range(0x20, 0x3400, 1), *range(0xAC00, 0xAD00), *range(0xFF00, 0xFFF0), 0x1F600)]
    found = under([(sign + "x", None) for sign in signs])
    assert {title for title, letters_of in found.items() if len(letters_of) != 1} == set()


def test_every_cyrillic_letter_stands_under_a_latin_one():
    known = {"А": "A", "Я": "A", "Ц": "C", "Ч": "C", "Х": "H", "И": "I", "Й": "J", "Ш": "S", "Щ": "S", "Ю": "U", "Ы": "Y", "Ж": "Z", "З": "Z"}
    found = {sign: letters.bar_letter(sign) for sign in "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЫЭЮЯ"}
    assert all(found.values()) and {sign: found[sign] for sign in known} == known


def operators(rules):
    if "field" in rules:
        return {rules["operator"]}
    return set().union(*(operators(rule) for inside in rules.values() for rule in inside))


@pytest.mark.parametrize("without", [(), ("The ",)])
def test_no_rule_asks_which_character_comes_first(without):
    """SQLite and MySQL answer that in different ways: for MySQL a Greek letter with an accent is the same as the plain one, so every Cyrillic title comes after it."""
    assert set().union(*(operators(json.loads(unquote(letters.address(letter, without)))) for letter in letters.BAR)) == {"startswith", "is", "isnot"}


def test_the_sort_title_goes_before_the_title():
    assert under([("Second film", "Alpha 2"), ("Écho", "1 Écho"), ("Third", "The Third")]) == {"Second film": "A", "Écho": "#", "Third": "T"}


def test_an_article_kodi_leaves_out_of_its_order_does_not_count():
    titles = [("The Grove", None), ("THE grove 2", ""), ("The.Hill", None), ("The Élan", None), ("The 9 trees", None), ("The 猫", None), ("Theory", None), ("The", None),
              ("Then", None), ("Tree", None), ("There", "The Ending"), ("La Mer", None)]
    kept = under(titles, letters.articles(ENGLISH))
    assert kept == {"The Grove": "G", "THE grove 2": "G", "The.Hill": "H", "The Élan": "E", "The 9 trees": "#", "The 猫": "#", "Theory": "T", "The": "T", "Then": "T",
                    "Tree": "T", "There": "E", "La Mer": "L"}
    assert {title: letter for title, letter in under(titles).items() if title.startswith("The ")} == {title: "T" for title, _ in titles if title.startswith("The ")}


def test_articles_of_other_languages_and_lengths():
    kept = under([("L'Orage", None), ("Le Bois", None), ("Les Arbres", None), ("Lesly", None), ("La 7", None), ("L Autre", None)], letters.articles(FRENCH))
    assert kept == {"L'Orage": "O", "Le Bois": "B", "Les Arbres": "A", "Lesly": "L", "La 7": "#", "L Autre": "L"}


def test_articles_are_read_as_kodi_reads_them():
    assert letters.articles(ENGLISH) == ("The ", "The.")
    assert letters.articles("") == letters.articles("<advancedsettings/>") == letters.articles("<broken") == ()


@pytest.mark.parametrize("ignored, own, found", [
    (True, None, ("The ", "The.")), (True, "<advancedsettings><sorttokens><token>Der</token></sorttokens></advancedsettings>", ("The ", "The.", "Der ", "Der.")), (False, None, ())])
def test_the_letters_follow_the_language_and_the_setting_of_kodi(monkeypatch, ignored, own, found):
    names = ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")
    with patch.dict(sys.modules, {name: Mock() for name in names}):
        sys.modules["xbmcgui"].WindowXMLDialog = object
        from lexmedia import area_shared
    files = {"/kodi/resource.language.en_gb/addon.xml": ENGLISH, "special://profile/advancedsettings.xml": own}
    put = {}
    monkeypatch.setattr(area_shared, "xbmc", Mock(getCondVisibility={"System.GetBool(filelists.ignorethewhensorting)": ignored}.__getitem__))
    monkeypatch.setattr(area_shared, "xbmcvfs", Mock(exists=lambda path: bool(files[path]), File=lambda path: Mock(read=lambda: files[path])))
    monkeypatch.setattr(area_shared.kodi, "call", lambda method, params: {"value": "resource.language.en_gb", "addon": {"path": f"/kodi/{params.get('addonid')}"}})
    monkeypatch.setattr(area_shared.kodi, "home", lambda: Mock(setProperty=put.__setitem__))
    area_shared.COMMANDS["letters"]("")
    assert put == {f"lm.letter.{letter}": letters.address(letter, found) for letter in letters.BAR}


def test_the_bar_asks_for_what_the_helper_wrote(skin_built):
    window = ET.parse(skin_built / "xml/Custom_1140_LexMediaLibrary.xml").getroot()
    assert "NotifyAll(script.lexmedia,letters)" in [load.text for load in window.findall("onload") if not load.get("condition")]
    includes = ET.parse(skin_built / "xml/Includes_LexMedia_Library.xml").getroot()
    values = [value.text for value in includes.find("variable[@name='LM_LetterFilter']").findall("value")]
    assert values == ['&filter={"rules":$INFO[Window(home).Property(lm.letter.%s)],"type":"%s"}' % (letter, kind) for kind in ("tvshows", "movies") for letter in letters.BAR]
