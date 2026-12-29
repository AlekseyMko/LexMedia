"""The entry ".." of Kodi's lists: off while LexMedia is the skin, unless the viewer wants it, and as it was in every other skin."""
import json
import sys
from itertools import count
from pathlib import Path
from unittest.mock import Mock

import pytest

LIB = Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"
LEXMEDIA, ESTUARY = "skin.lexmedia", "skin.estuary"
SETTING, QUESTION, MEDIA = "filelists.showparentdiritems", "Window.IsActive(yesnodialog)", "Window.IsMedia"


class Kodi:
    """The setting and the skin in memory and on the disk. Kodi saves both with the builtins of the skin, which wait in a queue, and as it quits. A power cut loses the rest."""

    def __init__(self, folder, shown=True, skin=LEXMEDIA):
        self.folder, self.shown, self.skin = folder, shown, skin
        self.question = self.media = False
        self.odd_answer = None
        self.queue, self.asked, self.builtins, self.written = [], [], [], []
        self.save()

    def save(self):
        self.disk = self.shown, self.skin

    def work(self):
        queued, self.queue = self.queue, []
        for run in queued:
            run()

    def choose(self, skin):
        self.skin = skin

    def set(self, shown):
        """The viewer in Kodi's own settings, which are saved as their window closes."""
        self.shown = shown
        self.save()

    def quit(self):
        self.save()
        self.queue.clear()

    def power_cut(self):
        self.shown, self.skin = self.disk
        self.queue.clear()

    def condition(self, name):
        self.asked.append(name)
        return {QUESTION: self.question, MEDIA: self.media}.get(name, False)

    def builtin(self, action, *_):
        self.builtins.append(action)
        if action.startswith("Skin.Reset("):
            self.queue.append(self.save)
        elif action.startswith("NotifyAll(script.lexmedia,"):
            self.queue.append(lambda: self.commands[action[len("NotifyAll(script.lexmedia,"):-1]]())

    def json_rpc(self, text):
        asked = json.loads(text)
        self.asked.append(asked["method"])
        assert asked["params"]["setting"] == SETTING
        if asked["method"] == "Settings.SetSettingValue":
            self.shown = asked["params"]["value"]
            self.written.append(self.shown)
        return json.dumps(self.odd_answer or {"id": 1, "result": {"value": self.shown}})


@pytest.fixture
def helper(monkeypatch):
    """The helper as it starts in this Kodi. It remembers nothing of the one before."""
    monkeypatch.syspath_prepend(str(LIB))
    for name in [name for name in sys.modules if name.partition(".")[0] == "lexmedia"]:
        monkeypatch.delitem(sys.modules, name)
    for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
        monkeypatch.setitem(sys.modules, name, Mock())
    sys.modules["xbmcgui"].WindowXMLDialog = object
    engine = sys.modules["xbmc"]

    def start(kodi):
        engine.getSkinDir = lambda: kodi.skin
        engine.getCondVisibility, engine.executebuiltin, engine.executeJSONRPC = kodi.condition, kodi.builtin, kodi.json_rpc
        sys.modules["xbmcvfs"].translatePath = lambda path: path.replace("special://profile", str(kodi.folder))
        from lexmedia import area_shared, parent_items
        parent_items.SAVED_BY_KODI.clear()
        kodi.commands, kodi.module = area_shared.COMMANDS, parent_items
        return parent_items.Keeper()
    return start


def looks(keeper, kodi, times=3):
    """What happens within a second or two."""
    for _ in range(times):
        keeper.settle(kodi.skin)
        kodi.work()


def test_it_is_off_at_the_first_look_and_the_viewer_has_the_last_word(helper, tmp_path):
    kodi = Kodi(tmp_path)
    keeper = helper(kodi)
    looks(keeper, kodi)
    assert kodi.disk == (False, LEXMEDIA)
    for shown in (True, False, True):
        kodi.set(shown)
        looks(keeper, kodi)
        looks(helper(kodi), kodi)
        assert kodi.shown is shown


