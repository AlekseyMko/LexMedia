import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
sys.path.insert(0, str(LIB))

from lexmedia import music  # noqa: E402

EN, RU = music.texts("en"), music.texts("ru")


def test_sort_by_date_and_both_ways():
    tiles = [{"label": "b", "added": 3}, {"label": "a", "added": 1}, {"label": "c", "added": 2}]
    assert [tile["label"] for tile in music.arranged(tiles, "name", False)] == ["b", "a", "c"]
    assert [tile["label"] for tile in music.arranged(tiles, "date", True)] == ["b", "c", "a"]
    assert music.sort_of("") == ("name", False)
    assert music.sort_of("date,desc") == ("date", True)
    assert music.sort_of("size,asc") == ("name", False)


@pytest.mark.parametrize("number, words", [(1, "1 трек"), (2, "2 трека"), (5, "5 треков"), (11, "11 треков"), (21, "21 трек"), (112, "112 треков"), (266, "266 треков")])
def test_russian_counts(number, words):
    assert music.counted(number, RU, "tracks") == words


def test_facts_count_tracks_and_show_the_duration():
    assert music.facts("", 266, "18:36:48", RU) == "266 треков · 18 ч 37 мин"
    assert music.facts("2001", 9, "36:51", RU) == "2001 · 9 треков · 37 мин"
    assert music.facts("0", 1, "", EN) == "1 track"
    assert music.facts("", 1, "", music.texts("de")) == "1 Track"
    assert music.facts("", 12, "", music.texts("de")) == "12 Tracks"
    assert music.facts("", 0, "", EN) == ""


def test_a_stations_songs_folder_is_found_by_its_name_or_chosen(tmp_path):
    root = "/fixtures/Music/Radio/"
    assert music.songs_folder("RP Rock", {}, root) == "/fixtures/Music/Radio/RP Rock/"
    assert music.songs_folder("RP Rock", {"RP Rock": "/x/y"}, root) == "/x/y/"
    assert music.station_of("/x/y/", {"RP Rock": "/x/y/"}, root) == "RP Rock"
    assert music.station_of("/fixtures/Music/Radio/RP Rock/", {}, root) == "RP Rock"
    assert music.station_of("/fixtures/Music/Jazz/", {}, root) == ""
    assert music.station_of(music.station_page("Boot & Liquor", {}, "/nowhere/"), {}, "/nowhere/") == "Boot & Liquor"


def test_the_stations_folder_is_looked_for_in_both_places_the_recorder_cuts_into():
    music_radio, cuts = "/fixtures/Music/Radio", "/fixtures/Radio"
    songs = {f"{music_radio}/Groove Salad/", f"{cuts}/BAGeL Radio/"}.__contains__
    roots = (f"{music_radio}/", f"{cuts}/")
    assert music.station_page("Groove Salad", {}, roots, songs) == f"{music_radio}/Groove Salad/"
    assert music.station_page("BAGeL Radio", {}, roots, songs) == f"{cuts}/BAGeL Radio/"
    assert music.station_page("Drone Zone", {}, roots, songs).startswith(music.STATION)
    assert music.station_page("Groove Salad", {"Groove Salad": f"{cuts}/BAGeL Radio"}, roots, songs) == f"{cuts}/BAGeL Radio/"
    assert music.roots_of("", ("/fixtures/Music",)) == (f"{music_radio}/",)
    assert music.roots_of("/a/b") == ("/a/b/",)


def test_a_station_page_is_the_real_songs_folder():
    page = music.station_page("BAGeL Radio", {}, ("/fixtures/Radio/",), lambda folder: True)
    assert page == "/fixtures/Radio/BAGeL Radio/"
    assert music.station_of(page, {}, ("/fixtures/Radio/",)) == "BAGeL Radio"


def test_a_stations_sheet_offers_automatic_only_with_a_chosen_folder():
    assert [row["choice"] for row in music.sheet("station", EN, station="RP Rock")[1]] == ["station:folder"]
    title, rows = music.sheet("station", EN, station="RP Rock", override=True)
    assert title == "RP Rock" and [row["choice"] for row in rows] == ["station:folder", "station:auto"]


def test_sheets_mark_what_is_chosen():
    title, rows = music.sheet("sort", EN, sort="date,desc")
    assert title == "Sort by"
    assert [row["choice"] for row in rows if row["chosen"]] == ["way:desc", "sort:date"]
    assert [row["label"] for row in music.sheet("library", RU)[1] if row["chosen"]] == ["Музыка"]
    assert [row["label"] for row in music.sheet("library", RU)[1]] == ["Мультфильмы", "Фильмы", "Музыка", "Радио", "Сериалы"]
    assert [row["label"] for row in music.sheet("library", EN, current="radio")[1] if row["chosen"]] == ["Radio"]
    assert [row["label"] for row in music.sheet("library", EN, hidden=lambda flag: flag in ("hide_movies", "hide_cartoons"))[1]] == ["Music", "Radio", "TV shows"]
    assert [row["choice"] for row in music.sheet("now", EN, station="X")[1]] == ["page", "open:sleep"]
    assert [row["choice"] for row in music.sheet("now", EN)[1]] == ["folder", "info", "open:sleep"]
    assert [music.sheet("now", music.texts(code))[1][1]["label"] for code in ("en", "de")] == ["Track information", "Track-Informationen"]


