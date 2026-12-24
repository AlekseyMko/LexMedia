"""The queue is kept in one file and the place in it in a small one, so a song that plays on does not write the whole queue every five seconds."""
import json

import pytest
from test_kodi_skin_music_resume import playing  # noqa: F401
from test_kodi_skin_queue_edits import music_area, saved  # noqa: F401

JAZZ = [f"/fixtures/Music/Jazz/{number:03}.flac" for number in range(120)]


@pytest.fixture
def written(playing, monkeypatch):  # noqa: F811
    """(module, player, [(file name, size)] of every write)."""
    area, player = playing
    sizes, replace = [], area.profile_files.replace_contents

    def write(path, contents):
        sizes.append((path.name, len(contents)))
        replace(path, contents)

    monkeypatch.setattr(area.profile_files, "replace_contents", write)
    return area, player, sizes


def after_a_restart(area):
    area.SESSION.update(stamp=None, kept=None)
    return area.read_session()


def test_a_song_that_plays_on_writes_a_few_bytes(written):
    area, player, sizes = written
    player.files = [f"/fixtures/Music/{number:06}/A long name of a song.flac" for number in range(2000)]
    area.keep()
    sizes.clear()
    for player.seconds in range(80, 180, 5):
        area.keep()
    assert len(sizes) >= 20 and sum(size for _, size in sizes) < 5000
    assert after_a_restart(area)[:3] == (player.files, 12, 175)


def test_the_next_song_of_the_queue_writes_a_few_bytes_too(written):
    area, player, sizes = written
    sizes.clear()
    player.at, player.seconds = 13, 1
    area.keep()
    assert sum(size for name, size in sizes if name != "last.json") < 200
    assert after_a_restart(area)[:3] == (JAZZ, 13, 1)


@pytest.mark.parametrize("text", [
    pytest.param(json.dumps({"files": JAZZ, "at": 40, "seconds": 61}), id="release 0.2.0"),
    pytest.param(json.dumps({"files": JAZZ, "at": 40, "seconds": 61, "numbers": list(range(1, 121)), "first": 7}), id="nightly"),
])
@pytest.mark.parametrize("place", ["", '{"queue": "of a queue before", "at": 3, "seconds": 5}'])
def test_a_queue_kept_by_an_earlier_version_comes_back(written, text, place):
    area, player, _ = written
    area.session_file().write_text(text)
    (area.session_file().parent / "place.json").write_text(place)
    assert after_a_restart(area)[:3] == (JAZZ, 40, 61)
    player.at, player.seconds = 40, 66
    for _ in range(2):
        area.keep()
        assert after_a_restart(area)[:3] == (JAZZ, 40, player.seconds)
        player.seconds += 5


@pytest.mark.parametrize("stops_at", range(8))
def test_a_stop_between_two_writes_never_brings_back_a_wrong_song(written, monkeypatch, stops_at):
    """After every step the kept queue is the one before the step or the one after it, never a mixture. The last step brings back a queue that was there before."""
    area, player, _ = written
    replace, left = area.profile_files.replace_contents, [stops_at]

    def write(path, contents):
        if path.name != "last.json":
            left[0] -= 1
            if left[0] < 0:
                raise OSError("the power went")
        replace(path, contents)

    monkeypatch.setattr(area.profile_files, "replace_contents", write)
    other = [f"/fixtures/Music/Rock/{number}.flac" for number in range(30)]
    before = saved(area)
    for files, at, seconds in ((JAZZ, 12, 90), (JAZZ, 50, 10), (other, 5, 20), (other, 5, 25), (other[1:], 4, 30), (JAZZ, 7, 40), (JAZZ, 7, 45)):
        player.files, player.at, player.seconds = list(files), at, seconds
        try:
            area.keep()
        except OSError:
            assert after_a_restart(area)[:3] in (before, (files, at, seconds))
            return
        before = files, at, seconds
        assert after_a_restart(area)[:3] == before


def test_a_place_file_that_is_broken_leaves_the_queue(written):
    area, player, _ = written
    player.seconds = 95
    area.keep()
    for text in ("", "{", "[]", '{"queue": null}', '{"at": 5}'):
        (area.session_file().parent / "place.json").write_text(text)
        files, at, _ = after_a_restart(area)[:3]
        assert (files, at) == (JAZZ, 12)


def test_the_place_goes_with_the_queue(written):
    area, player, _ = written
    player.seconds = 95
    area.keep()
    area.music_forget()
    assert not area.session_file().exists() and not (area.session_file().parent / "place.json").exists()
