"""The calls of the helper run in threads of their own, but Kodi must not get two of their questions at once."""
import re
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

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
