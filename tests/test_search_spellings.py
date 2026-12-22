"""However a name is typed, the search finds it. All names are made up."""
import re
import sys
import unicodedata
from itertools import product
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))

from lexmedia import search  # noqa: E402

# For each script: first words, second words, endings and performers.
WORDS = {
    "English": (("Velvet", "Don’t", "Rock-n-Rool"), ("Lantern", "Harbour"), ("", " (Part 2)"), ("The Paper Foxes", "Mc’Lorn & Sons")),
    "French": (("Forêt", "L’été", "Garçon"), ("dorée", "Œuvre"), ("", " – à côté"), ("Les Pingouins Zélés", "Noël Brûmaire")),
    "German": (("Grüne", "Straße", "Übermut"), ("Öfen", "Mäuse"), ("", "!"), ("Die Kürbisköpfe", "Jürgen Weißbär")),
    "Polish": (("Żółta", "Ćma", "Świt"), ("gęś", "Źrebię"), ("", " cz. 2"), ("Zażółć Trio", "Pan Ślimak")),
    "Turkish": (("Işıltı", "İnci", "Çığ"), ("Gölü", "Şarkısı"), ("", "?"), ("Kırmızı Ördek", "İzgi Yıldızoğlu")),
    "Vietnamese": (("Mưa", "Phố", "Nắng"), ("Tím Ngọt", "Hẻm Nhỏ"), ("", " 2"), ("Nhóm Cầu Vồng", "Trần Mộng Mị")),
    "Russian": (("Чёрный", "Ёжик", "Зелёная"), ("Чайник", "объезд"), ("", " (часть 2)"), ("Группа «Подъём»", "Семён Йодов")),
    "Ukrainian": (("Їжакова", "П’ята", "Ґречна"), ("Криниця", "м’ята"), ("", " №2"), ("Гурт Є-Там", "Соломія Їдальня")),
    "Greek": (("Μπλε", "Άσπρος", "Ήσυχη"), ("Γάτος", "Θάλασσας"), ("", " Β΄"), ("Οι Σαλιγκάροι", "Νίκος Ψαράς")),
    "Arabic": (("قَمَرُ", "أغنية", "طائر"), ("المَدينةِ", "الحديقة"), ("", "؟"), ("فرقة الزرافة", "سامي النجّار")),
    "Hebrew": (("שִׁיר", "ירח", "ציפור"), ("הַגַּן", "כחול"), ("", "!"), ("להקת הקיפוד", "דני פנס")),
    "Hindi": (("नीली", "चाँदनी", "ज़मीन"), ("पतंग", "क्यारी"), ("", " २"), ("टोली कछुआ", "मीना लड्डू")),
    "Thai": (("แมว", "ฝน", "ดวงจันทร์"), ("สีฟ้า", "ริมน้ำ"), ("", " ๒"), ("วงเต่าทอง", "ก้อง ใบไม้")),
    "Chinese": (("蓝色", "月下", "纸"), ("茶壶", "灯笼"), ("", "（第二）"), ("狐狸乐队", "林小伞")),
    "Japanese": (("あおい", "ガラスの", "月夜"), ("ペンギン", "ランプ"), ("", "・パート２"), ("かみひこうきズ", "森 ポン太")),
    "Korean": (("파란", "종이", "달빛"), ("고양이", "우산"), ("", " (2부)"), ("거북이 밴드", "김솔방울")),
}
ROWS = [(script, first + " " + second + ending, artist)
        for script, (firsts, seconds, endings, artists) in WORDS.items() for first, second, ending, artist in product(firsts, seconds, endings, artists)]


def without_accents(text):
    return unicodedata.normalize("NFC", "".join(letter for letter in unicodedata.normalize("NFD", text)
                                                if unicodedata.combining(letter) in (0, 7, 8, 9)))


def full_width(text):
    return "".join(chr(ord(letter) + 0xFEE0) if "!" <= letter <= "~" else letter for letter in text)


def without_signs(text):
    text = re.sub("['’΄]", "", text)
    return " ".join("".join(letter if letter.isalnum() or unicodedata.category(letter)[0] == "M" else " " for letter in text).split())


TITLES = {
    "as written": lambda title: title,
    "lower case": str.lower,
    "upper case": str.upper,
    "no accents": lambda title: without_accents(title).lower(),
    "decomposed": lambda title: unicodedata.normalize("NFD", title),
    "plain quotes and dashes": lambda title: title.translate(str.maketrans("’–«»", "'-\"\"")),
    "no punctuation": lambda title: without_signs(title).lower(),
    "full width": full_width,
    "half width": lambda title: unicodedata.normalize("NFKC", title),
    "extra spaces": lambda title: "  ".join(title.split()).join("  "),
    "no spaces": lambda title: title.replace(" ", ""),
}


def titles_found(typed):
    return [title for title, _ in search.best(typed, sorted({(title, script) for script, title, _ in ROWS}), lambda item: item[:1])]


