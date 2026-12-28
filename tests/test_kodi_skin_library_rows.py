import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from test_kodi_skin_next_episode import window

ROOT = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(ROOT))


def test_library_viewport_fits_the_last_focused_list_row(skin_built):
    folder = skin_built / "xml"
    window = ET.parse(folder / "Custom_1140_LexMediaLibrary.xml")
    panel = window.find(".//control[@id='50']")
    includes = ET.parse(folder / "Includes_LexMedia_Library.xml")

    for density in range(1, 6):
        grid_size = includes.find(f"include[@name='LM_GridSize_{density}']")
        grid_height = float(grid_size.findtext("height"))
        size = next(node for node in panel.findall("include")
                    if node.get("condition") == f"$EXP[lm_density_{density}]"
                    and node.get("content", "").endswith(f"Size_{density}"))
        viewport = includes.find(f"include[@name='{size.get('content')}']")
        height = float(viewport.findtext("height"))
        assert viewport.findtext("width") == grid_size.findtext("width")

        for rail in (0, 1):
            layout = includes.find(f"include[@name='LM_ListLayout_{density}_{rail}']/focusedlayout")
            pitch = float(layout.get("height"))
            highlight = layout.find("control[@type='image']")
            bottom = float(highlight.findtext("top")) + float(highlight.findtext("height"))
            slots = int(grid_height // pitch)
            assert height >= (slots - 1) * pitch + bottom, (density, rail)
            assert int(height // pitch) == slots

            grid = includes.find(f"include[@name='LM_GridLayout_{density}_{rail}']/itemlayout")
            grid_pitch = float(grid.get("height"))
            assert int(height // grid_pitch) == int(grid_height // grid_pitch)

        episodes = includes.find(f"include[@name='LM_EpisodeGrid_{density}']/itemlayout")
        episode_pitch = float(episodes.get("height"))
        assert int(height // episode_pitch) == int(grid_height // episode_pitch)


@pytest.mark.parametrize("rail", [0, 1])
def test_largest_grid_fits_its_poster_and_labels_above_the_player(skin_built, rail, scale):
    folder = skin_built / "xml"
    includes = ET.parse(folder / "Includes_LexMedia_Library.xml")
    layout = includes.find(f"include[@name='LM_GridLayout_5_{rail}']/focusedlayout")
    window = ET.parse(folder / "Custom_1140_LexMediaLibrary.xml")
    group = window.find(".//control[@id='5050']")
    panel = group.find("control[@id='50']")
    panel_top = float(panel.findtext("top"))
    player_top = 654 * scale
    subtitle = next(label for label in layout.findall("control[@type='label']")
                    if label.findtext("label") == "$VAR[LM_GridSubtitle]")
    subtitle_bottom = float(subtitle.findtext("top")) + float(subtitle.findtext("height"))
    assert panel_top + subtitle_bottom <= player_top - 2 * scale

    poster_group = layout.find("control[@type='group']")
    art = poster_group.find("control[@type='group']")
    poster_height = float(art.find("control[@type='image']/height").text)
    growth = float(next(animation for animation in poster_group.findall("animation")
                        if animation.text == "Focus").get("end")) / 100
    tight = float(next(animation for animation in poster_group.findall("animation")
                       if "grid_spacing),tight" in animation.get("condition", "")).get("end")) / 100
    condition = "$EXP[lm_rail]" if rail else "![$EXP[lm_rail]]"
    slide = next(animation for animation in group.findall("animation")
                 if "$EXP[lm_density_5]" in animation.get("condition", "")
                 and f" + {condition} + " in animation.get("condition", ""))
    second_row = panel_top + float(layout.get("height")) + float(slide.get("end").split(",")[1]) - 66 * scale
    poster_top = second_row + float(art.findtext("top")) - poster_height * (growth * tight - 1) / 2
    assert poster_top >= 64 * scale
    assert second_row + subtitle_bottom <= player_top - 2 * scale

    original_column_pitch = (1144 - 40 * rail - 2 * 16) / 3 + 16
    assert float(layout.get("width")) == pytest.approx(original_column_pitch * scale, abs=0.5)


@pytest.mark.parametrize("file, rows", [("Custom_1140_LexMediaLibrary.xml", {"121", "122", "123", "124", "125", "126"}), ("Custom_1141_LexMediaPage.xml", {"870", "875"})])
def test_a_row_inside_a_library_ends_with_its_last_title(skin_built, file, rows):
    """Its last card would lead nowhere: only the rows of Home have a place to go on to."""
    lists = [one for one in window(skin_built, file).iter("control") if one.get("id") in rows]
    assert {one.get("id") for one in lists} == rows
    assert {one.find("content").get("browse") for one in lists} == {"never"}


def test_letter_filter_leaves_room_for_the_selected_card_and_list_row(skin_built, scale):
    folder = skin_built / "xml"
    includes = ET.parse(folder / "Includes_LexMedia_Library.xml")
    window = ET.parse(folder / "Custom_1140_LexMediaLibrary.xml")
    group = window.find(".//control[@id='5050']")
    panel = group.find("control[@id='50']")
    panel_top = float(panel.findtext("top"))
    player_top = 654 * scale
    animations = group.findall("animation")
    offset = next(float(animation.get("end").split(",")[1]) for animation in animations
                  if animation.get("condition") == "$EXP[lm_lettered] + $EXP[lm_tab_browse]")
    assert offset == 48 * scale

    def slide(condition):
        return next(float(animation.get("end").split(",")[1]) for animation in animations
                    if animation.get("condition") == condition)

    for density in range(1, 6):
        name = f"LM_GridLayout_{density}_1"
        if density == 5:
            name += "_lettered"
            filtered = panel.find(f"include[@content='{name}']")
            assert filtered is not None
            assert "$EXP[lm_lettered] + $EXP[lm_tab_browse]" in filtered.findtext("param[@name='when']")
        grid = includes.find(f"include[@name='{name}']/focusedlayout")
        labels_bottom = max(float(label.findtext("top")) + float(label.findtext("height"))
                            for label in grid.findall(".//control[@type='label']") if label.findtext("label") == "$VAR[LM_GridSubtitle]")
        assert panel_top + offset + labels_bottom <= player_top, density
        grid_slide = slide(f"$EXP[lm_density_{density}] + !$EXP[lm_as_list] + $EXP[lm_rail] + Container(50).Row(1) + $EXP[lm_lettered] + $EXP[lm_tab_browse]")
        assert panel_top + offset + float(grid.get("height")) + grid_slide - 66 * scale + labels_bottom <= player_top, density

        listing = includes.find(f"include[@name='LM_ListLayout_{density}_1']/focusedlayout")
        highlight = listing.find("control[@type='image']")
        pitch = float(listing.get("height"))
        bottom = float(highlight.findtext("top")) + float(highlight.findtext("height"))
        for row in range(4, 10):
            filtered_slide = slide(f"$EXP[lm_as_list] + Container(50).Row({row}) + $EXP[lm_lettered] + $EXP[lm_tab_browse]")
            assert panel_top + offset + row * pitch + filtered_slide - 66 * scale + bottom <= player_top, (density, row)


def test_library_list_plot_fits_inside_the_focused_row(skin_built, scale):
    includes = ET.parse(skin_built / "xml" / "Includes_LexMedia_Library.xml")
    for density in range(1, 6):
        for rail in (0, 1):
            layout = includes.find(f"include[@name='LM_ListLayout_{density}_{rail}']/focusedlayout")
            highlight = layout.find("control[@type='image']")
            plot = layout.find("control[@type='textbox']")
            bottom = float(highlight.findtext("top")) + float(highlight.findtext("height"))
            plot_bottom = float(plot.findtext("top")) + float(plot.findtext("height"))
            assert plot_bottom <= bottom - 4 * scale, (density, rail)
