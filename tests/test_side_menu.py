"""The side menu and the chips of Home by places: the helper prints what stands in each, the skin draws and opens it. Walked through with states of libraries.py, own
libraries among them."""
import re
import xml.etree.ElementTree as ET
from random import Random

import pytest
from kodi_walk import Walk

from builder.areas import home, shared
from builder.template import SCALE
from lexmedia import home_places, libraries

TEXTS = {**home_places.NAMES, "libraries": 31941, "live_tv": 31942, "favourites": 1036, "search": 137, "files": 744, "home": 31940, "playing": 31944, "settings": 5}
FIXED = {"9001": "home", "9002": "playing", "9006": "settings", "9010": "power"}
MUSIC = ("Player.HasAudio", "Player.HasMedia", "Integer.IsGreater(Playlist.Length(music),0)")
HERE = "Window.Property(xmlfile)"  # the walk leaves this name as it is
VIDEO = {"movies","shows", *libraries.SLOTS}


def with_own(state, *made):
    for kind, value in made:
        state = libraries.add(kind, "tags", [value], state)
    return state


def full():
    """Every entry that there can be, the own ones with odd names."""
    names = ["Kids, Fun (2)", "1984", "[B]Bold[/B]", "Tom & Jerry", 'say "hi"', "Anime", "Кино", "x"]
    state = with_own(libraries.from_settings("4213", {"menu_favourites"}), *(("shows" if at % 3 else "movies", name) for at, name in enumerate(names)))
    return {**state, "no_menu": []} | {"no_menu": ["libraries"]}


STATES = {"usual": libraries.from_settings("", ()), "joined": libraries.from_settings("", {"no_menu_libraries", "menu_favourites"}), "full": full(), "everything": {**full(), "no_menu": []},
          "own and hidden": libraries.move_entry("search", libraries.set_hidden("own2", libraries.set_hidden("movies", with_own(libraries.from_settings("", ()), ("movies", "Kids"), ("shows", "Anime")), True), True), -1),
          "nothing": {**libraries.from_settings("", set(libraries.HIDES.values())), "no_menu": [*libraries.USUAL]}}
EVERY = pytest.mark.parametrize("state", STATES.values(), ids=STATES.keys())


def strings(state):
    return {f"Skin.String({name})": text for name, text in libraries.printed(state, {}).items()}


class Menu(Walk):
    def __init__(self, built, state, file="Home.xml", window="home", library="", facts=(), look="", **properties):
        super().__init__(built, file, {**strings(state), "Skin.String(library)": library, "Skin.String(menu_look)": look, **{name.replace("_", "."): text for name, text in properties.items()}}, [f"Window.IsActive({window})", *facts])

    def entry(self, number=None):
        number = str(number or self.at)
        return FIXED.get(number) or self.properties.get(f"Skin.String(entry_{int(number) - 9020})", "")

    def rows(self):
        """{entry: its number}, from the top."""
        rows = [int(row.get("id")) - 100 for row in self.one(9100).findall("control") if self.holds(row.findtext("visible"))]
        found = {self.entry(row): str(row) for row in rows}
        assert len(found) == len(rows)
        return found

    def ok(self, entry):
        """What OK on an entry does beside what it forgets first."""
        self.done, self.at = [], self.rows()[entry]
        self.click()
        return self.done


def inks(menu, number, dialog=False):
    """The colours of the icon of an entry and of its name. dialog: one lies above, and Kodi asks that, not the window of the menu, for a focus that a colour names."""
    drawn = [one for one in menu.parents[menu.one(number)].iter("control") if menu.shown(one)]
    colours = [colour for one in drawn for colour in (one.findtext("textcolor"), *(texture.get("colordiffuse") for texture in one.findall("texture") if not re.search("circle|pill", texture.text))) if colour]
    at, menu.at = menu.at, "" if dialog else menu.at
    said, menu.at = {menu.value(colour) for colour in colours}, at
    return said


def name_of(entry, state):
    return libraries.name_of(entry, state) if entry in state["own"] else f"$LOCALIZE[{TEXTS[entry]}]"


