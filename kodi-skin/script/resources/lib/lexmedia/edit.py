"""The metadata editor: which fields a kind has, what they show, and the call that writes what changed."""
from . import artwork, menu, tags
from .translations import HELPER

FIELDS = {"title": ("title", "text"), "titleSort": ("sorttitle", "text"), "originalTitle": ("originaltitle", "text"),
          "originallyAvailableAt": ("premiered", "date"), "contentRating": ("mpaa", "text"), "studio": ("studio", "list"),
          "tagline": ("tagline", "text"), "summary": ("plot", "text"), "genre": ("genre", "tags"), "director": ("director", "tags"),
          "writer": ("writer", "tags"), "country": ("country", "tags"), "label": ("tag", "tags"), "collection": ("set", "text")}
TAGS = {"movie": ["genre", "director", "writer", "country", "collection", "label"], "tvshow": ["genre", "label"],
        "episode": ["director", "writer"], "season": []}
BASIC = {"movie": ["title", "titleSort", "originalTitle", "originallyAvailableAt", "contentRating", "studio", "tagline", "summary"],
         "tvshow": ["title", "titleSort", "originalTitle", "originallyAvailableAt", "contentRating", "studio", "summary"],
         "episode": ["title", "originallyAvailableAt", "summary"], "season": ["title"]}
LABELS = {"title": "title", "titleSort": "sortTitle", "originalTitle": "originalTitle", "originallyAvailableAt": "releaseDate",
          "contentRating": "contentRating", "studio": "studio", "tagline": "tagline", "summary": "summary", "genre": "genre",
          "director": "director", "writer": "writer", "country": "country", "label": "label", "collection": "collection",
          "poster": "poster", "background": "background", "logo": "logo"}
TEXT = HELPER["edit"]["TEXT"]


def texts(language):
    return {**TEXT.get(language, TEXT["en"]), **artwork.TEXT.get(language, artwork.TEXT["en"])}


def sections(kind):
    return [("basic", BASIC[kind])] + ([("tags", TAGS[kind])] if TAGS[kind] else []) + [("artwork", artwork.FIELDS[kind])]


def text_sections(kind):
    return [(name, fields) for name, fields in sections(kind) if name != "artwork"]


def prop(kind, field):
    if field == "originallyAvailableAt" and kind == "episode":
        return "firstaired"
    return FIELDS[field][0]


def properties(kind):
    found = ["title", "art"]
    for _, fields in text_sections(kind):
        found += [prop(kind, field) for field in fields]
    return list(dict.fromkeys(found))


def values(item, kind):
    out = {}
    for _, fields in text_sections(kind):
        for field in fields:
            value = item.get(prop(kind, field), "")
            if field == "title" and not value:
                value = item.get("label", "")
            if FIELDS[field][1] == "tags":
                out[field] = tags.clean(value if isinstance(value, list) else [])
            else:
                out[field] = ", ".join(value) if isinstance(value, list) else str(value or "")
    return out


def save_call(kind, ident, original, current):
    method, key = menu.SETTERS[kind]
    changed = {}
    for _, fields in text_sections(kind):
        for field in fields:
            if field not in current:
                continue
            if FIELDS[field][1] == "tags":
                if not tags.same(current[field], original.get(field, [])):
                    changed[prop(kind, field)] = tags.clean(current[field])
            elif current[field] != original.get(field, ""):
                value = current[field]
                if FIELDS[field][1] == "list":
                    value = [part.strip() for part in value.split(",") if part.strip()]
                changed[prop(kind, field)] = value
    return (method, {key: ident, **changed}) if changed else None


def shown(value):
    if isinstance(value, list):
        value = ", ".join(value)
    return " ".join(value.split()) or None


def dialog_date(value):
    parts = value.split("-")
    if len(parts) == 3 and all(part.isdigit() for part in parts) and len(parts[0]) == 4:
        return f"{parts[2]:0>2}/{parts[1]:0>2}/{parts[0]}"
    return ""


def stored_date(answer):
    parts = [part.strip() for part in (answer or "").split("/")]
    if len(parts) == 3 and all(part.isdigit() for part in parts):
        return f"{int(parts[2]):04d}-{int(parts[1]):02d}-{int(parts[0]):02d}"
    return None
