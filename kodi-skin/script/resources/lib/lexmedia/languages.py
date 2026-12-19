"""Map language codes to Kodi language names and plural rules."""

# (code, folder of Kodi's language add-on, English name Kodi shows as System.Language, counting rule)
KODI_LANGUAGES = (
    ("en", "en_gb", "English (UK)", "one_other"),
    ("ru", "ru_ru", "Russian", "east_slavic"),
    ("az", "az_az", "Azerbaijani", "one_other"),
    ("bg", "bg_bg", "Bulgarian", "one_other"),
    ("cs", "cs_cz", "Czech", "cs"),
    ("da", "da_dk", "Danish", "one_other"),
    ("de", "de_de", "German", "one_other"),
    ("es", "es_es", "Spanish", "one_other"),
    ("fr", "fr_fr", "French", "zero_one"),
    ("hu", "hu_hu", "Hungarian", "one_other"),
    ("it", "it_it", "Italian", "one_other"),
    ("ja", "ja_jp", "Japanese", "other"),
    ("kk", "kk_kz", "Kazakh", "one_other"),
    ("ko", "ko_kr", "Korean", "other"),
    ("nb", "nb_no", "Norwegian", "one_other"),
    ("nl", "nl_nl", "Dutch", "one_other"),
    ("pl", "pl_pl", "Polish", "pl"),
    ("pt", "pt_br", "Portuguese (Brazil)", "zero_one"),
    ("pt-PT", "pt_pt", "Portuguese", "one_other"),
    ("sv", "sv_se", "Swedish", "one_other"),
    ("tr", "tr_tr", "Turkish", "one_other"),
    ("uz", "uz_uz", "Uzbek", "one_other"),
    ("zh", "zh_cn", "Chinese (Simple)", "other"),
    ("zh-Hant", "zh_tw", "Chinese (Traditional)", "other"),
)
CODES = tuple(code for code, _, _, _ in KODI_LANGUAGES)
FOLDERS = {code: folder for code, folder, _, _ in KODI_LANGUAGES}
KODI_NAMES = {code: name for code, _, name, _ in KODI_LANGUAGES}
RULES = {code: rule for code, _, _, rule in KODI_LANGUAGES}
FORMS = {"other": 1, "one_other": 2, "zero_one": 2, "east_slavic": 3, "pl": 3, "cs": 3}


def code_of(kodi_name):
    """Our code of the name Kodi gives its language (System.Language); English for any other."""
    return next((code for code, name in KODI_NAMES.items() if name == kodi_name), "en")


def form_count(language):
    return FORMS[RULES[language]]


def plural_index(language, number):
    """Which of the forms of a counted phrase a number takes in a language: Unicode CLDR rules for whole numbers."""
    rule, last, pair = RULES[language], number % 10, number % 100
    if rule == "other":
        return 0
    if rule == "one_other":
        return 0 if number == 1 else 1
    if rule == "zero_one":
        return 0 if number in (0, 1) else 1
    if rule == "east_slavic":
        if last == 1 and pair != 11:
            return 0
        return 1 if last in (2, 3, 4) and pair not in (12, 13, 14) else 2
    if rule == "pl":
        if number == 1:
            return 0
        return 1 if last in (2, 3, 4) and pair not in (12, 13, 14) else 2
    return 0 if number == 1 else 1 if number in (2, 3, 4) else 2


class Said(dict):
    """The texts of one language, which also knows which language it is."""
    language = "en"


def said(table, language):
    """The texts of a language from a table of all of them; English for a language the table does not have."""
    code = language if language in table else "en"
    out = Said(table[code])
    out.language = code
    return out


def slug(code):
    return code.replace("-", "_").lower()


def expression_name(code):
    return "lm_lang_" + slug(code)
