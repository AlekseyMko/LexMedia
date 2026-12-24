"""What the viewer has chosen is never lost when Kodi or the device stops in the middle of writing it."""
from pathlib import Path

import pytest

OLD = b'{"kept": ["before"]}'


@pytest.fixture
def choices(area, monkeypatch, tmp_path):
    """{file: what writes it} in a profile where each of them holds something already."""
    from lexmedia import area_edit

    monkeypatch.setattr(area.module.xbmcvfs, "translatePath", lambda path: str(tmp_path / path.rpartition("/")[2]))
    for module in (area_edit, area.music):
        monkeypatch.setattr(module, "xbmcvfs", area.module.xbmcvfs)
    writers = {
        tmp_path / "filters.json": lambda: area.module.apply_filters("movies", {"genre": ["Drama"]}),
        tmp_path / "stations.json": lambda: area.music.write_json("stations.json", {"Station": "/recordings/"}),
        tmp_path / "recent_tags.json": lambda: area_edit.record_recent("genre", ["Drama"]),
    }
    for file in writers:
        file.write_bytes(OLD)
    return writers


def test_a_stop_in_the_middle_keeps_the_choice_before(choices, monkeypatch):
    def cut_short(path, *_, **__):
        path.write_bytes(b"{")
        raise OSError("the power went")

    def not_moved(path, target):
        raise OSError("the power went")

    monkeypatch.setattr(Path, "write_text", cut_short)
    monkeypatch.setattr(Path, "replace", not_moved)
    for file, write in choices.items():
        with pytest.raises(OSError):
            write()
        assert file.read_bytes() == OLD, file.name
        assert sorted(one.name for one in file.parent.iterdir()) == sorted(one.name for one in choices), "nothing is left beside it"


def test_a_choice_is_written(choices):
    for file, write in choices.items():
        write()
        assert b"Drama" in file.read_bytes() or b"Station" in file.read_bytes()