@pytest.mark.parametrize("before", [True, False])
def test_every_skin_has_its_own_value(helper, tmp_path, before):
    kodi = Kodi(tmp_path, before)
    keeper = helper(kodi)

    def to(skin):
        kodi.choose(skin)
        looks(keeper, kodi)
        assert kodi.disk[0] is kodi.shown, "Kodi has saved it"
        return kodi.shown

    looks(keeper, kodi)
    assert to(ESTUARY) is before and to(LEXMEDIA) is False
    kodi.set(True)
    assert to(ESTUARY) is before
    kodi.set(not before)
    assert to("skin.other") is not before, "all the others share one value"
    assert to(LEXMEDIA) is True and to(ESTUARY) is not before


def test_nothing_is_kept_before_lexmedia_was_ever_the_skin(helper, tmp_path):
    kodi = Kodi(tmp_path, skin=ESTUARY)
    keeper = helper(kodi)
    looks(keeper, kodi)
    assert kodi.shown and kodi.asked in ([], [QUESTION]) and not kodi.builtins and not list(tmp_path.rglob("*.json"))
    kodi.choose(LEXMEDIA)
    looks(keeper, kodi)
    assert not kodi.shown
    kodi.choose(ESTUARY)
    looks(keeper, kodi)
    assert kodi.shown


ENDS = {"the helper ends": lambda kodi: None, "Kodi quits": Kodi.quit, "the power goes": Kodi.power_cut}


@pytest.mark.parametrize("end", ENDS)
@pytest.mark.parametrize("before, here, there", [(True, None, None), (True, True, None), (True, None, False), (False, True, None), (False, None, True), (True, True, False)])
def test_an_end_between_any_two_steps_does_nothing_twice(helper, tmp_path, before, here, there, end):
    """A round trip with a restart at every place in it, also between a look and the moment Kodi goes through its queue."""
    def journey(kodi, keepers):
        look = lambda: keepers[-1].settle(kodi.skin)
        there_and_back = [look, look, kodi.work, kodi.work, *([] if here is None else [lambda: kodi.set(here)]), look, lambda: (kodi.choose(ESTUARY), kodi.save()), look, look, kodi.work, kodi.work,
                          *([] if there is None else [lambda: kodi.set(there)]), look, lambda: (kodi.choose(LEXMEDIA), kodi.save()), look, look, kodi.work, kodi.work]
        return there_and_back

    steps = len(journey(Kodi(tmp_path), [None]))
    for cut in range(steps + 1):
        folder = tmp_path / str(cut)
        folder.mkdir()
        kodi, keepers = Kodi(folder, before), []
        keepers.append(helper(kodi))
        for number, step in enumerate(journey(kodi, keepers)):
            if number == cut:
                ENDS[end](kodi)
                keepers.append(helper(kodi))
                looks(keepers[-1], kodi)
            step()
        looks(keepers[-1], kodi)
        assert (kodi.shown, kodi.skin) == (bool(here), LEXMEDIA), cut
        kodi.choose(ESTUARY)
        looks(keepers[-1], kodi)
        assert kodi.shown is (before if there is None else there), cut


def test_a_power_cut_that_takes_the_new_skin_back_does_not_mix_the_values(helper, tmp_path):
    kodi = Kodi(tmp_path)
    keeper = helper(kodi)
    looks(keeper, kodi)
    kodi.choose(ESTUARY)
    looks(keeper, kodi)
    kodi.choose(LEXMEDIA)
    keeper.settle(kodi.skin)
    keeper.settle(kodi.skin)  # the file says that LexMedia has its value, and Kodi has not saved anything yet
    kodi.power_cut()
    assert (kodi.shown, kodi.skin) == (True, ESTUARY)
    keeper = helper(kodi)
    looks(keeper, kodi)
    assert kodi.shown
    kodi.choose(LEXMEDIA)
    looks(keeper, kodi)
    assert not kodi.shown


