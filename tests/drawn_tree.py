"""The rows of a tree of folders as Kodi draws them: each says of which writing it is."""
import re

STAMP = re.compile(r"Container\(55\)\.ListItemAbsolute\((\d+)\)\.Property\(stamp\)")


def stamp(label, name, screen):
    """What Kodi answers to this label, or None when it is another one. screen: the properties of Home that it has drawn, name: the rows in them."""
    asked = STAMP.fullmatch(label)
    return asked and str(screen.get(f"{name}.{asked[1]}.stamp", ""))


def on_screen(area, monkeypatch, rows, labels):
    """These rows are written and drawn; the other labels of Kodi are as given."""
    tree = area.DrawnRows("tree")
    monkeypatch.setitem(area.DRAWN, "tree", tree)
    monkeypatch.setattr(area.xbmc, "executebuiltin", lambda command: None, raising=False)
    number = str(tree.write(rows))
    monkeypatch.setattr(area.xbmc, "getInfoLabel", lambda label: number if STAMP.fullmatch(label) else labels.get(label, ""), raising=False)
