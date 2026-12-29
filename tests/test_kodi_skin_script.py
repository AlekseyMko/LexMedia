import json
import subprocess
import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
sys.path.insert(0, str(LIB))

from lexmedia import backdrops, continue_watching, libraries, panel  # noqa: E402

USUAL = libraries.sound({})


def movie(number, played, **more):
    return {"movieid": number, "title": f"Film {number}", "year": 2000, "file": f"/{number}.mkv", "lastplayed": played,
            "resume": {"position": 60, "total": 600}, **more}


def episode(number, show, played, position=0):
    return {"episodeid": number, "tvshowid": show, "title": "Pilot", "showtitle": f"Show {show}", "season": 1, "episode": number,
            "file": f"/{show}-{number}.mkv", "lastplayed": played, "resume": {"position": position, "total": 600}}


def test_continue_row_is_newest_first_and_mixed():
    rows = continue_watching.merge([movie(1, "2026-01-01")], [episode(2, 7, "2026-03-01", 30)], [(episode(5, 8, ""), "2026-02-01")])
    assert [row["label"] for row in rows] == ["Show 7", "Show 8", "Film 1"]
    assert rows[0]["subtitle"] == "S1 E2 · Pilot"


def test_show_with_a_started_episode_does_not_offer_the_next_one():
    rows = continue_watching.merge([], [episode(2, 7, "2026-03-01", 30)], [(episode(3, 7, ""), "2026-03-01")])
    assert [row["dbid"] for row in rows] == [2]


def test_show_with_several_started_episodes_offers_the_one_played_last():
    rows = continue_watching.merge([], [episode(3, 7, "2026-03-02", 590), episode(4, 7, "2026-03-03", 30), episode(2, 8, "2026-03-01", 30)], [])
    assert [row["dbid"] for row in rows] == [4, 2]


def test_continue_row_is_limited():
    assert len(continue_watching.merge([movie(n, str(n)) for n in range(50)], [], [])) == continue_watching.LIMIT


def test_collect_asks_for_the_next_episode_of_every_show_in_progress():
    asked = []

    def call(method, params):
        asked.append((method, params))
        if method.endswith("GetInProgressTVShows"):
            return {"tvshows": [{"tvshowid": 8, "lastplayed": "2026-02-01"}]}
        return {"episodes": [episode(5, 8, "")]} if params.get("tvshowid") == 8 else {}
    assert [row["dbid"] for row in continue_watching.collect(call, USUAL, {})] == [5]
    assert [params.get("filter") for _, params in asked] == [continue_watching.IN_PROGRESS] * 2 + [None] * 2, "every library is there, so none is asked for"


def test_collect_offers_the_episode_after_the_last_watched_not_the_first_unwatched():
    season = [{**episode(1, 8, ""), "playcount": 0}] + [{**episode(n, 8, "2026-02-01"), "playcount": 1} for n in (2, 3, 4)] + [
        {**episode(5, 8, ""), "playcount": 0}]

    def call(method, params):
        if method.endswith("GetInProgressTVShows"):
            return {"tvshows": [{"tvshowid": 8, "lastplayed": "2026-02-01"}]}
        return {"episodes": season} if params.get("tvshowid") == 8 else {}
    assert [row["dbid"] for row in continue_watching.collect(call, USUAL, {})] == [5]


def test_collect_offers_the_next_unwatched_episode_instead_of_a_watched_one_seen_again():
    again = {**episode(2, 8, "2026-03-01", 30), "playcount": 1}
    season = [{**episode(1, 8, "2026-02-01"), "playcount": 1}, again, {**episode(3, 8, ""), "playcount": 0}]

    def call(method, params):
        if method.endswith("GetInProgressTVShows"):
            return {"tvshows": [{"tvshowid": 8, "lastplayed": "2026-03-01"}]}
        if params.get("filter") == continue_watching.IN_PROGRESS:
            return {"episodes": [again]}
        return {"episodes": season} if params.get("tvshowid") == 8 else {}
    assert [row["dbid"] for row in continue_watching.collect(call, USUAL, {})] == [3]


def test_collect_leaves_out_a_show_with_nothing_left_to_watch():
    seen = [{**episode(n, 8, "2026-02-01"), "playcount": 1} for n in (1, 2)]

    def call(method, params):
        if method.endswith("GetInProgressTVShows"):
            return {"tvshows": [{"tvshowid": 8, "lastplayed": "2026-02-01"}]}
        return {"episodes": seen} if params.get("tvshowid") == 8 else {}
    assert continue_watching.collect(call, USUAL, {}) == []