def test_nothing_happens_while_kodi_asks_whether_to_keep_the_skin(helper, tmp_path):
    kodi = Kodi(tmp_path)
    keeper = helper(kodi)
    looks(keeper, kodi)
    kodi.choose(ESTUARY)
    kodi.question, kodi.written[:] = True, []
    looks(keeper, kodi)
    assert kodi.written == []
    kodi.choose(LEXMEDIA)  # it was not kept
    kodi.question = False
    looks(keeper, kodi)
    assert kodi.written == [] and not kodi.shown
    kodi.choose(ESTUARY)
    looks(keeper, kodi)
    assert kodi.written == [True]


def test_a_skin_that_is_seen_only_once_is_none(helper, tmp_path):
    """While Kodi changes the profile its settings are those of neither, and the helper of the one before has not ended yet."""
    kodi = Kodi(tmp_path)
    keeper = helper(kodi)
    looks(keeper, kodi)
    kodi.asked.clear()
    keeper.settle(ESTUARY)
    looks(keeper, kodi)
    assert kodi.asked == [] and not kodi.shown


def test_nothing_is_asked_of_kodi_in_a_quiet_second(helper, tmp_path):
    kodi = Kodi(tmp_path)
    keeper = helper(kodi)
    for skin in (LEXMEDIA, ESTUARY, LEXMEDIA):
        kodi.choose(skin)
        looks(keeper, kodi)
        kodi.asked.clear()
        kodi.builtins.clear()
        looks(keeper, kodi, 20)
        assert kodi.asked == kodi.builtins == []


def test_two_profiles_have_a_file_each(helper, tmp_path):
    folders = [tmp_path / name for name in ("one", "two")]
    kodis = [Kodi(folder, shown) for folder, shown in zip(folders, (True, False))]
    for kodi in kodis:
        looks(helper(kodi), kodi)
    kodis[0].set(True)
    for kodi, shown in zip(kodis, (True, False)):
        keeper = helper(kodi)
        looks(keeper, kodi)
        assert kodi.shown is shown
        kodi.choose(ESTUARY)
        looks(keeper, kodi)
        assert kodi.shown is shown
    assert all(len([one for one in folder.rglob("*") if one.is_file()]) == 1 for folder in folders)


def file_of(kodi):
    return next(one for one in kodi.folder.rglob("*") if one.is_file())


@pytest.mark.parametrize("text", ["", "{", "[]", "{}", '{"here": true}', '{"here": 1, "elsewhere": 0, "holds": "here", "saved": true}', '{"here": true, "elsewhere": true, "holds": "x", "saved": true}', "\xff"])
@pytest.mark.parametrize("shown", [True, False])
@pytest.mark.parametrize("skin", [LEXMEDIA, ESTUARY])
def test_a_damaged_file_changes_nothing_and_is_written_anew(helper, tmp_path, text, shown, skin):
    kodi = Kodi(tmp_path)
    looks(helper(kodi), kodi)
    file_of(kodi).write_bytes(text.encode("latin-1"))
    kodi.choose(skin)
    kodi.set(shown)
    keeper = helper(kodi)
    looks(keeper, kodi)
    assert kodi.shown is shown and json.loads(file_of(kodi).read_text())
    kodi.choose(ESTUARY if skin == LEXMEDIA else LEXMEDIA)
    looks(keeper, kodi)
    assert kodi.shown is (True if skin == LEXMEDIA else shown), "the other skins get what Kodi begins with, for what LexMedia has says nothing of them"
    kodi.choose(skin)
    looks(keeper, kodi)
    assert kodi.shown is shown


@pytest.mark.parametrize("broken", ["file_contents", "replace_contents"])
def test_without_the_file_the_setting_stays_as_it_is(helper, tmp_path, monkeypatch, broken):
    """What Kodi has now would be lost."""
    kodi = Kodi(tmp_path)
    keeper = helper(kodi)
    works = getattr(kodi.module, broken)
    monkeypatch.setattr(kodi.module, broken, Mock(side_effect=PermissionError))
    looks(keeper, kodi, 5)
    assert kodi.shown and kodi.written == []
    assert kodi.module.xbmc.log.call_count == 1, "said once"
    monkeypatch.setattr(kodi.module, broken, works)
    looks(keeper, kodi)
    assert not kodi.shown


