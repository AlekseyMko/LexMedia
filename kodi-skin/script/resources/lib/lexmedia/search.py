"""The results of the search in one list, grouped by kind as the chips over them."""
import unicodedata
from collections import namedtuple

from . import languages

from .translations import HELPER

KINDS = ("movies", "shows", "episodes", "artists", "albums", "songs", "people", "stations")
TEXT = HELPER["search"]["TEXT"]
LIMIT = {"movies": 15, "shows": 10, "episodes": 8, "artists": 6, "albums": 6, "songs": 8, "people": 6, "stations": 6}
ROWS = 48
MUSIC_ROWS = 200
# Songs with a name that starts with a dot somewhere in their path; which of them are hidden depends on the music folders.
DOTTED = {"or": [{"field": "path", "operator": "contains", "value": "/."}, {"field": "path", "operator": "contains", "value": "\\."},
                 {"field": "filename", "operator": "startswith", "value": "."}]}
APOSTROPHES = "'`\u2018\u2019\u201b\u02bb\u02bc\u05f3"
VOWEL_SIGNS, NUKTA, KANA_VOICING, VIRAMA = 0, 7, 8, 9
KATAKANA_AFTER_HIRAGANA = 0x60
AS_TYPED, WHOLE, STARTS, WORD_STARTS, INSIDE, WITH_ARTISTS, NO_RANK = range(7)
Asked = namedtuple("Asked", "typed text words packed form")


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


class Simplified(dict):
    """The simplified form of each name, worked out once while the search is open."""

    def __missing__(self, name):
        self[name] = simplified(name)
        return self[name]


LETTERS, NAMES = Letters(), Simplified()


def simplified(text):
    """A text without case, accents, apostrophes and punctuation. It goes through upper case because the dotless i folds only from there."""
    if text.isascii():
        folded = text.lower()
    else:
        folded = unicodedata.normalize("NFKD", unicodedata.normalize("NFKD", text.replace("\u00b4", "'")).upper().casefold())
    return " ".join(unicodedata.normalize("NFC", folded.translate(LETTERS)).split())


def asked(typed):
    """A query ready to compare: `packed` has no spaces, `form` turns a name into what it is compared with. A query of signs only, such as
    "+", is compared as typed, without case."""
    typed = typed.strip()
    text = simplified(typed)
    form = NAMES.__getitem__ if text else str.casefold
    text = text or typed.casefold()
    words = text.split()
def across_words(packed, text):
    """Whether a query without spaces is in the text, over the end of a word only from the start of one: "cat" is not in "Magic Attic"."""
    if packed not in text.replace(" ", ""):
        return False
    words = text.split()
    return packed in text or any("".join(words[at:]).startswith(packed) for at in range(len(words)))


    return Asked(typed, text, words, "".join(words), form)


def rank(query, name, exact=False, artists=""):
    """Lower is better, None does not match. Every word has to occur in the name or together with the artists; spaces may be missing on
    either side. `exact` tells that the name is spelled as typed."""
    packed = name.replace(" ", "")
    if packed == query.packed:
        return AS_TYPED if exact else WHOLE
    if packed.startswith(query.packed):
        return STARTS
    if f" {query.text}" in name:
        return WORD_STARTS
    if all(word in name for word in query.words) or across_words(query.packed, name):
        return INSIDE
    whole = f"{name} {artists}"
    if artists and (all(word in whole for word in query.words) or across_words(query.packed, whole) or across_words(query.packed, f"{artists} {name}")):
        return WITH_ARTISTS
    return None


def best(typed, found, names):
    """`names` gives every text of an item that may match."""
    query, ranked = asked(typed), []
    if not query.text:
        return []
    for order, item in enumerate(found):
        ranks = [score for name in names(item) if name and (score := rank(query, query.form(name), name == query.typed)) is not None]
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
                ranks[name] = rank(query, query.form(name), name == query.typed)
            if ranks[name] is not None:
                held = found.setdefault(name, {"name": name, "thumbnail": "", "films": 0})
                held["films"] += 1
                held["thumbnail"] = held["thumbnail"] or person.get("thumbnail", "")
    return sorted(found.values(), key=lambda person: (ranks[person["name"]], -person["films"], person["name"]))


def grouped(found, only=""):
    """(kind, first of its kind, item) of every row. `only` is the chosen chip."""
    out = []
    for kind in KINDS:
        if only and kind != only:
            continue
        limit = ROWS if only else LIMIT[kind]
        out += [(kind, number == 0, item) for number, item in enumerate(found.get(kind, [])[:limit])]
    return out[:ROWS]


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


def music_filter(field, query, scope=None):
    """AudioLibrary's filter for the items whose `field` contains the query; `scope` is a rule for their folders."""
    named = {"or": [{"field": field, "operator": "contains", "value": text} for text in spellings(query)]}
    return {"and": [scope, named]} if scope else named


def music_question(field, query, properties, scope=None, dropped=0):
    """AudioLibrary parameters for the matching items, enough of them to rank even when `dropped` of them do not count."""
    return {"filter": music_filter(field, query, scope), "properties": properties, "limits": {"start": 0, "end": MUSIC_ROWS + dropped}}