def test_music_more_offers_refresh_then_localized_manage_libraries():
    _, rows = music.sheet("more", RU, manage="Управление библиотеками")
    assert [row["label"] for row in rows] == ["Обновить", "Управление библиотеками"]
    assert [row["choice"] for row in rows] == ["refresh", "run:NotifyAll(script.lexmedia,manage_libraries)"]


def test_every_text_exists_in_both_languages():
    assert music.TEXT["en"].keys() == music.TEXT["ru"].keys()


def test_backdrop_is_small_and_translucent():
    image_module = pytest.importorskip("PIL.Image")
    import io
    raw = io.BytesIO()
    image_module.new("RGB", (640, 360), (200, 30, 30)).save(raw, "PNG")
    made = image_module.open(io.BytesIO(music.blurred(raw.getvalue())))
    assert made.size == (512, 288)
    assert made.getpixel((256, 144))[3] == 56


def test_files_of_the_script_name_their_encoding():
    """Kodi 22 from the flatpak runs Python with ASCII as the default."""
    import re
    lost = [f"{file.name}: {call}" for file in sorted((LIB / "lexmedia").glob("*.py"))
            for call in re.findall(r"\.(?:read_text|write_text)\((?:[^()]|\([^()]*\))*\)", file.read_text()) if "encoding=" not in call]
    assert [name for name in lost if name.startswith(("area_music", "music", "wrap"))] == []


def test_the_station_head_has_no_record_button_and_the_logo_is_fitted(skin_built):
    built = skin_built
    everything = "".join(path.read_text() for path in (built / "uhd").glob("*.xml"))
    assert "music_hours" not in everything and "lm.page.hours" not in everything and "Record.png" not in everything
    assert 'id="5391"' in (built / "uhd/MyMusicNav.xml").read_text()
    fitted = re.findall(r'<aspectratio scalediffuse="false">keep</aspectratio>\s*<texture[^>]*>\$VAR\[LM_NowCover\]', (built / "uhd/MyPlaylist.xml").read_text())
    assert len(fitted) >= 2


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_the_playing_screen_shows_kodis_visualisation_under_a_shade_or_the_blurred_cover(skin_built, canvas):
    window = ET.parse(skin_built / canvas / "MyPlaylist.xml").getroot()
    picture, shade, cover, front = window.findall("controls/control")
    assert (picture.get("type"), picture.findtext("visible")) == ("visualisation", "$EXP[lm_visualisation]")
    assert (shade.findtext("visible"), shade.find("animation").get("start"), shade.find("animation").get("end")) == ("$EXP[lm_visualisation]", "75", "75")
    assert (cover.findtext("texture"), cover.findtext("visible")) == ("$INFO[Window(home).Property(lm.now.blur)]", "![$EXP[lm_visualisation]]")
    assert [(control.findtext("width"), control.findtext("height")) for control in (picture, shade)] == [(cover.findtext("width"), cover.findtext("height"))] * 2
    assert window.find("animation") is None, "a fading window would show the visualisation without its shade"
    assert all("LM_NowFades" in [include.text for include in control.findall("include")] for control in (cover, front))


def test_the_playing_screen_takes_its_text_colours_from_the_theme(skin_built):
    window = ET.parse(skin_built / "uhd/MyPlaylist.xml").getroot()
    colours = [node.text for node in window.iter("textcolor") if node.text != "00FFFFFF"]
    assert colours and all(colour.startswith("$VAR[") for colour in colours)


