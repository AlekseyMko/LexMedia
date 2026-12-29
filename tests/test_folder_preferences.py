import json
import sys
from unittest.mock import Mock, patch
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest

from lexmedia import library_folders as folders


class Window(dict):
    setProperty = dict.__setitem__
    getProperty = dict.get

    def clearProperty(self, key):
        self.pop(key, None)


@pytest.fixture
def profile(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "xbmcvfs", SimpleNamespace(translatePath=lambda _: str(tmp_path)))
    return tmp_path


def test_profile_preserves_other_choices_and_reset(profile):
    assert folders.load() == {}
    folders.save("shows", ["/shows/a", "/shows/b/", "/shows/a/"])
    folders.save("cartoons", ["/films/Kids & Family/"])
    assert folders.selected("shows") == ("/shows/a/", "/shows/b/")
    folders.save("shows", [])
    assert folders.load() == {"cartoons": ["/films/Kids & Family/"]}


def test_settings_apply_choices_to_home(profile, monkeypatch):
    with patch.dict(sys.modules, {name: Mock() for name in ("xbmc", "xbmcaddon", "xbmcgui")}):
        sys.modules["xbmcgui"].WindowXMLDialog, sys.modules["xbmc"].getInfoLabel = object, lambda _: ""
        from lexmedia import area_home, area_library, area_settings
        monkeypatch.setattr(area_library, "invalidate_trees", Mock())
        props = Window()
        api = Mock()
        api.home.return_value = props
        api.call.return_value = {"sources": [{"label": "Family", "file": "/kids/"}]}
        monkeypatch.setattr(area_settings, "kodi", api)
        gui = Mock()
        gui.Dialog.return_value.multiselect.return_value = [0]
        monkeypatch.setattr(area_settings, "xbmcgui", gui)
        monkeypatch.setattr(area_settings, "xbmc", Mock(getLocalizedString=str))
        area_settings.COMMANDS["library_folders"]("cartoons")
        api.call.assert_called_once_with("Files.GetSources", {"media": "video"})
        assert area_settings.library_folders.selected("cartoons") == ("/kids/",)
        monkeypatch.setattr(area_home, "xbmc", Mock(getCondVisibility=lambda flag: False))
        monkeypatch.setattr(area_home, "kodi", api)
        monkeypatch.setattr(area_home, "show_row", Mock())
        monkeypatch.setattr(area_home, "tell_titles", Mock())
        watcher = Mock()
        watcher.collect.return_value = []
        monkeypatch.setattr(area_home, "continue_watching", watcher)
        area_home.refresh("list")
        watcher.collect.assert_called_once_with(api.call, area_home.library_list.load(), {"cartoons": ["/kids/"]}, api.spoken())


@pytest.mark.parametrize("name", ["music", "radio"])
def test_changed_roots_drop_previous_track_count_even_at_same_url(profile, monkeypatch, name):
    with patch.dict(sys.modules, {key: Mock() for key in ("xbmc", "xbmcaddon", "xbmcgui")}):
        sys.modules["xbmcgui"].WindowXMLDialog, sys.modules["xbmc"].getInfoLabel = object, lambda _: ""
        from lexmedia import area_settings
        props = Window({"lm.page.path": "plugin://script.lexmedia/tagtracks?group=tracks", "lm.page.facts": "9 tracks"})
        api = Mock()
        api.spoken.return_value = "de"
        api.home.return_value = props
        api.call.return_value = {"sources": [{"label": "Audio", "file": "/album/"}]}
        monkeypatch.setattr(area_settings, "kodi", api)
        gui = Mock()
        gui.Dialog.return_value.multiselect.return_value = [0]
        monkeypatch.setattr(area_settings, "xbmcgui", gui)
        monkeypatch.setattr(area_settings, "xbmc", Mock(getLocalizedString=str, getInfoLabel=lambda _: ""))
        area_settings.choose_folders(name)
        if name == "radio":
            assert gui.Dialog.return_value.multiselect.call_args.args[0] == "Radioaufnahmen"
        assert props["lm.page.path"] == props["lm.page.facts"] == ""


def test_the_number_of_the_chosen_folders_is_told_and_goes_on_reset(profile):
    """Of the radio, on the page General. Those of the others have names in Manage libraries, and the rules they make are told by library_list."""
    props = {}
    folders.save("radio", ["/radio/A & B/", "/usb/Radio/"])
    folders.publish(props.__setitem__)
    assert props == {"lm.folders.radio": "2"}
    folders.save("radio", [])
    folders.publish(props.__setitem__)
    assert props == {"lm.folders.radio": ""}


