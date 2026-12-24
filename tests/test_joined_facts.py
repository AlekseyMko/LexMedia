"""Facts in one line are parted by a dot, and only facts that are there."""
import itertools
import re
import xml.etree.ElementTree as ET

import pytest


def variables(skin):
    found = {}
    for path in (skin / "xml").glob("Includes_LexMedia_*.xml"):
        root = ET.parse(path).getroot()
        found |= {variable.get("name"): variable.findall("value") for variable in root.iter("variable")} | {expression.get("name"): expression.text for expression in root.iter("expression")}
    return found


def written(text, known, facts):
    """What Kodi writes for a label: an info without a value takes its prefix and suffix along."""
    def variable(found):
        value = next((value for value in known[found[1]] if not value.get("condition") or holds(value.get("condition"), facts, known)), None)
        return written(value.text or "", known, facts) if value is not None else ""

    def info(found):
        name, _, rest = found[1].partition(",")
        prefix, _, suffix = rest.partition(",")
        return f"{prefix}{facts[name]}{suffix}" if facts.get(name) else ""
    text = re.sub(r"\$VAR\[(\w+)\]", variable, text)
    text = re.sub(r"\$LOCALIZE\[\d+\]", "min", text)
    return re.sub(r"\[/?UPPERCASE\]", "", re.sub(r"\$INFO\[([^\]]*)\]", info, text))


def holds(condition, facts, known):
    condition = re.sub(r"\$EXP\[(lm_list_\w+)\]", lambda asked: str(holds(known[asked[1]], facts, known)), condition)
    condition = re.sub(r"String\.IsEmpty\(([\w.()]+?)\)(?=[\s\]]|$)", lambda asked: str(not facts.get(asked[1])), condition)
    condition = condition.replace("ListItem.IsFolder", "False").replace("String.IsEqual(ListItem.DBTYPE,episode)", str("ListItem.Episode" in facts))
    condition = condition.replace("Integer.IsGreater(ListItem.Duration(secs_total),0)", str("ListItem.Duration(m)" in facts))
    condition = re.sub(r"(?:String\.IsEqual|Integer\.IsGreater)\([\w.()]+,[\w .-]+\)|Skin\.\w+\(\w+\)|\$EXP\[\w+\]", "False", condition)
    words = condition.replace("!", " not ").replace("+", " and ").replace("|", " or ").replace("[", "(").replace("]", ")")
    assert not re.sub(r"True|False|not|and|or|[() ]", "", words), words
    return eval(words)  # noqa: S307 - only the words checked above


EPISODE = "Container(860).ListItem."
LINES = {
    "song information": ("DialogMusicInfo.xml", "ListItem.ReleaseDate", ("ListItem.Genre", "ListItem.Mood", "ListItem.ReleaseDate")),
    "song heading": ("DialogMusicInfo.xml", "LM_MusicInfoSub", ("ListItem.Artist", "ListItem.Album", "ListItem.Year")),
    "video information": ("DialogVideoInfo.xml", "ListItem.Year", ("ListItem.TVShowTitle", "ListItem.Year", "ListItem.Duration", "ListItem.Genre")),
    "episode": (None, "LM_EpisodeFacts", tuple(EPISODE + name for name in ("Duration(mins)", "Premiered", "VideoResolution", "AudioCodec"))),
    "library list": (None, "LM_ListFacts", ("ListItem.Mpaa", "ListItem.Year", "ListItem.Duration", "ListItem.Rating")),
    "library list of episodes": (None, "LM_ListFacts", ("ListItem.Episode", "ListItem.Mpaa", "ListItem.Year", "ListItem.Duration", "ListItem.Rating")),
    "song": (None, "LM_RowDetail", ("ListItem.Artist", "ListItem.Album", "ListItem.Duration(m)")),
    "song of an artist's list": (None, "LM_RowArtist", ("ListItem.Artist", "ListItem.Duration(m)")),
}


def line(skin, known, window, mark):
    if window is None:
        return f"$VAR[{mark}]"
    labels = [label.text for label in ET.parse(skin / "xml" / window).getroot().iter("label") if label.text]
    whole = [text for text in labels if written_facts(text, known) & {mark} or f"$VAR[{mark}]" in text]
    return max(whole, key=len)


def written_facts(text, known, seen=()):
    found = set(re.findall(r"\$INFO\[([\w.()]+)", text))
    for name in set(re.findall(r"\$VAR\[(\w+)\]", text)) - set(seen):
        for value in known.get(name, []):
            found |= written_facts(value.text or "", known, (*seen, name))
    return found


@pytest.mark.parametrize("name", LINES)
def test_a_dot_stands_only_between_two_facts(skin_built, name):
    window, mark, fields = LINES[name]
    known = variables(skin_built)
    text = line(skin_built, known, window, mark)
    for present in itertools.product((True, False), repeat=len(fields)):
        facts = {field: f"fact{number}" for number, field in enumerate(fields) if present[number]}
        if "ListItem.Duration" in facts:
            facts["ListItem.Duration(m)"] = facts["ListItem.Duration"]
        parts = [part.strip() for part in re.split(r"[·•]", written(text, known, facts))]
        assert len(parts) == max(1, sum(present)) and (all(parts) or not any(present)), (present, parts)
