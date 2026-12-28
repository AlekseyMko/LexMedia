"""The rows of a tree of folders as Kodi has drawn them, which is up to a second after they were written."""
import re

DRAWN = re.compile(r"Container\(55\)\.ListItem(?:(Position|Absolute)\((\d+)\))?\.Property\((\w+)\)")


def label_of_a_row(label, name, screen, at=0, first=0):
    """What Kodi answers to a label about a row, or None when it is another label. screen: the properties of Home that it has drawn, name: the rows in them,
    at: the selected row, first: the uppermost one that is seen."""
    if asked := DRAWN.fullmatch(label):
        place, number, field = asked.groups()
        row = {"Position": first, "Absolute": 0}[place] + int(number) if place else at
        return str(screen.get(f"{name}.{row}.{field}", ""))
    return None
