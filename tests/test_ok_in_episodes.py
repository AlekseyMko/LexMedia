"""OK in a list of episodes plays at once. What an add-on calls so may hold other rows too: a next page, all of its menus, a row that only does something."""
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from kodi_walk import decided

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"


FOLDER, MEDIA = "ListItem.IsFolder", "Player.HasMedia"
ADDON, PLAYABLE = "String.StartsWith(Container.FolderPath,plugin://)", "String.IsEqual(ListItem.Property(IsPlayable),true)"
PLAYS, OPENS = ["Action(Play)"], ["Action(Select)"]


@pytest.mark.parametrize("content, facts, done", [
    ("episodes", (), PLAYS), ("episodes", (MEDIA,), ["PlayerControl(Stop)", *PLAYS]), ("episodes", (ADDON, PLAYABLE), PLAYS),
    ("episodes", (FOLDER,), OPENS), ("episodes", (FOLDER, ADDON, MEDIA), OPENS), ("episodes", (ADDON,), OPENS), ("episodes", (ADDON, MEDIA), OPENS),
    ("movies", (), OPENS), ("", (FOLDER,), OPENS)])
def test_ok_plays_an_episode_and_opens_everything_else(monkeypatch, content, facts, done):
    monkeypatch.syspath_prepend(str(LIB))
    for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
        monkeypatch.delitem(sys.modules, name)
    for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
        monkeypatch.setitem(sys.modules, name, Mock())
    from lexmedia import keys
    asked, state = [], {*facts}

    def act(command):
        asked.append(command)
        if command == "PlayerControl(Stop)":
            state.discard(MEDIA)
    monkeypatch.setattr(keys.xbmc, "getInfoLabel", {"Container.Content": content, "System.CurrentControlId": "50"}.get)
    monkeypatch.setattr(keys.xbmc, "getCondVisibility", lambda condition: decided(condition, state.__contains__))
    monkeypatch.setattr(keys.xbmc, "executebuiltin", act)
    keys.select({50})
    assert asked == done
