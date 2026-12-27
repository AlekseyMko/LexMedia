from xml.etree import ElementTree as ET

import pytest

from builder.assemble import ROOT, names
from builder.template import fill
from test_kodi_skin_next_episode import window


def includes(area):
    source = (ROOT / 'src/areas' / area / 'includes.xml').read_text()
    return ET.fromstring(fill(source, names()))


@pytest.mark.parametrize('file, rows', [('Custom_1143_LexMediaPlaylist.xml', {'1300': 6, '1306': 2}), ('MyMusicNav.xml', {'5301': 6})])
def test_the_buttons_beside_a_cover_have_distinct_navigation_ids_including_their_parts(skin_built, file, rows):
    """A row leads from one child to the next by its number, also to the part of Play with the icon and to the groups of the round buttons."""
    page, found = window(skin_built, file), []
    for row, size in rows.items():
        children = page.find(f".//control[@id='{row}']").findall('control')
        ids = [child.get('id') for child in children] + [button.get('id') for child in children for button in child.iter('control') if child is not button and button.get('type') == 'button']
        assert len(ids) == size
        found += ids
    assert all(found) and '0' not in found and len(found) == len(set(found))


@pytest.mark.parametrize('page, below', [('video', 'LM_BelowHeader'), ('music', 'LM_MusicBelow'), ('radio', 'LM_RadioBelow')])
def test_music_and_radio_down_cannot_also_focus_a_video_view(page, below):
    shared = includes('shared')
    chips = shared.findall(f"include[@name='LM_Header_{page}']/control[@type='grouplist'][@id]/include")
    assert chips and {chip.findtext("param[@name='below']") for chip in chips} == {f'SetFocus($VAR[{below}])'}
    for name in ('LM_HeaderChip', 'LM_PlainChip'):
        given = {param.get('name'): param.text for param in shared.findall(f"include[@name='{name}']/param")}
        moves = [move.text for move in shared.findall(f"include[@name='{name}']/definition//ondown") if move.get('condition') is None]
        assert [move for move in moves if given.get(move[7:-1]) != 'noop' or move == '$PARAM[below]'] == ['$PARAM[below]']
    assert not [chip for chip in chips if chip.find("param[@name='leave']") is not None]
    assert '50,0,absolute' in [value.text for value in includes('library').findall("variable[@name='LM_BelowHeader']/value")]


@pytest.mark.parametrize('density', range(1, 6))
def test_parent_grid_keeps_the_card_and_focus_ring(density):
    music = includes('music')
    grid = music.find(f"include[@name='LM_MusicGrid_{density}']/definition")
    for layout in ('itemlayout', 'focusedlayout'):
        card = grid.find(f'{layout}/control')
        assert card.findtext('visible') != '!ListItem.IsParentFolder'
        assert card.findtext('include') == f'LM_Card_square_folders_{density}'
        assert grid.find(f"{layout}/control/label[.='$INFO[ListItem.Label]']") is not None
    assert grid.find("focusedlayout/control/control/texture[.='lexmedia/xml/ring12.png']") is not None


def test_folder_grid_does_not_send_focus_to_hidden_track_play_button():
    timers = ET.parse(ROOT / 'src/areas/music/timers.xml')
    page = timers.find("timer[name='lm_page']")
    play = page.find("onstart[.='SetFocus(601)']")
    native_grid = '!String.StartsWith(Container.FolderPath,plugin://) + Container.HasFolders'
    assert native_grid in includes('music').find("expression[@name='lm_folder_grid']").text
    assert f'![{native_grid}]' in play.attrib['condition']
    actions = [action.text for action in page.findall('onstart')]
    assert actions[0] == 'SetProperty(lm.page.asked,$ESCINFO[Container.FolderPath],home)' and actions[-1] == 'LexMedia(music_page)'


def test_parent_grid_card_uses_arrow_without_folder_art():
    shared = includes('shared')
    icon = shared.find("variable[@name='LM_PlaceholderMusic']/value")
    assert icon.attrib['condition'] == 'ListItem.IsParentFolder'
    assert icon.text == 'lexmedia/icons/ArrowBack.png'
    card = shared.find("include[@name='LM_Card_square_1']")
    placeholder = card.find(".//control[texture='$VAR[LM_PlaceholderMusic]']")
    assert 'ListItem.IsParentFolder' in placeholder.findtext('visible')
    pictures = card.findall(".//control[texture='$VAR[LM_SquareArt]']")
    assert len(pictures) == 2
    for image in pictures:
        assert '!ListItem.IsParentFolder' in image.findtext('visible')


def test_parent_row_can_be_focused_and_has_only_back_content():
    music = includes('music')
    row = music.find("include[@name='LM_MusicRow']/definition")
    focus = row.find("control[visible='$PARAM[focused]']")
    assert focus is not None
    parent = row.find("control[visible='ListItem.IsParentFolder']")
    assert parent is not None
    assert parent.find("control/texture[.='lexmedia/icons/ArrowBack.png']") is not None
    assert parent.find("control/label[.='$INFO[ListItem.Label]']") is not None
    assert parent.find('.//control[@type="button"]') is None
    assert row.find("control[visible='!ListItem.IsParentFolder']") is not None