def test_back_from_the_queue_leads_to_where_it_was_opened(skin_built):
    window = ET.parse(skin_built / "uhd/MyPlaylist.xml").getroot()
    controls = {control.get("id"): control for control in window.iter("control")}
    queue = ("911", "26", "21", "913", "50", "811", "812")
    assert all([include.text for include in controls[number].findall("include")] == ["LM_QueueBack"] and controls[number].find("onback") is None for number in queue)
    back = next(include for path in (skin_built / "uhd").glob("*.xml") for include in ET.parse(path).getroot().findall("include") if include.get("name") == "LM_QueueBack")
    unmarked = "String.IsEmpty(Window(home).Property(lm.np.queue))"
    assert [(way.get("condition"), way.text) for way in back.iter("onback")] == [(unmarked, "708"), ("!" + unmarked, "Action(PreviousMenu)"), ("!" + unmarked, "SetFocus($VAR[LM_QueueFrom])")]
    came_from = next(found for path in (skin_built / "uhd").glob("*.xml") for found in ET.parse(path).getroot().findall("variable") if found.get("name") == "LM_QueueFrom")
    assert [(value.get("condition"), value.text) for value in came_from] == [("$EXP[lm_bar_radio] + !$EXP[lm_queue_behind]", "8000"), (None, "8008")], "an emptied queue under a station has no button"
    clear = "ClearProperty(lm.np.queue,home)"
    assert clear not in [node.text for node in window.findall("onload")], "the mark has to last as long as the queue is open"
    assert clear in [node.text for node in window.findall("onunload")]
    assert controls["708"].findtext("onfocus") == clear


def test_the_open_queue_has_an_arrow_that_closes_it_like_back(skin_built):
    window = ET.parse(skin_built / "uhd/MyPlaylist.xml").getroot()
    queue = next(control for control in window.iter("control") if control.get("id") == "7100")
    arrow = next(control for control in queue.iter("control") if control.get("id") == "912")
    unmarked = "String.IsEmpty(Window(home).Property(lm.np.queue))"
    assert [(way.get("condition"), way.text) for way in arrow.findall("onclick")] == [
        (unmarked, "SetFocus(708)"), ("!" + unmarked, "Action(PreviousMenu)"), ("!" + unmarked, "SetFocus($VAR[LM_QueueFrom])")]
    assert arrow.findtext("onfocus") == "SetProperty(lm.queue.open,1,home)"
    assert [include.text for include in arrow.findall("include")] == ["LM_QueueBack"]
    assert "lexmedia/icons/KeyboardArrowDown.png" in [texture.text for texture in queue.iter("texture")]


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_the_queue_stays_open_when_the_pointer_leaves_it(skin_built, canvas):
    """The pointer beside the list takes the focus from it; only the way up to the playing screen and leaving the window close the queue."""
    window = ET.parse(skin_built / canvas / "MyPlaylist.xml").getroot()
    controls = {control.get("id"): control for control in window.iter("control")}
    empty = "String.IsEmpty(Window(home).Property(lm.queue.open))"
    slides = [move.get("condition") for move in controls["7001"].findall("animation[@effect='slide']")]
    assert slides == [f"!{empty} + ![$EXP[lm_reduced]]", f"!{empty} + $EXP[lm_reduced]"]
    assert "ControlGroup(7100)" not in ET.tostring(window, encoding="unicode")
    mark, clear = "SetProperty(lm.queue.open,1,home)", "ClearProperty(lm.queue.open,home)"
    inside = [control for control in controls["7100"].iter("control") if control.get("type") in ("button", "list")]
    assert {"911", "26", "913", "21", "50", "811", "812", "5410", "5427"} <= {control.get("id") for control in inside}
    assert all(mark in [node.text for node in control.findall("onfocus")] for control in inside)
    assert [number for number, control in controls.items() if number and clear in [node.text for node in control.findall("onfocus")]] == ["708"]
    assert {clear, "ClearProperty(lm.now.path,home)"} <= {node.text for node in window.findall("onunload")}
    assert controls["911"].findtext("onleft") == "912", "the arrow is for the keys too"


def test_the_open_queue_gets_its_focus_back_when_the_pointer_took_it(skin_built):
    """With nothing focused Back would leave the window past LM_QueueBack. A control that hands the focus on does it after Back, in the next window."""
    timer = next(timer for timer in ET.parse(skin_built / "xml/Timers.xml").findall("timer") if timer.findtext("name") == "lm_queue_focus")
    lost = ("Window.IsActive(musicplaylist) + !String.IsEmpty(Window(home).Property(lm.queue.open))"
            " + [Player.HasAudio | [!Player.HasMedia + !String.IsEmpty(Window(home).Property(lm.last))]] + !ControlGroup(7100).HasFocus + !System.HasActiveModalDialog")
    again = "Integer.IsGreaterOrEqual(Skin.TimerElapsedSecs(lm_queue_focus),1)"
    assert (timer.findtext("start"), timer.findtext("stop")) == (lost, f"![{lost}] | {again}"), "a pointer that keeps moving takes the focus again"
    songs = "Integer.IsGreater(Container(50).NumItems,0)"
    assert [(way.get("condition"), way.text) for way in timer.findall("onstart")] == [(songs, "SetFocus(50)"), (f"!{songs}", "SetFocus(911)")]
    window = ET.parse(skin_built / "uhd/MyPlaylist.xml").getroot()
    assert not window.find(".//control[@id='704']").findall("onfocus")


