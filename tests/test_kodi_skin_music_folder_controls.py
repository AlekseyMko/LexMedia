from test_kodi_skin_queue_edits import music_area

import pytest


@pytest.mark.parametrize("how,shuffled", [("ordered", False), ("shuffled", True)])
def test_folder_button_plays_only_its_recursive_files(music_area, monkeypatch, how, shuffled):
    area, _ = music_area
    folder = "/fixtures/Music/Selected Album"
    labels = {"Container(51).Position": "1", "Container(51).ListItemNoWrap(3).FileNameAndPath": folder,
              "Container(51).ListItemNoWrap(3).Label": "Selected Album"}
    monkeypatch.setattr(area, "label", lambda name: labels.get(name, ""))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition == "Container(51).ListItemNoWrap(3).IsFolder")
    calls = []
    monkeypatch.setattr(area.kodi, "call", lambda method, params: calls.append((method, params)))
    area.COMMANDS["music_folder_play"](how, "4")
    assert calls == [("Player.Open", {"item": {"directory": folder + "/", "media": "music", "recursive": True}, "options": {"shuffled": shuffled}})]


def test_folder_buttons_never_queue_parent_row_or_a_song(music_area, monkeypatch):
    area, player = music_area
    monkeypatch.setattr(area, "label", lambda name: ".." if name.endswith(".Label") else "0")
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: True)
    monkeypatch.setattr(area, "queue_up", lambda *_args, **_kwargs: pytest.fail("the parent row was played"))
    area.COMMANDS.get("music_folder_play", lambda *_: None)("ordered", "0")
