"""Play on a folder of a library: episodes by season and number, films by the numbers in their names."""
import pytest
from fake_kodi_library import FakeKodi


def episode(show, season, number, file):
    return {"episodeid": hash(file), "tvshowid": hash(show), "showtitle": show, "season": season, "episode": number, "file": file}


def played(area, monkeypatch, library, folder, movies=(), episodes=()):
    module, started = area.module, []
    kodi = FakeKodi(movies, [{"tvshowid": 1}], episodes)
    monkeypatch.setattr(module.kodi, "call", lambda method, params: kodi.call(method, {name: value for name, value in params.items() if name != "filter"}))
    monkeypatch.setattr(module, "current_library", lambda: library)
    monkeypatch.setattr(module, "tree_state", lambda name: {"media_paths": module.source_paths(name)})
    monkeypatch.setattr(module, "start_playlist", lambda files, music, shuffled: started.extend(files))
    module.play_folder(folder, False)
    return started


def test_a_show_plays_by_season_and_episode_with_the_specials_last(area, monkeypatch):
    wanted = [(1, 1), (1, 2), (1, 10), (2, 1), (10, 1), (0, 1)]
    files = {place: f"/tv/Harbour/Season {place[0]}/{'zyxwvu'[at]} {place[1]}.mkv" for at, place in enumerate(wanted)}
    episodes = [episode("Harbour", *place, files[place]) for place in sorted(wanted, reverse=True)]
    assert played(area, monkeypatch, "shows", "/tv/Harbour/", episodes=episodes) == [files[place] for place in wanted]
    assert played(area, monkeypatch, "shows", "/tv/Harbour/Season 1/", episodes=episodes) == [files[place] for place in wanted[:3]]


def test_a_folder_of_several_shows_plays_one_after_the_other(area, monkeypatch):
    episodes = [episode(show, 1, number, f"/tv/{show}/{number}.mkv") for number in (2, 1) for show in ("Pier 10", "Pier 9", "Pier 9 ")]
    assert played(area, monkeypatch, "shows", "/tv/", episodes=episodes) == [f"/tv/{show}/{number}.mkv" for show in ("Pier 9", "Pier 9 ", "Pier 10") for number in (1, 2)]


def test_a_file_with_two_episodes_plays_once(area, monkeypatch):
    episodes = [episode("Harbour", 1, number, "/tv/Harbour/1x1-2.mkv") for number in (1, 2)]
    assert played(area, monkeypatch, "shows", "/tv/", episodes=episodes) == ["/tv/Harbour/1x1-2.mkv"]


@pytest.mark.parametrize("names", [
    ["Part 1.mkv", "part 2.mkv", "Part 10.mkv"],
    ["1/b.mkv", "2/a.mkv", "10/a.mkv"],
    ["a/d.mkv", "a b/c.mkv", "ö\u00b2 1.mkv"],
    ["2 ab.mkv", "10 aa.mkv", "ab 1.mkv"],
])
def test_films_play_in_the_natural_order_of_their_paths(area, monkeypatch, names):
    films = [{"movieid": number, "file": f"/films/{name}"} for number, name in enumerate(names)]
    assert played(area, monkeypatch, "movies", "/films/", movies=films[::-1]) == [film["file"] for film in films]