def the_bar(built, canvas):
    return next(include for path in (built / canvas).glob("*.xml") for include in ET.parse(path).getroot().findall("include") if include.get("name") == "LM_MiniPlayer")


def lit(bar, number):
    """The button and the pictures beside it that show while it has the focus."""
    group = next(control for control in bar.iter("control") if any(child.get("id") == number for child in control.findall("control")))
    return group.find(f"control[@id='{number}']"), [child for child in group.findall("control[@type='image']") if child.findtext("visible") == f"Control.HasFocus({number})"]


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
@pytest.mark.parametrize("number", [str(number) for number in range(8000, 8009)])
def test_a_button_of_the_bar_is_lit_by_the_same_focus_as_its_icon(skin_built, canvas, number):
    """Kodi can leave a button's own focus flag on when the pointer went from a list under the bar to the button; Control.HasFocus tells the truth."""
    button, light = lit(the_bar(skin_built, canvas), number)
    assert [button.find(look) is not None and not button.findtext(look) for look in ("texturefocus", "texturenofocus")] == [True, True]
    assert len(light) == 1
    assert [light[0].findtext(side) for side in ("left", "top", "width", "height")] == [button.findtext(side) for side in ("left", "top", "width", "height")]


def tint(picture):
    """(colour role, share) of a picture that fills the bar with a thin coat of a theme colour."""
    fade = picture.find("animation[@effect='fade']")
    assert fade is not None and (fade.get("start"), fade.get("time"), fade.get("condition")) == (fade.get("end"), "0", "true")
    return re.search(r"_([A-Za-z]+)\]?$", picture.find("texture").get("colordiffuse"))[1], float(fade.get("start")) / 100


def coated(top, bottom, share):
    return [above * share + below * (1 - share) for above, below in zip(top, bottom)]


def test_the_focus_on_the_body_of_the_bar_shows_in_every_theme(skin_built):
    from builder.tokens import tokens
    from lexmedia.palette import channels
    bar = the_bar(skin_built, "uhd")
    (_, coat), (_, (focus,)) = bar.findall("definition/control/control[@type='image']")[:2], lit(bar, "8000")
    (role, share), (focus_role, focus_share) = tint(coat), tint(focus)
    assert (role, focus_role) == ("text", "text")
    themes = {name: theme for name, theme in tokens()["themes"]["palettes"].items() if name != "over_video"}
    assert {theme["dark"] for theme in themes.values()} == {True, False}
    for name, theme in themes.items():
        text, surface = channels(theme["text"]), channels(theme["surface"])
        rest = coated(text, surface, share)
        focused = coated(text, rest, focus_share)
        assert min(abs(one - other) for one, other in zip(rest, focused)) > 15, name
        if theme["dark"]:
            rest_before = coated((237, 237, 237), surface, 20 / 255)
            focused_before = coated((255, 255, 255), rest_before, 31 / 255)
            assert max(abs(one - other) for one, other in zip(rest + focused, rest_before + focused_before)) < 5, name


@pytest.mark.parametrize("number,end,click", [("8005", "lm_queue_first", "PlayerControl(Previous)"), ("8002", "lm_queue_last", "PlayerControl(Next)")])
def test_next_and_previous_keep_the_focus_at_the_ends_of_the_queue(skin_built, number, end, click):
    """A disabled button cannot hold the focus, so a press that led to the end of the queue left nothing focused."""
    button, _ = lit(the_bar(skin_built, "uhd"), number)
    assert button.find("enable") is None
    step = "-1" if number == "8005" else "1"
    assert [(way.get("condition"), way.text) for way in button.findall("onclick")] == [
        (f"Player.HasAudio + [PVR.IsPlayingRadio | ![$EXP[{end}]]]", click),
        (f"$EXP[lm_idle] + !$EXP[lm_idle_radio] + ![$EXP[{end}]]", f"NotifyAll(script.lexmedia,music_resume|{step})")]
    colours = next(found for path in (skin_built / "uhd").glob("*.xml") for found in ET.parse(path).getroot().findall("variable") if found.get("name") == f"LM_MiniColour_{number}")
    at_the_end = f"!PVR.IsPlayingRadio + $EXP[{end}]"
    faint = [(value.get("condition"), re.search(r"_([A-Za-z]+)\]?$", value.text)[1]) for value in colours.findall("value")][:4]
    station = "$EXP[lm_idle_radio]"
    assert faint == [(f"{station} + Control.HasFocus({number}) + ![$EXP[lm_pointer]]", "onFocusMuted"), (station, "textFaint"), (f"{at_the_end} + Control.HasFocus({number}) + ![$EXP[lm_pointer]]", "onFocusMuted"), (at_the_end, "textFaint")], "faint ink on the lit circle has the colour of the circle"