@EVERY
@pytest.mark.parametrize("plays", [(), MUSIC], ids=["silence", "music"])
def test_the_menu_shows_what_the_helper_printed_with_home_on_top_and_settings_at_the_bottom(skin_built, state, plays):
    menu = Menu(skin_built, state, facts=plays)
    rows = menu.rows()
    assert [*rows] == ["home", *(["playing"] if plays else []), *libraries.menu(state), "settings"]
    for entry in libraries.menu(state):
        row = menu.one(int(rows[entry]) + 100)
        assert menu.value(row.find(".//control[@type='label']").findtext("label")) == name_of(entry, state)
        pictures = [menu.value(one.findtext("texture")) for one in row.iter("control") if one.get("type") == "image" and menu.shown(one)]
        assert [one for one in pictures if "/icons/" in one] == [f"lexmedia/icons/{libraries.shown([entry], state)[0][2]}.png"]


@EVERY
@pytest.mark.parametrize("plays", [(), MUSIC], ids=["silence", "music"])
def test_up_and_down_lead_to_the_neighbour(skin_built, state, plays):
    menu = Menu(skin_built, state, facts=plays)
    rows = [*menu.rows(), "power"]
    menu.focus(9001)
    down = [menu.entry(), *(menu.key("ondown").entry() for _ in rows[1:])]
    assert down == rows and menu.key("ondown").entry() == "power"
    up = [menu.key("onup").entry() for _ in rows[1:]]
    assert up == rows[-2::-1] and menu.key("onup").entry() == "home" and not menu.refused


@pytest.mark.parametrize("window, file", [("home", "Home.xml"), ("1140", "Custom_1140_LexMediaLibrary.xml")])
def test_ok_opens_each_kind_of_entry_in_its_own_way(skin_built, window, file):
    state, here = {**full(), "no_menu": []}, window == "1140"
    for shown in (state, {**state, "no_menu": ["libraries"]}):
        menu = Menu(skin_built, shown, file, window, library="own1")
        for entry in libraries.menu(shown):
            wanted = {"libraries": [] if here else ["ActivateWindow(1140)"], "music": ["ActivateWindow(Music,plugin://script.lexmedia/albums,return)"], "radio": ["NotifyAll(script.lexmedia,radio)"],
                      "live_tv": ["NotifyAll(script.lexmedia,live_tv)"], "favourites": ["ActivateWindow(favouritesbrowser)"], "search": ["ActivateWindow(1107)"], "files": ["NotifyAll(script.lexmedia,files)"]}
            video = [f"Skin.SetString(library,{entry})", "NotifyAll(script.lexmedia,opened)" if here else "ActivateWindow(1140)"]
            assert menu.ok(entry) == (video if entry in VIDEO else wanted[entry]), entry


def test_an_entry_that_was_left_on_a_page_or_in_a_folder_brings_it_back(skin_built):
    menu = Menu(skin_built, full(), lm_pages_kept="own1 own3 search", lm_left_radio="/x/")
    for entry in libraries.menu(full()):
        done = [text.replace("\ufdd0", "|") for text in menu.ok(entry)]
        assert (done == [f"NotifyAll(script.lexmedia,page_restore|{entry})"]) == (entry in ("own1", "own3", "search")), entry
        assert (done == [f"NotifyAll(script.lexmedia,music_restore|{entry})"]) == (entry == "radio"), entry


@pytest.mark.parametrize("library", ["movies", "own3"])
def test_the_section_on_the_screen_forgets_its_page_and_goes_to_its_top(skin_built, library):
    menu = Menu(skin_built, full(), "Custom_1141_LexMediaPage.xml", "1141", library, lm_pages_kept=f"shows {library}", lm_from="library")
    assert [text.replace("\ufdd0", "|") for text in menu.ok(library)] == [f"NotifyAll(script.lexmedia,page_forget|{library})", f"Skin.SetString(library,{library})", "ActivateWindow(1140)"]
    menu = Menu(skin_built, full(), "Custom_1140_LexMediaLibrary.xml", "1140", library)
    menu.ok(library)
    assert menu.at == "302"
    assert [entry for entry in menu.rows() if entry != library and menu.ok(entry) is not None and menu.at == "302"] == []


SECTIONS = [("1140", "", "", "movies"), ("1140", "movies", "", "movies"), ("1140", "own4", "", "own4"), ("1141", "own4", "library", "own4"), ("1141", "own4", "home", "home"), ("1141", "own4", "search", "search"),
            ("music", "own4", "", "music"), ("music", "own4", "home", "home"), ("radiochannels", "", "", "radio"), ("tvguide", "", "", "live_tv"), ("favouritesbrowser", "", "", "favourites"),
            ("1107", "movies", "", "search"), ("videos", "movies", "", "files"), ("home", "movies", "", "home"), ("1160", "movies", "", "settings")]