@pytest.mark.parametrize("variant", TITLES)
def test_a_title_is_found_however_it_is_typed(variant):
    missed = [(script, typed) for script, title in sorted({(script, title) for script, title, _ in ROWS})
              if title not in titles_found(typed := TITLES[variant](title))[:4]]
    assert missed == []


@pytest.mark.parametrize("typed, name", [
    ("zolta lodka", "Żółta łódka"), ("duong", "Đường Tím"), ("smorrebrod", "Smørrebrød Blues"), ("isilti", "IŞILTI"), ("ISILTI", "ışıltı"),
    ("strasse", "Straße"), ("oeuvre", "OEUVRE"), ("ёжик", "Ежик"), ("ґава", "Гава"), ("ガラス", "がらす"), ("からす", "カラス"), ("ﾗﾝﾌﾟ", "ランプ"),
    ("its", "It's a Kettle"), ("it's", "Its a Kettle"), ("it´s", "Its a Kettle"), ("п'ята", "Пʼята"), ("abcde", "Ab-Cd E"), ("ab cd", "Abcde"),
    ("kettle a", "It's a Kettle"), ("bcde", "A Bc-De F"), ("cat dog", "Bobcat Dogma"), ("ΣΑΛΙΓΚΑΡΟΣ", "Σαλιγκάρος")])
def test_letters_that_are_typed_alike_match(typed, name):
    assert search.best(typed, [name], lambda item: (item,)) == [name]


@pytest.mark.parametrize("typed, name", [
    ("cat", "Act"), ("cats", "Cat"), ("cat dog", "Cat"), ("кот", "Ток"), ("か", "ガ"), ("ज़", "ज"), ("कया", "क्या"), ("고양", "고영"), ("蓝", "蓬"),
    ("ab ce", "Ab-Cd E"), ("cat", "Magic Attic"), ("tcat", "Bobcat Catnip"), ("下茶", "月下 茶壶"), ("+", "Plus"), ("???", "What?"), ("", "Cat"), ("  ", "Cat")])
def test_other_names_do_not_match(typed, name):
    assert search.best(typed, [name], lambda item: (item,)) == []


@pytest.mark.parametrize("typed, title, artists, found", [
    ("paperfoxesgreenkettle", "Green Kettle", "The Paper Foxes", True), ("greenkettlethepaper", "Green Kettle", "The Paper Foxes", True),
    ("foxesgreen", "Green Kettle", "The Paper Foxes", True), ("paper kettle", "Green Kettle", "The Paper Foxes", True), ("oxesgreen", "Green Kettle", "The Paper Foxes", False),
    ("cat", "Magic", "Attic", False), ("cat", "Attic", "Magic", False), ("greenfoxes", "Green Kettle", "The Paper Foxes", False)])
def test_a_title_and_its_artist_match_together_from_the_start_of_a_word(typed, title, artists, found):
    score = search.rank(search.asked(typed), search.simplified(title), False, search.simplified(artists))
    assert score == (search.WITH_ARTISTS if found else None)


def test_a_query_of_signs_is_compared_as_typed():
    names = ["Plus", "A+B", "+", "What???", "What?"]
    assert search.best("+", names, lambda item: (item,)) == ["+", "A+B"]
    assert search.best("???", names, lambda item: (item,)) == ["What???"]


def test_the_order_of_the_results():
    names = ["My Overlamp", "A Lamp Shop", "Lamplight", "lamp", "LAMP", "Lamp", "Lamp-post"]
    assert search.best("Lamp", names, lambda item: (item,)) == ["Lamp", "lamp", "LAMP", "Lamplight", "Lamp-post", "A Lamp Shop", "My Overlamp"]


def test_people_are_compared_like_titles():
    films = [{"cast": [{"name": "Zoë O’Fennel"}, {"name": "Someone Else"}]}, {"cast": [{"name": "Zoë O’Fennel", "thumbnail": "p"}]}]
    assert search.people("zoe ofennel", films) == [{"name": "Zoë O’Fennel", "thumbnail": "p", "films": 2}]


def test_a_name_is_simplified_once():
    search.simplified_once.cache_clear()
    for typed in ("tea", "teapot"):
        assert search.best(typed, ["Teapot Song"], lambda item: (item,)) == ["Teapot Song"]
    assert search.simplified_once.cache_info().misses == 1


LINES = [("velvet lantern", ""), ("the velvet lantern", "owls"), ("bobcat", "velvet"), ("vel vet", ""), ("blue", "velvet lantern"), ("crushedvelvet", ""), ("velvet", "velvet")]


@pytest.mark.parametrize("limit", range(search.WHOLE, search.NO_RANK + 1))
@pytest.mark.parametrize("typed", ["velvet", "velvet lantern", "vel", "lantern velvet", "e", "owls velvet"])
def test_a_line_without_the_traces_of_a_rank_does_not_have_it(typed, limit):
    query = search.asked(typed)
    packed, spaced = search.traces(query, limit)
    for name, artists in LINES:
        line = f"\t{name}\t{artists}\n"
        if packed not in line.replace(" ", "") and not (spaced and spaced in line):
            score = search.rank(query, name, True, artists)
            assert score is None or score >= limit
