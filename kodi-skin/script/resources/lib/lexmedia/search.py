"""The results of the search in one list, grouped by kind as the chips over them."""
import unicodedata
from collections import namedtuple
from functools import lru_cache

from . import category_paths, languages
from .translations import HELPER

KINDS = ("movies", "shows", "episodes", "artists", "albums", "songs", "people", "stations")
TEXT = HELPER["search"]["TEXT"]
LIMIT = {"movies": 15, "shows": 10, "episodes": 8, "artists": 6, "albums": 6, "songs": 8, "people": 6, "stations": 6}
ROWS = 48
MUSIC_ROWS = 1000
APOSTROPHES = "'`\u2018\u2019\u201b\u02bb\u02bc\u05f3"
VOWEL_SIGNS, NUKTA, KANA_VOICING, VIRAMA = 0, 7, 8, 9
KATAKANA_AFTER_HIRAGANA = 0x60
AS_TYPED, WHOLE, STARTS, WORD_STARTS, INSIDE, WITH_ARTISTS, NO_RANK = range(7)
Asked = namedtuple("Asked", "typed text words longest packed form")


def texts(language):
    return languages.said(TEXT, language)


class Letters(dict):
    """What a character of a case-folded text becomes: nothing for an accent or an apostrophe, a space for any other sign, katakana for hiragana."""

    def __missing__(self, code):
        letter = chr(code)
        if letter in APOSTROPHES:
            plain = ""
        elif unicodedata.category(letter)[0] == "M":
            plain = letter if unicodedata.combining(letter) in (VOWEL_SIGNS, NUKTA, KANA_VOICING, VIRAMA) else ""
        elif not letter.isalnum():
            plain = " "
        elif "ぁ" <= letter <= "ゖ" or letter in "ゝゞ":
            plain = chr(code + KATAKANA_AFTER_HIRAGANA)
        else:
            plain = unstroked(letter)
        self[code] = plain
        return plain


def unstroked(letter):
    """Unicode has no plain letter for one with a stroke or a hook, but its name does: LATIN SMALL LETTER L WITH STROKE."""
    try:
        return unicodedata.lookup(unicodedata.name(letter, "").split(" WITH ")[0])
    except KeyError:
        return letter


LETTERS = Letters()


def simplified(text):
    """A text without case, accents, apostrophes and punctuation. It goes through upper case because the dotless i folds only from there."""
    if text.isascii():
        folded = text.lower()
    else:
        folded = unicodedata.normalize("NFKD", unicodedata.normalize("NFKD", text.replace("\u00b4", "'")).upper().casefold())
    return " ".join(unicodedata.normalize("NFC", folded.translate(LETTERS)).split())


simplified_once = lru_cache(maxsize=None)(simplified)


def asked(typed):
    """A query ready to compare: `packed` has no spaces, `form` turns a name into what it is compared with. A query of signs only, such as
    "+", is compared as typed, without case."""
    typed = typed.strip()
    text = simplified(typed)
    form = simplified_once if text else str.casefold
    text = text or typed.casefold()
    words = text.split()
    return Asked(typed, text, words, max(words, key=len, default=""), "".join(words), form)


def across_words(packed, text):
    """Whether a query without spaces is in the text, over the end of a word only from the start of one: "cat" is not in "Magic Attic"."""
    if packed not in text.replace(" ", ""):
        return False
    words = text.split()
    return packed in text or any("".join(words[at:]).startswith(packed) for at in range(len(words)))


def rank(query, name, exact=False, artists=""):
    """Lower is better, None does not match. Every word has to occur in the name or together with the artists; spaces may be missing on
    either side. `exact` tells that the name is spelled as typed."""
    packed = name.replace(" ", "")
    if not artists and query.longest not in packed:
        return None
    if packed == query.packed:
        return AS_TYPED if exact else WHOLE
    if packed.startswith(query.packed):
        return STARTS
    if f" {query.text}" in name:
        return WORD_STARTS
    if all(word in name for word in query.words) or across_words(query.packed, name):
        return INSIDE
    if artists and all(word in f"{name} {artists}" for word in query.words):
        return WITH_ARTISTS
    return None


def traces(query, limit):
    """What a line of a name and its artists, each after a tab, has to contain for a rank better than `limit`: the first text when its
    spaces are left out, or the second, if any, as it is."""
    if limit <= STARTS:
        return f"\t{query.packed}\t", ""
    if limit <= WORD_STARTS:
        return f"\t{query.packed}", ""
    if limit <= INSIDE:
        return f"\t{query.packed}", f" {query.text}"
    return query.longest, ""


def score(query, name):
    return rank(query, query.form(name), name == query.typed)


def best(typed, found, names):
    """`names` gives every text of an item that may match."""
    query, ranked = asked(typed), []
    if not query.text:
        return []
    for order, item in enumerate(found):
        ranks = [number for name in names(item) if name and (number := score(query, name)) is not None]
        if ranks:
            ranked.append((min(ranks), order, item))
    return [item for _, _, item in sorted(ranked, key=lambda entry: entry[:2])]


def people(typed, films):
    """Names of the casts that match, with a portrait, the most filmed first."""
    query, ranks, found = asked(typed), {}, {}
    if not query.text:
        return []
    for film in films:
        for person in film.get("cast", []):
            name = person["name"]
            if name not in ranks:
                ranks[name] = score(query, name)
            if ranks[name] is not None:
                held = found.setdefault(name, {"name": name, "thumbnail": "", "films": 0})
                held["films"] += 1
                held["thumbnail"] = held["thumbnail"] or person.get("thumbnail", "")
    return sorted(found.values(), key=lambda person: (ranks[person["name"]], -person["films"], person["name"]))


def grouped(found, only=""):
    """(kind, first of its kind, item) of every row. `only` is the chosen chip. Where they are too many, the kinds with the most give theirs up."""
    counts = {kind: min(len(found.get(kind, [])), ROWS if only else LIMIT[kind]) for kind in KINDS if only in ("", kind)}
    while sum(counts.values()) > ROWS:
        counts[max(counts, key=counts.get)] -= 1
    return [(kind, number == 0, item) for kind, count in counts.items() for number, item in enumerate(found.get(kind, [])[:count])]


def present(found):
    return [kind for kind in KINDS if found.get(kind)]


def spellings(query):
    """Kodi's filter ignores the case of Latin letters only and tells е from ё, so other text is asked in its usual spellings; `best` ranks what comes back."""
    query = query.strip()
    if query.isascii():
        return [query] if query else []
    cases = (query, query.lower(), query.upper(), query.capitalize(), query.title())
    out = []
    for case in cases:
        for text in (case, case.replace("ё", "е").replace("Ё", "Е"), case.replace("е", "ё").replace("Е", "Ё")):
            if text and text not in out:
                out.append(text)
    return out


def music_question(field, query, properties, scope=None):
    """AudioLibrary parameters for the items whose `field` contains the query, enough of them to rank; `scope` is a rule for their folders."""
    named = {"or": [{"field": field, "operator": "contains", "value": text} for text in spellings(query)]}
    return {"filter": category_paths.group("and", [rule for rule in (scope, named) if rule]), "properties": properties,
            "limits": {"start": 0, "end": MUSIC_ROWS}}