def test_wide_picture_is_the_still_of_an_episode_and_the_fanart_of_a_film():
    art = {"thumb": "t", "fanart": "f", "landscape": "l", "poster": "p"}
    assert continue_watching.art({"dbtype": "episode", "art": art})["landscape"] == "t"
    assert continue_watching.art({"dbtype": "movie", "art": art})["landscape"] == "f"
    assert continue_watching.art({"dbtype": "movie", "art": {"poster": "p"}})["landscape"] == "p"


def test_backdrop_fades_to_nothing_at_the_left_and_the_bottom():
    assert backdrops.opacity(0, 0) == backdrops.opacity(1, 1) == 0
    assert backdrops.opacity(1, 0) == pytest.approx(backdrops.OPACITY)


def test_only_new_changed_or_lost_backdrops_are_due():
    index = {"movie-1": [backdrops.VERSION, "a"], "movie-2": [backdrops.VERSION, "old"], "movie-3": [backdrops.VERSION, "c"]}
    pictures = [("movie-1", "a"), ("movie-2", "b"), ("movie-3", "c"), ("movie-4", "d")]
    assert backdrops.due(pictures, index, {backdrops.file_of("movie-1"), backdrops.file_of("movie-2")}) == [("movie-2", "b"), ("movie-3", "c"), ("movie-4", "d")]


RENDER = """
import io, sys
sys.path.insert(0, sys.argv[1])
from PIL import Image
from lexmedia import backdrops
raw = io.BytesIO()
Image.new("RGB", (1920, 1080), (200, 0, 0)).save(raw, "JPEG")
out = Image.open(io.BytesIO(backdrops.render(raw.getvalue(), *backdrops.mask(Image))))
print(out.mode, *out.size, *out.getpixel((319, 0)), out.getpixel((0, 0))[3], out.getpixel((319, 125))[3])
"""


