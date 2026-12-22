import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path[:0] = [str(ROOT), str(ROOT / "script/resources/lib")]

from builder.areas import settings, shared


def right_edge(node):
    return float(node.findtext("left", "0")) + float(node.findtext("width"))


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_library_folders_are_reachable_in_every_order(skin_built, canvas):
    root = ET.parse(skin_built / canvas / "Includes_LexMedia_Settings.xml")
    for digits in shared.orders():
        rows = settings.library_page_rows(digits)
        page = root.find(f"include[@name='LM_Order_{digits}']")
        side = root.find(f"include[@name='LM_OrderCircles_{digits}']")
        assert {row["key"] for row in rows} == {"movies", "cartoons", "series", "music", "radio"}
        for index, row in enumerate(rows):
            key = row["key"]
            control = page.find(f".//control[@id='{row['control']}']")
            switch = side.find(f".//control[@id='{row['stop']}']")
            assert control.findtext("onclick") == f"NotifyAll(script.lexmedia,library_folders|{key})"
            assert control.findtext("onright") == str(row["stop"])
            assert control.findtext("onup") == str(rows[index - 1]["control"] if index else settings.BACK)
            assert control.findtext("ondown") == str(rows[index + 1]["control"] if index + 1 < len(rows) else "noop")
            assert switch.findtext("onclick") == f"Skin.ToggleSetting(hide_{key})"
            assert switch.findtext("onleft") == str(row["control"])
            assert switch.findtext("onright") == str(row["right"])
            if row["right"] != "noop":
                arrow = side.find(f".//control[@id='{row['right']}']")
                assert arrow.findtext("onleft") == str(row["stop"])
                assert (arrow.findtext("onclick") or "").startswith(f"NotifyAll(script.lexmedia,order_library|{key}|")


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_library_folder_affordances_fit_before_the_visibility_switch(skin_built, canvas):
    root = ET.parse(skin_built / canvas / "Includes_LexMedia_Settings.xml")
    for digits in shared.orders():
        page = root.find(f"include[@name='LM_Order_{digits}']")
        rows = settings.library_page_rows(digits)
        groups = [group for group in page.findall("control") if group.find("control[@type='button']") is not None]
        for row, group in zip(rows, groups, strict=True):
            title = group.find(f"control[label='$VAR[{settings.text_variable(row['title'])}]']")
            folder = next((node for node in group.findall("control[@type='image']") if node.findtext("texture") == "lexmedia/icons/SetFolder.png"), None)
            count = group.find(f"control[label='$INFO[Window(home).Property(lm.folders.{row['key']})]']")
            chevron = next((node for node in group.findall("control[@type='image']") if node.findtext("texture") == "lexmedia/icons/SetChevronRight.png"), None)
            assert title is not None and folder is not None and count is not None and chevron is not None
            switch_focus = next(node for node in group.findall("control[@type='image']") if node.findtext("visible") == f"Control.HasFocus({row['stop']})")
            for left, right in zip((title, folder, count, chevron), (folder, count, chevron, switch_focus)):
                assert right_edge(left) <= float(right.findtext("left"))
