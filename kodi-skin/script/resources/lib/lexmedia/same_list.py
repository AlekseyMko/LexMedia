"""The open list of Music at the end of a scan. Kodi 21 loads it twice then, and if the first load takes more than 100 ms, the second runs within it: both wait for the
helper on one object, both can take the same rows from it, and that ends Kodi. It also holds the lock of its interface for those 100 ms, so a script that asks the
interface anything, a property or a condition, never answers in time.

So the first load is given the rows the viewer sees already. Kodi keeps the Python of a list for the next one, and with it what is noted here. The second load, on its
own then, brings the new rows. Nothing here may ask the interface: that a scan runs is a file."""
from pathlib import Path

import xbmcvfs

LAST = {"place": "", "name": "", "items": [], "given_again": False}


def scan_file():
    return Path(xbmcvfs.translatePath("special://temp/")) / "lexmedia-music-scan"


def scan_runs(yes):
    """From the start of a scan until the open list has been loaded after it."""
    if yes:
        scan_file().touch()
    else:
        scan_file().unlink(missing_ok=True)


def note(place, name="", items=()):
    LAST.update(place=place, name=name, items=items, given_again=False)


def again(place):
    """(name, items) of the list given last when this is the first load of the same one after it while a scan runs or has just ended, else None."""
    if LAST["place"] != place or LAST["given_again"] or not scan_file().exists():
        return None
    LAST["given_again"] = True
    return LAST["name"], LAST["items"]