def test_backdrop_picture():
    result = subprocess.run([sys.executable, "-c", RENDER, str(LIB)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    mode, width, height, red, green, blue, alpha, left, bottom = result.stdout.split()
    assert (mode, int(width), int(height)) == ("RGBA", backdrops.WIDTH, backdrops.HEIGHT)
    assert int(red) > 190 and int(green) < 10 and int(blue) < 10
    assert abs(int(alpha) - 255 * backdrops.OPACITY) <= 2
    assert int(left) <= 1 and int(bottom) <= 1


def test_backdrops_of_removed_films_are_unused():
    one, two = backdrops.file_of("movie-1"), backdrops.file_of("movie-2")
    assert backdrops.unused([("movie-1", "a")], {one, two}) == {two}
    assert backdrops.unused([], {one}) == set()


def test_bake_removes_what_the_library_no_longer_has(tmp_path):
    for name in ("movie-1", "movie-2"):
        (tmp_path / backdrops.file_of(name)).write_bytes(b"")
    (tmp_path / "index.json").write_text(json.dumps({"movie-1": [backdrops.VERSION, "a"], "movie-2": [backdrops.VERSION, "b"]}))

    def call(method, params):
        return {"movies": [{"movieid": 1, "art": {"fanart": "a"}}]} if method.endswith("GetMovies") and "filter" not in params else {}
    assert backdrops.bake(backdrops.wanted(call, USUAL, {}), tmp_path, None, lambda: False) == (0, 0, [])
    assert {file.name for file in tmp_path.iterdir()} == {backdrops.file_of("movie-1"), "index.json"}
    assert list(json.loads((tmp_path / "index.json").read_text())) == ["movie-1"]


SAY = panel.texts("ru")


def stream(index, name, codec, channels, **more):
    return {"index": index, "name": name, "language": "rus", "codec": codec, "channels": channels, **more}


@pytest.mark.parametrize("name, codec, channels, detail", [
    ("Movie Dubbing - AC3 5.1(side)", "ac3", 6, "Movie Dubbing · AC3 · 5.1"),
    ("HDrezka 18+ (DUB) - AAC-LC stereo", "aac_lc", 2, "HDrezka 18+ (DUB) · AAC · Стерео"),
    ("AC3 stereo", "ac3", 2, "AC3 · Стерео"),
    ("", "dtshd_ma", 8, "DTS-HD MA · 7.1"),
])
def test_audio_row_details(name, codec, channels, detail):
    rows = panel.audio_rows([stream(0, name, codec, channels)], 0, lambda code: "Russian", SAY)
    assert (rows[0]["label"], rows[0]["detail"], rows[0]["chosen"]) == ("Russian", detail, True)


def test_stream_without_a_language_has_a_name():
    assert panel.audio_rows([stream(1, "", "ac3", 2)], 0, lambda code: "", SAY)[0]["label"] == "#2"


@pytest.mark.parametrize("seconds, said", [(0.05, "0.05 s earlier"), (-0.2, "0.2 s later"), (0, "0 s")])
def test_delay_reads_as_kodi_counts_it_a_positive_delay_plays_ahead(seconds, said):
    assert panel.delay_text(seconds, "en") == said


def test_delay_is_the_last_row_of_both_track_lists():
    tracks = [stream(0, "", "ac3", 6), stream(1, "", "ac3", 2)]
    audio = panel.audio_rows(tracks, 0, lambda code: "Russian", SAY, delay="0 s")
    subtitles = panel.subtitle_rows([{"index": 0, "language": "eng", "name": "Full"}], 0, True, lambda code: "English", SAY, delay="0 s")
    assert [row["choice"] for row in audio] == ["audio:0", "audio:1", "action:AudioDelay"]
    assert [row["choice"] for row in subtitles] == ["subtitles:off", "subtitles:0", "action:SubtitleDelay"]


def test_subtitles_off_is_first_and_chosen_when_they_are_off():
    streams = [{"index": 0, "language": "eng", "name": "Full"}]
    off = panel.subtitle_rows(streams, 0, False, lambda code: "English", SAY)
    on = panel.subtitle_rows(streams, 0, True, lambda code: "English", SAY)
    assert [row["chosen"] for row in off] == [True, False]
    assert [row["chosen"] for row in on] == [False, True]


@pytest.mark.parametrize("choice, action", [
    ("audio:2", ("rpc", "Player.SetAudioStream", {"stream": 2})),
    ("subtitles:off", ("rpc", "Player.SetSubtitle", {"subtitle": "off"})),
    ("subtitles:1", ("rpc", "Player.SetSubtitle", {"subtitle": 1, "enable": True})),
    ("window:osdvideosettings", ("window", "osdvideosettings")),
    ("speed", ("page", "speed")),
    ("speed:1.2", ("speed", 1.2)),
    ("", None), ("audio:", None), ("audio:x", None), ("other:1", None),
])
def test_what_a_choice_does(choice, action):
    assert panel.command(choice) == action


def test_every_row_leads_somewhere():
    for row in panel.settings_rows(1.0, SAY) + panel.speed_rows(1.1, SAY):
        assert panel.command(row["choice"])


def test_tempo_steps():
    assert panel.tempo_steps(1.0, 1.3) == 3
    assert panel.tempo_steps(1.5, 0.8) == -7


def test_a_card_to_continue_has_the_steps_of_its_bar():
    films = continue_watching.merge([movie(1, "2026-01-01")], [], [(episode(2, 7, ""), "2025-01-01")])
    begun, following = (continue_watching.row({**one, "art": {"thumb": "t"}}) for one in films)
    assert begun["played"] == 5 and begun["dbtype"] == "movie" and begun["dbid"] == 1
    assert following["played"] == "" and following["thumb"] == "t"


def test_library_names_follow_the_chosen_language():
    import re
    from lexmedia import titles
    areas = LIB.parents[2] / "src/areas"
    for file in areas.glob("*/strings.json"):
        for number, texts in json.loads(file.read_text()).items():
            assert not re.search("[а-яА-ЯёЁіїєІЇЄ]", texts["en"]), (file.parent.name, number, texts["en"])
    home = json.loads((areas / "home/strings.json").read_text())
    names = {"31951": ["Cartoons", "Мультфильмы"], "31956": ["Movies", "Фильмы"], "31957": ["Music", "Музыка"], "31958": ["Radio", "Радио"], "31959": ["TV shows", "Сериалы"]}
    assert {number: [home[number]["en"], home[number]["ru"]] for number in names} == names
    for language, words in (("en", ("Movies", "TV shows", "Cartoons", "Music", "Radio")), ("ru", ("Фильмы", "Сериалы", "Мультфильмы", "Музыка", "Радио"))):
        say = titles.texts(language)
        assert tuple(say[key] for key in ("lib_movies", "lib_shows", "lib_cartoons", "lib_music", "lib_radio")) == words


def test_every_area_the_dispatcher_asks_has_pages_and_commands():
    import ast
    package = LIB / "lexmedia"
    main = ast.parse((package / "main.py").read_text())
    areas = next(node.value.elts for node in main.body if isinstance(node, ast.Assign) and node.targets[0].id == "AREAS")
    commands = {}
    for area in (name.id for name in areas):
        tree = ast.parse((package / f"{area}.py").read_text())
        names = {target.id for node in tree.body if isinstance(node, ast.Assign) for target in node.targets if isinstance(target, ast.Name)}
        assert {"PAGES", "COMMANDS"} <= names, area
        mapping = next(node.value for node in tree.body if isinstance(node, ast.Assign)
                       and any(isinstance(target, ast.Name) and target.id == "COMMANDS" for target in node.targets))
        for key in mapping.keys:
            assert key.value not in commands, (key.value, commands.get(key.value), area)
            commands[key.value] = area
