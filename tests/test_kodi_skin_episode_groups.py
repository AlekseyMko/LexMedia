import sys
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

SKIN = Path(__file__).resolve().parents[1] / "kodi-skin"
sys.path.insert(0, str(SKIN))

from builder.assemble import names
from builder.template import fill


@pytest.mark.parametrize("canvas", ["xml", "uhd"])
def test_grouped_episode_appearance_and_activation(canvas):
    area = SKIN / "src/areas/library"
    includes = ET.fromstring(fill((area / "includes.xml").read_text(), names(canvas), canvas))
    window = ET.fromstring(fill((area / "windows/Custom_1140_LexMediaLibrary.xml").read_text(), names(canvas), canvas))
    panel = window.find(".//control[@id='50']")
    assert includes.findtext("variable[@name='LM_LibraryPoster']/value[@condition='String.IsEqual(ListItem.DBTYPE,episode)']") == "$VAR[LM_EpisodeArt]"
    assert panel.findtext("include[@content='LM_Ok']/param") == "LexMedia(ok,$INFO[ListItem.DBTYPE],$INFO[ListItem.DBID],$VAR[LM_LibraryCardAction])"
    assert includes.findtext("variable[@name='LM_LibraryCardAction']/value[@condition='String.IsEqual(ListItem.DBTYPE,episode)']") == "play"
    assert includes.findtext("variable[@name='LM_LibraryCardAction']/value[last()]") == "open"
    for density in range(1, 6):
        assert "$EXP[lm_episode_thumbnail]" in panel.findtext(f"include[@content='LM_EpisodeGrid_{density}']/param[@name='when']")
        for rail in (0, 1):
            assert "![$EXP[lm_episode_thumbnail]]" in panel.findtext(f"include[@content='LM_GridLayout_{density}_{rail}']/param[@name='when']")
            portrait = includes.find(f"include[@name='LM_ListLayout_{density}_{rail}']/focusedlayout")
            wide = includes.find(f"include[@name='LM_ListLayout_{density}_{rail}_wide']/focusedlayout")
            assert portrait.find(".//include[@content='LM_Marks']") is not None
            assert wide.find(".//include[@content='LM_Marks']") is not None
            assert portrait.findtext(".//include[@content='LM_Marks']/param[@name='width']") != wide.findtext(".//include[@content='LM_Marks']/param[@name='width']")
            assert wide.find(".//texture[.='$VAR[LM_EpisodeArt]']") is not None
