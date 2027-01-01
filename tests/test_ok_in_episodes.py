"""OK in a list of episodes plays at once. What an add-on calls so may hold folders too: a next page, or all of its menus."""
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"


@pytest.mark.parametrize("content, folder, media, done", [
    ("episodes", False, False, ["Action(Play)"]), ("episodes", True, False, ["Action(Select)"]), ("episodes", True, True, ["Action(Select)"]),
    ("episodes", False, True, ["PlayerControl(Stop)", "Action(Play)"]), ("movies", False, False, ["Action(Select)"]), ("", True, False, ["Action(Select)"])])
def test_ok_plays_an_episode_and_opens_a_folder(monkeypatch, content, folder, media, done):
    monkeypatch.syspath_prepend(str(LIB))
    for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
        monkeypatch.delitem(sys.modules, name)
    for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
        monkeypatch.setitem(sys.modules, name, Mock())
    from lexmedia import keys
    asked, state = [], {"Player.HasMedia": media, "ListItem.IsFolder": folder}

    def act(command):
        asked.append(command)
        if command == "PlayerControl(Stop)":
            state["Player.HasMedia"] = False
    monkeypatch.setattr(keys.xbmc, "getInfoLabel", {"Container.Content": content, "System.CurrentControlId": "50"}.get)
    monkeypatch.setattr(keys.xbmc, "getCondVisibility", state.__getitem__)
    monkeypatch.setattr(keys.xbmc, "executebuiltin", act)
    keys.select({50})
    assert asked == done
