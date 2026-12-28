import pytest
from test_home_places import Home


@pytest.mark.parametrize("density", ["", "1", "2", "3", "4", "5"])
def test_home_album_shelf_is_visible_when_its_properties_arrive(skin_built, density):
    """Before Kodi has counted the cards, for it counts none in a hidden group."""
    home = Home(skin_built, there=(), density=density)
    assert home.drawn_rows() == [] and home.holds("$EXP[lm_home_empty]") and home.shown(home.one(140))
    home.has(104)
    assert "Integer.IsGreater(Container(104).NumItems,0)" not in home.facts
    assert home.drawn_rows() == [104] and not home.holds("$EXP[lm_home_empty]")
    assert home.hides("music").drawn_rows() == []


def test_home_navigation_can_reach_album_shelf_when_properties_arrive(skin_built):
    home = Home(skin_built, there=(104,))
    assert home.variable("LM_HomeBelow_110") == "104"
    home.properties["lm.profile.name"] = "anna"
    assert home.variable("LM_HomeBelow_110") == "110"


@pytest.mark.parametrize("density", ["", "1", "2", "3", "4", "5"])
@pytest.mark.parametrize("fact", ["Integer.IsGreater(Container(105).NumItems,0)", "Container(105).IsUpdating"])
def test_radio_without_channels_cannot_block_empty_home_or_trap_focus(skin_built, fact, density):
    home = Home(skin_built, there=(), density=density)
    home.facts.add(fact)
    assert home.drawn_rows() == [105] and not home.holds("$EXP[lm_home_empty]") and home.variable("LM_HomeBelow_110") == "105"
    home.facts.discard("PVR.HasRadioChannels")
    assert home.drawn_rows() == [] and home.holds("$EXP[lm_home_empty]") and home.variable("LM_HomeBelow_110") == "141"
    home.facts.add("PVR.HasRadioChannels")
    assert home.hides("radio").drawn_rows() == [] and home.holds("$EXP[lm_home_empty]")
