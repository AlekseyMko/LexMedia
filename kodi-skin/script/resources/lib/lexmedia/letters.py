"""The letters beside the library: which titles stand under each. Kodi orders them by the sort title or, without one, by the title, without its article."""
import json
import unicodedata
import xml.etree.ElementTree as ET

from .search import unstroked

BAR = "#ABCDEFGHIJKLMNOPQRSTUVWXYZ"
# Letters of other alphabets by their sound, and the Latin ones that Unicode does not take apart.
SOUNDS = {"A": "АЯӘΑÆ", "B": "Б", "C": "ЦЧЋΧ", "D": "ДЂЏΔÐ", "E": "ЕЁЭЄΕƏ", "F": "ФΦ", "G": "ГΓ", "H": "ХҺ", "I": "ИІΙΗ", "J": "ЙЈ", "K": "КΚ", "L": "ЛЉΛ",
          "M": "МΜ", "N": "НЊΝŊ", "O": "ОӨΟΩŒ", "P": "ПΠΨ", "R": "РΡ", "S": "СШЩΣ", "T": "ТΤΘÞ", "U": "УЮҮ", "V": "ВΒ", "X": "Ξ", "Y": "ЫΥ", "Z": "ЗЖЅΖ"}
ALPHABETS = (range(ord("A"), 0x250), range(0x370, 0x530), range(0x1E00, 0x1F00))
PAST_ALPHABETS = "\u1f00"
IN_ONE_RULE = 200  # SQLite refuses a condition more than 1000 levels deep, and every value of a rule is one


def bar_letter(sign):
    """The letter of the bar that a letter stands under, "" for none."""
    capital = sign.upper()[0]
    plain = unstroked(unicodedata.normalize("NFKD", capital)[0])
    return next((letter for one in (capital, plain) for letter in BAR[1:] if one == letter or one in SOUNDS.get(letter, "")), "")


def beginnings():
    """{letter of the bar: the characters under it}. Kodi's database knows the two cases of a to z as one, of other letters it does not."""
    out = {letter: letter for letter in BAR[1:]}
    for sign in (chr(code) for alphabet in ALPHABETS for code in alphabet):
        if sign.isalpha() and not sign.isascii():
            letter = bar_letter(sign)
            if letter:
                out[letter] += sign
    return out


BEGINNINGS = beginnings()
ALL = "".join(sorted("".join(BEGINNINGS.values())))


def articles(text):
    """What Kodi leaves out at the beginning of a title when it sorts: the sort tokens of an addon.xml of a language or of advancedsettings.xml.
    One that ends in _ is passed over, because that stands for any character in a rule."""
    try:
        tokens = [token for tokens in ET.fromstring(text).iter("sorttokens") for token in tokens.iter("token") if token.text]
    except ET.ParseError:
        return ()
    return tuple(token.text + end for token in tokens for end in token.get("separators") or " ._" if end != "_")


def rule(field, operator, values):
    return {"field": field, "operator": operator, "value": values}


def begins(field, letter, skipped=0):
    """The field begins with the letter of the bar, after so many characters."""
    before = "_" * skipped
    if letter != "#":
        return rule(field, "startswith", [before + sign for sign in BEGINNINGS[letter]])
    others = {"and": [rule(field, "isnot", [f"{before}{sign}%" for sign in ALL[at:at + IN_ONE_RULE]]) for at in range(0, len(ALL), IN_ONE_RULE)]}
    return others if skipped else {"or": [rule(field, "greaterthan", [PAST_ALPHABETS]), others]}


def sorted_at(field, letter, without):
    if not without:
        return begins(field, letter)
    lengths = sorted({len(article) for article in without})
    after = [{"and": [rule(field, "startswith", [article for article in without if len(article) == length]), begins(field, letter, length)]} for length in lengths]
    return {"or": [{"and": [begins(field, letter), rule(field, "isnot", [f"{article}%" for article in without])]}, *after]}


def address(letter, without):
    """The rules for the titles under a letter, escaped for an address of Kodi."""
    rules = {"or": [{"and": [rule("sorttitle", "isnot", [""]), sorted_at("sorttitle", letter, without)]},
                    {"and": [rule("sorttitle", "is", [""]), sorted_at("title", letter, without)]}]}
    text = json.dumps(rules, ensure_ascii=False, separators=(",", ":"))
    return text.replace("%", "%25").replace("&", "%26").replace("+", "%2B")
