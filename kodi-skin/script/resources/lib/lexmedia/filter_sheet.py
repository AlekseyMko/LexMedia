"""The filter panel. The script lives as long as the panel is open; the library is read once, after it has closed."""
import xbmcaddon
import xbmcgui

from . import filter_rows, kodi, library, library_folders

LIST, ARROW, BESIDE = 50, 51, 690
LEFT, RIGHT, UP, DOWN = 1, 2, 3, 4
BACK = (9, 10, 92)


class Sheet(xbmcgui.WindowXMLDialog):
    def start(self, name, chosen):
        self.library, self.chosen, self.page, self.query = name, dict(chosen), "", ""
        self.say = filter_rows.texts(kodi.spoken())
        found = library.items(kodi.call, name, list(filter_rows.VALUE_PAGES), library_folders.load())
        self.offered = {field: library.values(found, field) for field in filter_rows.VALUE_PAGES}
        self.offered.update({field: [field] for field in filter_rows.PAGES if field not in filter_rows.VALUE_PAGES})

    def onInit(self):
        self.fill()
        self.setFocusId(LIST)

    def fill(self, at=0):
        self.rows = (filter_rows.page(self.page, self.chosen, self.offered, self.say, self.query) if self.page
                     else filter_rows.root(self.chosen, self.offered, self.say))
        self.setProperty("title", self.say[self.page or "filters"])
        self.setProperty("page", self.page)
        items = []
        for one in self.rows:
            item = xbmcgui.ListItem(one["label"], one["value"])
            item.setProperty("kind", one["kind"])
            item.setProperty("checked", "1" if one["checked"] else "")
            items.append(item)
        control = self.getControl(LIST)
        control.reset()
        control.addItems(items)
        control.selectItem(at)

    def press(self, step=None):
        at = self.getControl(LIST).getSelectedPosition()
        one = self.rows[at]
        if step and one["kind"] not in ("step", "exclude"):
            return
        if step and one["kind"] == "exclude":
            self.chosen = filter_rows.excluded(self.chosen, self.page, step > 0)
            self.fill(at)
            return
        if one["kind"] == "page":
            self.page, self.query = one["key"], ""
            self.fill()
            self.setFocusId(ARROW)
            return
        if one["kind"] == "search":
            self.query = xbmcgui.Dialog().input(self.say["search"], self.query)
            self.fill(at)
            return
        entered = ""
        if one["kind"] == "number":
            entered = xbmcgui.Dialog().numeric(0, self.say[one["key"]], one["value"])
        elif one["kind"] == "text":
            entered = xbmcgui.Dialog().input(self.say["hint"], self.chosen.get(self.page, {}).get("text", ""))
        before = len(self.rows)
        self.chosen = library.stepped(self.chosen, one["key"], step) if step else filter_rows.pressed(self.chosen, self.page, one, entered)
        self.fill(0 if one["kind"] == "clear" else at)
        if not self.page and len(self.rows) != before and one["kind"] != "clear":
            self.getControl(LIST).selectItem(at + len(self.rows) - before)

    def up(self):
        if not self.page:
            self.close()
            return
        self.page = ""
        self.fill()
        self.setFocusId(LIST)

    def onClick(self, control):
        if control == LIST:
            self.press()
        elif control == ARROW:
            self.up()
        elif control == BESIDE:
            self.close()

    def onAction(self, action):
        number = action.getId()
        if number in BACK:
            self.up()
        elif number in (LEFT, RIGHT) and self.getFocusId() == LIST:
            self.press(1 if number == RIGHT else -1)


def ask(name, chosen):
    sheet = Sheet("script-lexmedia-filters.xml", xbmcaddon.Addon("script.lexmedia").getAddonInfo("path"))
    sheet.start(name, chosen)
    sheet.doModal()
    return library.cleaned(sheet.chosen)