@pytest.mark.parametrize("window, library, origin, section", SECTIONS)
def test_one_entry_is_the_section_on_the_screen(skin_built, window, library, origin, section):
    menu = Menu(skin_built, full(), window=window, library=library, lm_from=origin)
    assert [entry for entry, number in menu.rows().items() if menu.holds(menu.one(int(number) + 200).findtext("visible"))] == [section]
    assert inks(menu, menu.rows()[section]) == {"lm_text"}
    assert menu.entry(menu.variable("LM_MenuWayIn")) == section
    held = {"movies", "own4", "music", "radio"}
    for left_out, due in (((), section), ((*libraries.KINDS, *libraries.SLOTS), "libraries" if section in held else section), ((section,), "libraries") if section in held else ((), section)):
        beside = Menu(skin_built, {**full(), "no_menu": [*left_out]}, window=window, library=library, lm_from=origin)
        assert [entry for entry, number in beside.rows().items() if beside.holds(beside.one(int(number) + 200).findtext("visible"))] == [due], left_out
        assert beside.entry(beside.variable("LM_MenuWayIn")) == due


def test_a_section_that_the_menu_leaves_out_leads_to_home(skin_built):
    state = libraries.set_hidden("own4", libraries.set_in_menu("live_tv", full(), False), True)
    for window, library in (("1140", "own4"), ("tvchannels", "")):
        menu = Menu(skin_built, state, window=window, library=library)
        assert menu.variable("LM_MenuWayIn") == "9001"
    menu = Menu(skin_built, STATES["own and hidden"], window="1140")
    assert menu.variable("LM_MenuWayIn") == "9001", "Movies without a name of their own, and a place with nothing in it"


@pytest.mark.parametrize("left", ["home", "own5", "files", "settings", "playing"])
def test_the_menu_opens_on_the_entry_it_was_left_from_wherever_that_stands_now(skin_built, left):
    before = Menu(skin_built, full(), facts=MUSIC)
    before.focus(before.rows()[left])
    before.key("onright")
    assert before.properties["lm.menu.last"] == left
    moved = full()
    for _ in range(4):
        moved = libraries.move_entry("own5", libraries.move_entry("files", moved, -1), -1)
    after = Menu(skin_built, moved, window="1107", facts=MUSIC, lm_menu_last=left, lm_menu_last_in=HERE)
    assert after.focus(9009) is None and after.entry() == left
    gone = libraries.delete("own5", libraries.set_in_menu("files", moved, False))
    after = Menu(skin_built, gone, window="1107", lm_menu_last=left, lm_menu_last_in=HERE)
    assert after.entry(after.variable("LM_MenuWayIn")) == (left if left in ("home", "settings") else "search")
    for last, window in ((left, "Home.xml"), ("", HERE)):  # OK clears what was noted, but not where
        elsewhere = Menu(skin_built, moved, window="1107", lm_menu_last=last, lm_menu_last_in=window)
        assert elsewhere.entry(elsewhere.variable("LM_MenuWayIn")) == "search"


def test_ten_rows_stand_in_the_middle_and_more_go_on_under_a_fade(skin_built):
    entries = libraries.menu(full())
    assert len(entries) == 16
    for many in range(len(entries) + 1):
        state = {**full(), "no_menu": ["libraries", *entries[many:]]}
        for plays in ((), MUSIC):
            menu = Menu(skin_built, state, facts=plays)
            around, rows = menu.one(9100), len(menu.rows())
            height, gap, row = (float(text) / SCALE for text in (around.findtext("height"), around.findtext("itemgap"), menu.one(9101).findtext("height")))
            top = float(around.findtext("top")) / SCALE
            slides = menu.holds(around.find("animation").get("condition"))
            fits = rows * (row + gap) - gap <= height - 28
            assert slides == fits, (rows, plays)
            assert top + height + (28 if rows * (row + gap) - gap > height - 28 and slides else 0) <= 645, "Power stands below"
    parent = Menu(skin_built, full()).parents[around]
    fades = [one for one in parent.findall("control[@type='image']") if "fade_down" in (one.findtext("texture") or "")]
    assert [(one.findtext("visible"), one.find("texture").get("flipy"), float(one.findtext("top")) / SCALE) for one in fades] == [
        (f"Container(9100).{more} + !ControlGroup(9100).HasFocus", flip, at) for more, flip, at in (("HasPrevious", "false", top), ("HasNext", "true", top + height - 24))], \
        "the row with the focus stands at the edge while the list scrolls, and is not to be covered"