def test_the_value_is_not_put_again_while_the_helper_runs(helper, tmp_path, monkeypatch):
    """Also when the file cannot take the note that Kodi has saved it. A call that fails is logged by the listener."""
    kodi = Kodi(tmp_path)
    keeper = helper(kodi)
    keeper.settle(LEXMEDIA)
    keeper.settle(LEXMEDIA)
    monkeypatch.setattr(kodi.module, "replace_contents", Mock(side_effect=PermissionError))
    with pytest.raises(PermissionError):
        kodi.work()
    kodi.set(True)
    looks(keeper, kodi)
    assert kodi.shown


@pytest.fixture
def unnoted(helper, tmp_path, monkeypatch):
    """LexMedia has its value and Kodi has saved it, but the file could not take the note of that."""
    kodi = Kodi(tmp_path)
    keeper = helper(kodi)
    keeper.settle(LEXMEDIA)
    keeper.settle(LEXMEDIA)
    works = kodi.module.replace_contents
    monkeypatch.setattr(kodi.module, "replace_contents", Mock(side_effect=PermissionError))
    with pytest.raises(PermissionError):
        kodi.work()
    kodi.asked.clear()
    keeper.settle(LEXMEDIA)
    monkeypatch.setattr(kodi.module, "replace_contents", works)
    return kodi, keeper


def test_a_note_that_failed_is_written_later_so_the_viewer_keeps_the_last_word(unnoted, helper):
    kodi, keeper = unnoted
    kodi.set(True)
    looks(keeper, kodi)
    assert kodi.asked == [], "that needs only the file"
    looks(helper(kodi), kodi)
    assert kodi.shown


def test_a_note_that_failed_is_written_once(unnoted, monkeypatch):
    kodi, keeper = unnoted
    looks(keeper, kodi, 1)
    monkeypatch.setattr(kodi.module, "read_file", Mock(side_effect=AssertionError))
    looks(keeper, kodi)


def test_the_choice_of_the_viewer_is_kept_when_the_skin_changes_before_the_note(unnoted):
    kodi, keeper = unnoted
    kodi.set(True)
    for skin in (ESTUARY, LEXMEDIA):
        keeper.seen = side_of(kodi, skin)  # it was seen a moment ago, so that this look is the one that settles it
        kodi.choose(skin)
        looks(keeper, kodi)
        assert kodi.shown


def side_of(kodi, skin):
    return kodi.module.HERE if skin == LEXMEDIA else kodi.module.ELSEWHERE


def test_a_note_for_the_skin_before_says_nothing_of_the_new_one(unnoted, helper):
    kodi, keeper = unnoted
    keeper.seen = side_of(kodi, ESTUARY)
    kodi.choose(ESTUARY)
    keeper.settle(ESTUARY)
    keeper.settle(ESTUARY)
    kodi.power_cut()  # Kodi has not saved the value of the new skin
    kodi.choose(ESTUARY)
    looks(helper(kodi), kodi)
    assert kodi.shown


@pytest.mark.parametrize("answer", [{"id": 1, "error": {"code": -32602}}, {"id": 1, "result": {}}, {"id": 1, "result": {"value": None}}, {"id": 1, "result": {"value": "yes"}}, {"id": 1, "result": {"value": 1}}])
@pytest.mark.parametrize("begins", ["first", "damaged", "another skin"])
def test_an_answer_that_is_neither_yes_nor_no_is_not_a_choice(helper, tmp_path, answer, begins):
    kodi = Kodi(tmp_path)
    keeper = helper(kodi)
    if begins != "first":
        looks(keeper, kodi)
        kodi.set(True)
    if begins == "damaged":
        file_of(kodi).write_text("{")
        keeper = helper(kodi)
    if begins == "another skin":
        kodi.choose(ESTUARY)
    before = {one: one.read_bytes() for one in tmp_path.rglob("*") if one.is_file()}
    kodi.written.clear()
    kodi.odd_answer = answer
    looks(keeper, kodi, 5)
    assert kodi.written == [] and {one: one.read_bytes() for one in tmp_path.rglob("*") if one.is_file()} == before
    assert ["could not be kept" in call[0][0] for call in kodi.module.xbmc.log.call_args_list].count(True) == 1, "said once"
    kodi.odd_answer = None
    looks(keeper, kodi)
    assert kodi.shown is (begins != "first")
    kodi.choose(LEXMEDIA if begins == "another skin" else ESTUARY)
    looks(keeper, kodi)
    assert kodi.shown


