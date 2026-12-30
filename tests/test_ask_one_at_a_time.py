"""The calls of the helper run in threads of their own, but Kodi must not get two of their questions at once."""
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
        threads = [threading.Thread(target=lambda ask=ask, number=number: answers.extend(ask(f"{number}.{at}") for at in range(10)))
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

    def __init__(self, **strings):
        self.strings, self.known, self.conditions, self.unsafe, self.asked = strings, set(), [], [], []

    def label(self, name):
        self.asked.append(name)
        if ("(" in name or name in ("Container.Content", "Container.SortMethod")) and name not in self.known:
            self.unsafe.append(name)
        return self.strings.get(name[len("Skin.String("):-1], "") if name.startswith("Skin.String(") else f"text of {name}"

    def condition(self, text):
        self.conditions.append(text)
        self.known.update(text.split(" | "), [name for name in self.asked if name.lower() in text.lower().split(" | ")])
        return False

    def loads_the_skin(self):
        """The strings get other numbers, and the list has the numbers."""
        self.known = {name for name in self.known if not name.startswith("Skin.")}


@pytest.fixture
def asks(monkeypatch):
    """The helper with its questions in turn. told: the settings that Kodi tells in one answer."""
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcgui", "xbmcvfs")}):
        from lexmedia import kodi as helper
        kodi = Kodi(density="2", late="new")
        kodi.told = [{"id": "density", "type": "string", "value": "2"}, {"id": "both", "type": "boolean", "value": True}]
        monkeypatch.setattr(helper, "NAMED", set())
        monkeypatch.setattr(helper, "xbmc", SimpleNamespace(getInfoLabel=kodi.label, getCondVisibility=kodi.condition))
        monkeypatch.setattr(helper, "call", lambda method, _: {"settings": kodi.told})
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
