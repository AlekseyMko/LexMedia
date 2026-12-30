"""The calls of the helper run in threads of their own, but Kodi must not get two of their questions at once."""
import json
import re
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
sys.path.insert(0, str(LIB))


def test_two_threads_never_ask_kodi_at_once(monkeypatch):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs")}):
        from lexmedia import kodi
        inside, together, answers = [], [], []

        def question(kind):
            def ask(name):
                inside.append(name)
                together.append(len(inside))
                time.sleep(0.002)
                inside.remove(name)
                return f"{kind} {name}"
            return ask

        monkeypatch.setattr(kodi, "xbmc", SimpleNamespace(getInfoLabel=question("label"), getCondVisibility=question("condition")))
        kodi.ask_one_at_a_time()
        threads = [threading.Thread(target=lambda ask=ask, number=number: answers.extend(ask(f"{number}.{at}" if at % 2 else f"Player.Time({number}.{at})") for at in range(10)))
                   for number, ask in enumerate((kodi.xbmc.getInfoLabel, kodi.xbmc.getCondVisibility) * 3)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    assert max(together) == 1 and len(answers) == 60
    assert {answer.split()[0] for answer in answers} == {"label", "condition"}


def test_the_service_sees_to_it_before_its_first_call():
    source = (LIB / "lexmedia/listener.py").read_text(encoding="utf-8")
    serving = source[source.index("def serve("):]
    assert serving.index("kodi.ask_one_at_a_time()") < serving.index("next_episode.forget()") < serving.index('listener.start(["refresh"])')


def test_nobody_hands_the_question_on_for_a_whole_row_of_strings():
    """Each of them would be a label of its own, see kodi.skin_strings."""
    assert [path.name for path in (LIB / "lexmedia").glob("*.py") if re.search(r"xbmc\.getInfoLabel[,)]", path.read_text(encoding="utf-8"))] == ["kodi.py"]


class Kodi:
    """The list of labels: one that is not in it is to be named in a condition before it is asked by itself. Kodi reads a condition in small letters."""

    # Kodi 21.3, GUIInfoManager.cpp: what AddMultiInfo takes into the list, of the kinds of label that the helper asks.
    LISTED = re.compile(r"\(|^Container\.(Content|SortMethod)$|^ListItem\.")

    def __init__(self, **strings):
        self.strings, self.known, self.conditions, self.unsafe, self.asked = strings, set(), [], [], []
        self.told, self.methods, self.warnings = [], [], []

    def json_rpc(self, text):
        """One setting is told by its exact id, capitals counted; a batch of calls gets all its answers at once."""
        given = json.loads(text)
        answers = []
        for one in given if isinstance(given, list) else [given]:
            self.methods.append((one["method"], one["params"].get("setting")))
            values = {setting["id"]: setting["value"] for setting in self.told}
            if one["method"] == "Settings.GetSkinSettings":
                answers.append({"id": one["id"], "result": {"settings": self.told}})
            elif one["params"]["setting"] in values:
                answers.append({"id": one["id"], "result": {"value": values[one["params"]["setting"]]}})
            else:
                answers.append({"id": one["id"], "error": {"code": -32602, "message": "Invalid params."}})
        return json.dumps(answers if isinstance(given, list) else answers[0])

    def label(self, name):
        self.asked.append(name)
        if self.LISTED.search(name) and name not in self.known:
            self.unsafe.append(name)
        return self.strings.get(name[len("Skin.String("):-1].lower(), "") if name.startswith("Skin.String(") else f"text of {name}"

    def condition(self, text):
        self.conditions.append(text)
        self.known.update(text.split(" | "), [name for name in self.asked if name.lower() in text.lower().split(" | ")])
        return False

    def loads_the_skin(self):
        """The strings get other numbers, and the list has the numbers."""
        self.known = {name for name in self.known if not name.startswith("Skin.")}


@pytest.fixture
def asks(monkeypatch):
    """The helper with its questions in turn. told: the settings that Kodi had as it loaded the skin."""
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs")}):
        from lexmedia import kodi as helper
        kodi = Kodi(density="2", late="new")
        kodi.told = [{"id": "density", "type": "string", "value": "2"}, {"id": "both", "type": "boolean", "value": True}]
        monkeypatch.setattr(helper, "NAMED", set())
        monkeypatch.setattr(helper, "xbmc", SimpleNamespace(getInfoLabel=kodi.label, getCondVisibility=kodi.condition, executeJSONRPC=kodi.json_rpc,
                                                            log=lambda text, level: kodi.warnings.append(text), LOGWARNING=2))
        helper.ask_one_at_a_time()
        kodi.helper, kodi.ask = helper, helper.xbmc.getInfoLabel
        yield kodi


def test_a_new_label_is_named_in_a_condition_once(asks):
    for _ in range(3):
        assert asks.ask("Player.Time(secs)") == "text of Player.Time(secs)"
        asks.ask("Container.Content")
    assert asks.conditions == ["Player.Time(secs)", "Container.Content"] and asks.unsafe == []


def test_a_label_that_never_comes_to_the_list_waits_for_nothing(asks):
    for name in ("Player.FilenameAndPath", "Container.FolderPath", "System.CurrentControlID", "$LOCALIZE[257]"):
        assert asks.ask(name) == f"text of {name}"
    assert asks.conditions == []


def test_a_string_of_the_skin_is_no_label_when_kodi_tells_it_with_all_others(asks):
    assert asks.ask("Skin.String(density)") == "2" and asks.asked == [] == asks.conditions


@pytest.mark.parametrize("kept, asked, looks", [("density", "density", ["density"]), ("sort_by", "Sort_By", ["Sort_By", "sort_by"]),
                                                ("PlayerArrows", "PlayerArrows", ["PlayerArrows", "playerarrows"])])
def test_one_string_of_the_skin_is_asked_alone_as_named_and_in_small_letters(asks, kept, asked, looks):
    asks.told = [{"id": kept, "type": "string", "value": "told"}]
    assert asks.ask(f"Skin.String({asked})") == "told"
    assert asks.methods == [("Settings.GetSkinSettingValue", one) for one in looks]
    assert asks.asked == [] == asks.conditions == asks.warnings


def test_a_string_that_kodi_does_not_tell_is_named_and_asked_at_once(asks):
    """The list of all has nothing that the two questions did not find, but for other capitals, and the label finds the string in any."""
    for _ in range(2):
        assert asks.ask("Skin.String(Late)") == "new"
    assert asks.methods == [("Settings.GetSkinSettingValue", "Late"), ("Settings.GetSkinSettingValue", "late")] * 2
    assert asks.conditions == asks.asked == ["Skin.String(Late)"] * 2 and asks.unsafe == asks.warnings == []


def test_strings_that_kodi_does_not_tell_are_named_together_and_asked_once_each(asks):
    names = [f"new_{at}" for at in range(250)]
    assert asks.helper.skin_strings([*names, "density"]) == {**dict.fromkeys((f"Skin.String({name})" for name in names), ""), "Skin.String(density)": "2"}
    assert asks.methods == [("Settings.GetSkinSettings", None)] and len(asks.conditions) == 3
    assert asks.asked == [f"Skin.String({name})" for name in names] and asks.unsafe == []


def test_no_strings_are_no_question(asks):
    assert asks.helper.skin_strings([]) == {} and asks.methods == asks.conditions == asks.asked == []


def test_a_string_that_was_named_before_the_skin_was_loaded_is_named_anew(asks):
    asks.helper.name_labels(["Skin.String(late)", "Player.Time(secs)"])
    asks.loads_the_skin()
    assert asks.ask("Skin.String(late)") == "new" and asks.ask("Player.Time(secs)")
    assert asks.unsafe == [] and asks.conditions == ["Skin.String(late) | Player.Time(secs)", "Skin.String(late)"]


def test_many_strings_are_told_by_one_list_whatever_capitals_kodi_keeps(asks):
    asks.told.append({"id": "PlayerArrows", "type": "string", "value": "seek"})
    said = asks.helper.skin_strings(["playerarrows", "Density"])
    assert said == {"Skin.String(playerarrows)": "seek", "Skin.String(Density)": "2"}
    assert asks.methods == [("Settings.GetSkinSettings", None)] and asks.asked == [] == asks.conditions


@pytest.mark.parametrize("name", ["ListItem.DBTYPE", "ListItem.DBID", "ListItem.FileNameAndPath", "ListItem.Label"])
def test_a_label_of_the_focused_item_is_named_first_too(asks, name):
    assert asks.ask(name) == f"text of {name}"
    assert asks.conditions == [name] and asks.unsafe == []


def test_a_string_that_came_later_is_named_anew_after_each_load_of_the_skin(asks):
    for _ in range(2):
        assert asks.ask("Skin.String(late)") == "new" and asks.ask("Skin.String(both)") == ""
        asks.loads_the_skin()
    assert asks.unsafe == [] and asks.conditions == ["Skin.String(late)", "Skin.String(both)"] * 2


def test_many_labels_are_named_together(asks):
    names = [f"Container(51).ListItemAbsolute({row}).{field}" for row in range(500) for field in ("DBID", "Album")]
    asks.helper.name_labels(names)
    for name in names:
        asks.ask(name)
    assert asks.unsafe == [] and len(asks.conditions) == 10


def test_a_list_that_gets_the_python_of_the_one_before_wraps_nothing_twice(asks):
    before = asks.helper.xbmc.getInfoLabel
    asks.helper.ask_one_at_a_time()
    assert asks.helper.xbmc.getInfoLabel is before
    source = (LIB.parents[1] / "plugin.py").read_text(encoding="utf-8")
    assert source.index("kodi.ask_one_at_a_time()") < source.index("main.directory(")


def test_no_label_has_a_parameter_with_a_capital():
    """In a condition it would be another label. Kodi finds the strings of a skin in any letters."""
    asked = [found for path in (LIB / "lexmedia").glob("*.py") for found in re.findall(r"(?:label|getInfoLabel)\(f?[\"']([^\"']+)", path.read_text(encoding="utf-8"))]
    fixed = [re.sub(r"\{[^}]*\}", "", name) for name in asked if not name.startswith(("Skin.", "$"))]
    assert len(fixed) > 60 and [name for name in fixed if re.search(r"\([^)]*[A-Z]", name)] == []