def test_folders_of_one_name_go_by_their_addresses(profile):
    sources = [{"label": "Films", "file": "/a/films/"}, {"label": "Films", "file": "/b/films/"}, {"label": "Two", "file": "multipath://%2fc%2f/%2fd%2f/"}, {"label": "Private", "file": "smb://user:password@server/x/"}]
    assert folders.named(sources, ["/usb/Kids/", "/a/films/"]) == {"/a/films/": "/a/films/", "/b/films/": "/b/films/", "/c/": "/c/", "/d/": "/d/", "/usb/Kids/": "Kids"}


def test_multiple_selection_cancel_keeps_profile(profile):
    folders.save("music", ["/first/"])
    options = [{"label": "Music", "file": "/first/"}, {"label": "Music", "file": "/second/"}]
    dialog = SimpleNamespace(multiselect=lambda *args, **kwargs: None)
    assert not folders.choose("music", options, dialog, "Music", Window())
    assert folders.selected("music") == ("/first/",)


def test_select_existing_sources_and_browse_additional_folder(profile):
    options = [{"label": "NAS", "file": "/films/"}, {"label": "USB", "file": "/usb/"}]
    home = Window()
    def choose(title, labels, preselect):
        assert home["lm.folder.picker"]
        if len(labels) == 2:
            home["lm.folder.browse"] = "1"
            return [0, 1]
        assert preselect == [0, 1, 2]
        return preselect
    dialog = SimpleNamespace(multiselect=choose,
                             browse=lambda *args, **kwargs: "/other/family/")
    assert folders.choose("cartoons", options, dialog, "Cartoons", home)
    assert not home
    assert folders.selected("cartoons") == ("/films/", "/usb/", "/other/family/")


def test_network_credentials_never_become_profile_data(profile):
    options = [{"label": "Private", "file": "smb://user:password@server/music/"}]
    dialog = Mock()
    dialog.browse.return_value = ""
    dialog.multiselect.return_value = [0]
    assert not folders.choose("music", options, dialog, "Music", Window())
    assert not folders.load()


def test_folder_picker_has_its_own_browse_action(skin_built):
    dialog = (skin_built / "xml/DialogSelect.xml").read_text()
    assert "lm.folder.picker" in dialog
    assert "SetProperty(lm.folder.browse,1,home)" in dialog
    assert "SendClick(5)" in dialog
    assert 'condition="Control.IsVisible(9010)">5</ondown>' in dialog
    style = (skin_built / "xml/Includes_LexMedia_Dialogs.xml").read_text()
    root = ET.fromstring(style)
    assert root.findtext("variable[@name='LM_ChoiceFill']/value") == "$VAR[LM_Profile_focusFill]"
    assert root.findtext("variable[@name='LM_ChoiceInk_3']/value[2]") == "$VAR[LM_Profile_onFocusFill]"


def test_recommendations_and_browser_share_the_same_scope(skin_built):
    """The rows of Home have the rule of the helper, see test_home_places."""
    folder = skin_built / "xml"
    library = ET.parse(folder / "Includes_LexMedia_Library.xml")
    said = {one.get("name"): "".join(one.itertext()) for one in library.getroot().iter("variable")}
    for kind in ("movies", "cartoons", "shows"):
        assert f"$INFO[Skin.String(rule_{kind})]" in said[f"LM_Scope_{kind}"] and f"$VAR[LM_Scope_{kind}]" in said["LM_LibraryScope"]
    assert "$VAR[LM_LibraryScope]" in said["LM_LibraryPath"]
    recommended = [one.text for one in ET.parse(folder / "Custom_1140_LexMediaLibrary.xml").iter("param") if one.get("name") == "path"]
    assert recommended and all("$VAR[LM_LibraryScope]" in path for path in recommended)


def test_radio_general_and_manage_share_picker(skin_built):
    root = ET.parse(skin_built / "xml/Includes_LexMedia_Settings.xml")
    assert "lm.folders.radio" in root.findtext("variable[@name='LMV_station_songs']/value")
    assert not any("station_root" in (node.text or "") for node in root.iter("onclick"))
    clicks = [node.text for node in root.iter("onclick") if "library_folders" in (node.text or "")]
    assert "NotifyAll(script.lexmedia,library_folders|radio)" in clicks and any("$ESCVAR[LM_Chosen_id]" in one for one in clicks) and len(clicks) == 2


def test_legacy_recording_folder_is_selected_until_cleared(profile):
    dialog = Mock()
    dialog.multiselect.return_value = []
    assert folders.choose("radio", [], dialog, "Radio", Window(), legacy="/recordings/")
    assert dialog.multiselect.call_args.kwargs["preselect"] == [0]
    assert not folders.selected("radio")


def test_private_legacy_radio_url_can_be_reset_without_exposing_credentials(profile):
    dialog = Mock()
    dialog.select.return_value = 1
    dialog.browse.return_value = ""
    assert folders.choose("radio", [], dialog, "Radio", Window(), legacy="smb://user:password@server/music/", language="en")
    assert "password" not in str(dialog.mock_calls)
    assert not folders.load()