# --- the look "Icons only": the menu has the focus and stays folded


CIRCLE = "lexmedia/circle.png"


def drawn(menu):
    """What Kodi draws of the menu: the texts, and the pictures that are no icon with their colours."""
    inside = [one for one in menu.one(9000).iter("control") if menu.shown(one)]
    texts = [menu.value(one.findtext("label")) for one in inside if one.get("type") in ("label", "button") and one.findtext("label")]
    pictures = [one.find("texture") for one in inside if one.get("type") == "image"]
    return texts, [(menu.value(one.text), menu.value(one.get("colordiffuse"))) for one in pictures if "/icons/" not in menu.value(one.text)]


def unfolded(menu):
    """Whether the dark ground of the unfolded menu lies over the page."""
    controls = menu.root.find("controls").findall("control")
    ground = controls[controls.index(menu.one(9000)) - 1]
    assert [image.findtext("texture") for image in ground.findall("control")] == ["lexmedia/white.png", "lexmedia/fade_right.png"]
    return menu.shown(ground)


def hit_width(menu, number):
    """How wide the pointer finds an entry, in dp."""
    button = menu.one(number)
    folds = button.find("animation")
    share = float(folds.get("end").partition(",")[0]) / 100 if menu.holds(folds.get("condition")) else 1
    return round(float(button.findtext("width")) / SCALE * share)


def text_of(entry, state):
    return "$LOCALIZE[31943]" if entry == "power" else name_of(entry, state)


@EVERY
@pytest.mark.parametrize("plays", [(), MUSIC], ids=["silence", "music"])
def test_with_icons_only_the_entry_with_the_focus_is_a_filled_circle_with_its_name_beside_it(skin_built, state, plays):
    menu = Menu(skin_built, state, facts=plays, look="icons")
    menu.focus(9009)
    for entry in [*menu.rows(), "power"]:
        assert menu.entry() == entry and menu.properties["lm.menu"] == "open"
        texts, pictures = drawn(menu)
        assert texts == [text_of(entry, state)] and not unfolded(menu)
        assert pictures.count((CIRCLE, "lm_focusFill")) == 1 and not [texture for texture, _ in pictures if "pill48" in texture]
        assert inks(menu, menu.at) == inks(menu, menu.at, dialog=True) == {"lm_onFocusFill"}
        assert {hit_width(menu, number) for number in [*menu.rows().values(), "9010"]} == {48}
        menu.key("ondown")


@pytest.mark.parametrize("look", ["", "icons"], ids=["unfolds", "icons"])
def test_the_pointer_sees_the_name_of_an_icon_only_with_icons_only(skin_built, look):
    menu = Menu(skin_built, full(), facts=("Window.IsVisible(99)",), look=look)
    for entry, number in [*menu.rows().items(), ("power", "9010")]:
        menu.point(number)
        texts, pictures = drawn(menu)
        assert texts == ([text_of(entry, full())] if look else [])
        assert "lm.menu" not in menu.properties and not unfolded(menu) and hit_width(menu, number) == 48
        fill, ink = ("lm_surfaceHighest", "lm_text") if look or entry == "power" else ("lm_tonalRest", "lm_text" if entry == "home" else "lm_textMuted")
        assert pictures.count((CIRCLE, fill)) == 1 and inks(menu, number) == {ink}
    menu.focus(5200)
    assert not menu.at.startswith("90") and drawn(menu)[0] == []


@pytest.mark.parametrize("look", ["", "icons", "itself"], ids=["unfolds", "icons", "opens at once"])
def test_the_lit_entry_keeps_its_ink_under_a_dialog(skin_built, look):
    menu = Menu(skin_built, full(), facts=MUSIC, look=look)
    menu.focus(9009)
    for entry in [*menu.rows(), "power"]:
        assert menu.entry() == entry
        for number in [*menu.rows().values(), "9010"]:
            assert inks(menu, number, dialog=True) == inks(menu, number)
            assert (inks(menu, number) == {"lm_onFocusFill"}) == (number == menu.at)
        menu.key("ondown")