def test_the_switch_does_nothing_without_an_answer(helper, tmp_path):
    kodi = Kodi(tmp_path)
    looks(helper(kodi), kodi)
    kodi.written.clear()
    kodi.odd_answer = {"id": 1, "result": {}}
    with pytest.raises(kodi.module.NoAnswer):
        kodi.commands["parent_items"]("")
    assert kodi.written == []


@pytest.mark.parametrize("media", [True, False])
def test_an_open_list_is_read_anew_when_the_value_changes(helper, tmp_path, media):
    kodi = Kodi(tmp_path)
    kodi.media = media
    keeper = helper(kodi)
    looks(keeper, kodi)
    assert kodi.builtins.count("Container.Refresh") == media
    kodi.commands["parent_items"]("")
    assert kodi.builtins.count("Container.Refresh") == 2 * media
    kodi.set(False)
    kodi.choose(ESTUARY)
    looks(keeper, kodi)
    kodi.set(False)
    kodi.builtins.clear()
    kodi.choose(LEXMEDIA)
    looks(keeper, kodi)
    assert "Container.Refresh" not in kodi.builtins, "off in both"


def test_the_switch_turns_the_setting_and_has_kodi_save_it(helper, tmp_path):
    kodi = Kodi(tmp_path)
    keeper = helper(kodi)
    looks(keeper, kodi)
    for shown in (True, False, True):
        kodi.commands["parent_items"]("")
        kodi.work()
        assert kodi.disk == (shown, LEXMEDIA)
        looks(keeper, kodi)
        assert kodi.shown is shown
    kodi.set(False)
    kodi.commands["parent_items"]("")
    assert kodi.shown, "it turns what Kodi has, whoever has set that"


def test_no_other_skin_gets_a_setting_of_ours(helper, tmp_path):
    """Skin.Reset has Kodi save its settings and leaves nothing in the skin; Skin.SetString would leave its name there."""
    kodi = Kodi(tmp_path)
    keeper = helper(kodi)
    looks(keeper, kodi)
    kodi.choose(ESTUARY)
    kodi.builtins.clear()
    looks(keeper, kodi)
    assert [action.partition("(")[0] for action in kodi.builtins] == ["Skin.Reset", "NotifyAll"]


def test_the_service_looks_after_it_and_writes_nothing_as_it_ends(helper, tmp_path, monkeypatch):
    kodi = Kodi(tmp_path)
    helper(kodi)
    from lexmedia import listener
    ahead = iter([lambda: None] * 4)

    class Watcher:
        art, worker, running = Mock(due=None), None, []

        def start(self, _):
            pass

        def waitForAbort(self, _):
            step = next(ahead, None)
            if step is None:
                kodi.asked.clear()
                kodi.written.clear()
                kodi.choose(ESTUARY)
                return True
            kodi.work()
            return False

    monkeypatch.setitem(kodi.commands, "libraries", lambda: None)  # test_library_list has it
    monkeypatch.setattr(listener, "Listener", Watcher)
    monkeypatch.setattr(listener, "time", Mock(monotonic=count().__next__))
    monkeypatch.setattr(listener.own_keys, "Keys", lambda: Mock(to_ask=lambda: False))
    monkeypatch.setattr(listener.kodi, "home", lambda: Mock(getProperty=lambda _: ""))
    from lexmedia import area_settings
    monkeypatch.setattr(area_settings, "theme_pending", lambda: Mock(exists=lambda: False))
    listener.serve()
    assert not kodi.shown and kodi.written == [] and kodi.asked == []
