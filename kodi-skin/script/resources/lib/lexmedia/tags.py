"""Tag lists: what a typed tag does to them, which tags are suggested, and the tags used last."""
from . import menu

SUGGESTIONS, RECENT_LIMIT = 12, 20

def clean(tags):
    return [one.strip() for one in tags if one and one.strip()]


def known(tags, text):
    return any(one.lower() == text.lower() for one in tags)


def added(tags, text):
    tag = (text or "").strip()
    if not tag or known(tags, tag):
        return None
    return [*tags, tag]


def removed(tags, at):
    return [one for number, one in enumerate(tags) if number != at]


def visible(suggestions, tags):
    applied = {one.lower() for one in tags}
    return [one for one in suggestions if one.lower() not in applied][:SUGGESTIONS]


def merged(recent, library, existing):
    seen = {one.lower() for one in existing}
    out = []
    for tag in [*recent, *library]:
        if tag.lower() not in seen:
            seen.add(tag.lower())
            out.append(tag)
    return out


def recent(store, field, tags):
    cleaned = clean(tags)
    if not cleaned:
        return store
    kept = list(store.get(field, []))
    for tag in reversed(cleaned):
        kept = [one for one in kept if one.lower() != tag.lower()]
        kept.insert(0, tag)
    return {**store, field: kept[:RECENT_LIMIT]}


def same(left, right):
    return set(clean(left)) == set(clean(right))


def library_call(kind, field):
    method = "VideoLibrary.GetTags" if field == "label" else "VideoLibrary.GetGenres"
    return method, {"type": kind}


def library_names(kind, field, answer):
    key = "tags" if field == "label" else "genres"
    return [one["label"] for one in answer.get(key, [])]


def quick_call(kind, ident, tags):
    method, key = menu.SETTERS[kind]
    return method, {key: ident, "tag": clean(tags)}