def test_the_usual_look_unfolds_for_a_key_and_says_every_name_once(skin_built):
    menu = Menu(skin_built, full())
    menu.focus(9009)
    assert unfolded(menu) and {hit_width(menu, number) for number in menu.rows().values()} == {224}
    assert drawn(menu)[0] == [*(name_of(entry, full()) for entry in menu.rows()), "$LOCALIZE[31943]"]


def with_the_menu(built):
    return [file.name for file in sorted((built / "xml").glob("*.xml")) if "LM_SideMenu" in file.read_text(encoding="utf-8") and ET.parse(file).getroot().tag == "window"]


def test_the_keys_do_the_same_in_both_looks_in_every_window(skin_built):
    files, random, seen = with_the_menu(skin_built), Random(25), {}
    assert len(files) > 15
    for file in files:
        looks, entries = [Menu(skin_built, full(), file, facts=MUSIC, look=look) for look in ("", "icons")], set()
        for step in range(200):
            way = random.choice(("onup", *["ondown"] * 4, "onleft", "onright", "onback", "ok")) if step % 8 else "in"
            for menu in looks:
                if way == "in":
                    menu.focus(9009)
                elif way != "ok":
                    menu.key(way)
                elif menu.at:
                    menu.click()
            usual, icons = looks
            assert (usual.at, usual.done, {**usual.properties, "Skin.String(menu_look)": "icons"}) == (icons.at, icons.done, icons.properties), (file, step, way)
            entries.add(usual.at)
        seen[file] = len(entries & {"9001", "9002", "9010", *(str(number) for number, _ in shared.MENU_PLACES)})
    assert min(seen.values()) and sum(many > 2 for many in seen.values()) > 20


def test_the_menu_is_drawn_after_the_page_and_the_player_bar(skin_built):
    for file in with_the_menu(skin_built):
        controls = Menu(skin_built, full(), file).root.find("controls").findall("control")
        numbers = [one.get("id") for one in controls]
        assert numbers.index("8100") < numbers.index("9000"), file
        assert all((one.get("type"), one.findtext("width")) == ("label", "1") for one in controls[numbers.index("9000") + 1:]), file


def test_the_name_is_dark_in_every_theme_ends_inside_the_menu_and_takes_no_focus(skin_built):
    menu = Menu(skin_built, full(), look="icons")
    menu.focus(9009)
    for _ in range(len(menu.rows()) + 1):
        name, = [one for one in menu.one(9000).iter("control") if one.get("type") == "button" and one.findtext("label") and menu.shown(one)]
        width = name.find("width")
        left, widest, room = (float(text) / SCALE for text in (name.findtext("left"), width.get("max"), menu.one(9100).findtext("width")))
        assert width.text == "auto" and left >= 48 and left + widest <= room, "the list cuts what stands out of it"
        assert not menu.takes_focus(name)
        assert (name.find("texturenofocus").get("colordiffuse"), name.findtext("disabledcolor")) == ("FF262626", "FFFFFFFF")
        menu.key("ondown")


# --- the chips of Home


def chips(walk):
    row = walk.one(110)
    return [(before, button) for before, button in zip(row.findall("control"), row.findall("control")[1:]) if button.get("type") == "button" and walk.holds(button.findtext("visible"))]


@EVERY
def test_the_chips_of_home_are_the_visible_libraries(skin_built, state):
    walk = Menu(skin_built, state, lm_from="home")
    found = chips(walk)
    assert [walk.value(button.findtext("label")) for _, button in found] == [name_of(name, state) for name in libraries.visible(state)]
    assert [walk.value(before.findall("control")[-1].findtext("texture")) for before, _ in found] == [f"lexmedia/icons/{icon}.png" for _, _, icon in libraries.shown(libraries.visible(state), state)]
    assert walk.variable("LM_HomeHeader") == ("110" if found else "116")
    for name, (_, button) in zip(libraries.visible(state), found):
        walk.done, walk.properties["lm.from"] = [], "home"
        walk.click(button.get("id"))
        assert walk.done == {"music": ["ActivateWindow(Music,plugin://script.lexmedia/albums,return)"], "radio": ["NotifyAll(script.lexmedia,radio)"]}.get(name, [f"Skin.SetString(library,{name})", "ActivateWindow(1140)"])
        assert walk.properties.get("lm.from", "") == ("" if name in ("music", "radio") else "home")
        assert walk.properties["lm.home.row"] == "110"


