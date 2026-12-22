"""The one way from the skin to its Python: no interpreter of its own for a call."""
import json
import re
import sys
from pathlib import Path

import pytest

SKIN = Path(__file__).parents[1] / "kodi-skin"
sys.path[:0] = [str(SKIN), str(SKIN / "script/resources/lib")]

from lexmedia import calls as heard  # noqa: E402


@pytest.fixture
def calls():
    from builder import calls
    return calls


def test_a_call_becomes_a_message_with_its_values_in_one_piece(calls):
    assert calls.written("<onclick>LexMedia(ok,$INFO[ListItem.DBTYPE],12,play)</onclick>") == \
        "<onclick>NotifyAll(script.lexmedia,ok|$INFO[ListItem.DBTYPE]|12|play)</onclick>"


def test_a_bracket_inside_a_value_does_not_end_the_call(calls):
    assert calls.written("LexMedia(person,$ESCINFO[Window(home).Property(a)],x);") == "NotifyAll(script.lexmedia,person|$ESCINFO[Window(home).Property(a)]|x);"


@pytest.mark.parametrize("text", ["LexMedia(ok,12", "LexMedia(ok,a|b)"])
def test_a_broken_call_stops_the_build(calls, text):
    with pytest.raises(calls.CallError):
        calls.written(text)


def test_the_script_reads_what_the_builder_writes():
    assert heard.arguments("script.lexmedia", 'Other.person|"Киану Ривз"|"Neo, the One"') == ["person", "Киану Ривз", "Neo, the One"]
    assert heard.arguments("script.lexmedia", 'Other.person|"A"|""') == ["person", "A", ""]


@pytest.mark.parametrize("sender, method", [("xbmc", "Other.ok"), ("script.lexmedia", "Player.OnPlay")])
def test_messages_of_others_are_left_alone(sender, method):
    assert heard.arguments(sender, method) is None


def test_nothing_in_the_skin_starts_an_interpreter_for_a_call(skin_out, skin_built):
    target = skin_built
    ours = [*target.glob("uhd/*.xml"), *(file for file in target.glob("xml/*.xml") if "LexMedia" in file.name), target / "xml/Timers.xml", skin_out / "lexmedia.xml"]
    for file in ours:
        text = file.read_text()
        assert "RunScript" not in text and "RunPlugin" not in text and "LexMedia(" not in text, file.name
    lists = {page for file in ours for page in re.findall(r"<content[^>]*>plugin://script\.lexmedia/(\w+)", file.read_text())}
    assert lists == set(), "a list of the skin would start an interpreter"
    assert "<reuselanguageinvoker>true</reuselanguageinvoker>" in (SKIN / "script/addon.xml").read_text()
    for file in (SKIN / "script").rglob("*.py"):
        assert not re.search(r"Run(Script|Plugin|Addon)\(", file.read_text().split('"""', 2)[-1]), file.name


def test_the_ways_of_a_control_are_read_through_the_includes(tmp_path):
    from builder import ways
    (tmp_path / "Includes.xml").write_text('<includes><include name="B"><param name="down">8</param><definition><control type="button" id="$PARAM[id]">'
                                           "<ondown>$PARAM[down]</ondown><onup>noop</onup></control></definition></include></includes>")
    (tmp_path / "Home.xml").write_text('<window><controls><include content="B"><param name="id">5</param></include><include content="B"><param name="id">6</param>'
                                       '<param name="down">5</param></include></controls></window>')
    found = ways.controls(tmp_path)["Home.xml"]
    assert found[5]["ondown"] == ["8"] and found[6]["ondown"] == ["5"] and found[5]["onup"] == []


def test_the_screens_of_the_crawl_are_windows_of_the_skin():
    files = {file.name for file in (SKIN / "src").rglob("*.xml")}
    screens = json.loads((SKIN / "lab/crawl-screens.json").read_text())
    assert {screen["file"] for screen in screens.values()} <= files


def test_every_call_of_the_skin_has_its_command(skin_out):
    known = set()
    for file in (SKIN / "script/resources/lib/lexmedia").glob("area_*.py"):
        known |= set(re.findall(r'"(\w+)": ', file.read_text().split("COMMANDS = ")[1]))
    asked = {name for file in skin_out.rglob("*.xml") for name in re.findall(r"NotifyAll\(script\.lexmedia,(\w+)", file.read_text())}
    assert asked and asked <= known


def test_modules_ask_each_other_only_for_what_is_there():
    """Check cross-module references without loading Kodi's embedded interpreter."""
    library = SKIN / "script/resources/lib/lexmedia"
    texts = {file.stem: file.read_text() for file in library.glob("*.py")}
    defined = {name: set(re.findall(r"^(?:def|class) (\w+)|^([A-Za-z_]\w*)(?:, \w+)* = ", text, re.M)) for name, text in texts.items()}
    defined = {name: {part for found in pairs for part in found if part} | set(re.findall(r"\b([A-Z][A-Z_0-9]+)\b(?=.* = )", texts[name])) for name, pairs in defined.items()}
    missing = []
    for name, text in texts.items():
        imported = {one for line in re.findall(r"^from \. import (.+)$", text, re.M) for one in line.split(", ")}
        missing += [f"{name}: {module}.{part}" for module in imported for part in set(re.findall(rf"(?<![\w.\"'{{]){module}\.(\w+)", text))
                    if module in defined and part not in defined[module]]
    assert missing == []
