from test_kodi_skin_queue_edits import music_area

import pytest


@pytest.mark.parametrize("shuffled", [False, True])
def test_folder_button_plays_only_its_recursive_files(music_area, monkeypatch, tmp_path, shuffled):
    area, player = music_area
    folder = tmp_path / "Selected Album"
    folder.mkdir()
    nested = folder / "Disc 2"
    nested.mkdir()
    for file in (folder / "02.flac", folder / "01.ogg", nested / "01.mp3", folder / "cover.jpg", tmp_path / "Other.flac"):
        file.touch()
    labels = {"Container(51).Position": "1", "Container(51).ListItemNoWrap(3).FileNameAndPath": str(folder),
              "Container(51).ListItemNoWrap(3).Label": "Selected Album"}
    monkeypatch.setattr(area, "label", lambda name: labels.get(name, ""))
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: condition == "Container(51).ListItemNoWrap(3).IsFolder")
    queued = []
    monkeypatch.setattr(area, "queue_up", lambda files, shuffled=False, source="": queued.append((files, shuffled, source)))
    area.COMMANDS.get("music_folder_play", lambda *_: None)("shuffled" if shuffled else "ordered", "4")
    assert queued == [([str(folder / "01.ogg"), str(folder / "02.flac"), str(nested / "01.mp3")], shuffled, "Selected Album")]


def test_folder_buttons_never_queue_parent_row_or_a_song(music_area, monkeypatch):
    area, player = music_area
    monkeypatch.setattr(area, "label", lambda name: ".." if name.endswith(".Label") else "0")
    monkeypatch.setattr(area.xbmc, "getCondVisibility", lambda condition: True)
    monkeypatch.setattr(area, "queue_up", lambda *_args, **_kwargs: pytest.fail("the parent row was played"))
    area.COMMANDS.get("music_folder_play", lambda *_: None)("ordered", "0")