def test_no_other_control_of_home_has_the_number_of_a_chip(skin_built):
    walk = Menu(skin_built, full())
    ours = {one.get("id") for one in walk.one(110).iter("control") if one.get("id")}
    assert len(ours) == 1 + 3 * libraries.VISIBLE
    assert all(len(walk.numbered[number]) == 1 for number in ours)
    assert not {str(number) for number in (home.REFRESH, home.MORE, home.FILES, *home.ROWS)} & ours


# --- the first picture after an update


def started(skin_built, **settings):
    """What Startup.xml leaves in the settings of the skin."""
    strings, on = {name: text for name, text in settings.items() if text is not True}, {name for name, text in settings.items() if text is True}

    class Kodi(Walk):
        def __init__(self):
            self.properties, self.facts, self.variables = {f"Skin.String({name})": text for name, text in strings.items()}, {f"Skin.HasSetting({name})" for name in on}, {}
    kodi, loads = Kodi(), ET.parse(skin_built / "xml/Startup.xml").getroot().findall("onload")
    due = [one.text for one in loads if kodi.holds(one.get("condition"))]
    assert due[-1].startswith("ReplaceWindow(") and not any(text.startswith("ReplaceWindow(") for text in due[:-1]), "the window of the viewer comes when the strings are there"
    told = [re.fullmatch(r"Skin\.SetString\((\w+),(.*)\)", text).groups() for text in due[:-1]]
    assert not told or told[-1][0] == "entry_1", "the condition asks for it"
    return dict(told)


@pytest.mark.parametrize("order", [{}, {"library_order": "1342"}], ids=["no order", "the usual order"])
def test_a_profile_that_never_had_the_strings_begins_with_the_usual_list(skin_built, order):
    state = libraries.from_settings("", ())
    lists = {name: text for name, text in libraries.printed(state, {}).items() if text}
    rows = {name: text for name, text in home_places.printed(state, {}, lambda _: "").items() if text}
    assert [name for name in rows if name.endswith("_kind")] == [f"row_{place}_kind" for place in range(1, 5)]
    assert started(skin_built, **order) == {**lists, **rows}
    assert started(skin_built, **lists, **rows, **order) == {}
    for place in range(1, home_places.COUNT + 1):
        assert started(skin_built, **order, **{home_places.setting(place): "none"}) == lists, "other sections than the usual ones"


@pytest.mark.parametrize("changed", [{"library_order": "3142"}, *({name: True} for name in (*libraries.SWITCHES, "hide_cartoons"))], ids=lambda one: [*one][0])
def test_nothing_shows_that_the_viewer_has_changed_until_the_helper_has_written(skin_built, changed):
    assert started(skin_built, **changed) == {}
    menu = Walk(skin_built, "Home.xml", facts=["Window.IsActive(home)"])
    rows = [row.get("id") for row in menu.one(9100).findall("control") if menu.holds(row.findtext("visible"))]
    assert rows == ["9101", "9106"] and chips(menu) == [] and menu.variable("LM_HomeHeader") == "116"
    menu.focus(9001)
    assert [menu.key("ondown").at, menu.key("onup").at] == ["9006", "9001"]


# --- the numbers


def test_there_is_a_place_for_everything_that_can_be_shown():
    everything = {**full(), "no_menu": []}
    assert len(shared.MENU_PLACES) == len(everything["order"]) and len(shared.CHIP_PLACES) == len(libraries.in_order(everything))


def test_whatever_the_viewer_makes_of_the_list_the_menu_shows_it(skin_built):
    random, menu = Random(4), Menu(skin_built, full())
    for _ in range(40):
        state = full()
        for _ in range(12):
            entry = random.choice(state["order"])
            state = random.choice([lambda: libraries.toggled(entry, state, "hidden"), lambda: libraries.toggled(entry, state, "no_menu"),
                                   lambda: libraries.move_entry(entry, state, random.choice([-1, 1])) if entry not in state["hidden"] else state])()
        menu.properties.update(strings(state))
        assert [*menu.rows()] == ["home", *libraries.menu(state), "settings"]
        menu.at = ""
        menu.focus(9006)
        assert menu.key("onup").entry() == ["home", *libraries.menu(state)][-1]


def test_a_look_that_only_a_newer_version_knows_unfolds_like_the_usual_one(skin_built):
    """The list ticks "Unfolds" for it as well."""
    for look, unfolds in (("", True), ("newer", True), ("icons", False)):
        menu = Menu(skin_built, full(), look=look)
        menu.focus(9009)
        assert unfolded(menu) is unfolds, look
