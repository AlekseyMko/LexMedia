"""The open list of Music at the end of a scan. Kodi 21 loads it twice then, and if the first load takes more than 100 ms, the second runs within it: both wait for the
helper on one object, both can take the same rows from it, and that ends Kodi. It also holds the lock of its interface for those 100 ms, so a script that asks the
interface anything, a property or a condition, never answers in time.

So from the start of a scan the same list is given the rows the viewer sees already, at once: Kodi keeps the Python of a list for the next one, and with it what is noted
here. The service has the list loaded anew when Kodi has done with those loads. A list that is still being made when the scan ends has them within its own load. It is
given no rows, and is loaded anew as well.

Several scripts and the service have to know of each other, so what goes on is in a file. It is there from the start of a scan until the service has seen its end."""
from pathlib import Path

import xbmc
import xbmcvfs

LAST = {"place": "", "items": []}
NOTHING, LOADING, OLD, FRESH = "", "loading", "old", "fresh"  # a list is being made; the open one shows what was; the next one is to be made whatever is noted here
LOAD_ANEW = "NotifyAll(script.lexmedia,music_load_anew)"


def scan_file():
    return Path(xbmcvfs.translatePath("special://temp/")) / "lexmedia-music-scan"


def told():
    try:
        return scan_file().read_text()
    except FileNotFoundError:
        return None


def tell(what):
    scan_file().write_text(what)


def scan_begun():
    """As Kodi tells the service, and before the helper asks for a scan. What was told stays: a short scan is over by then, and a list may still wait for its rows."""
    scan_file().touch()


def scan_forgotten():
    scan_file().unlink(missing_ok=True)


def scan_runs():
    return xbmc.getCondVisibility("Library.IsScanningMusic")


def again(place):
    """The rows given last, for the same list. Nothing here may ask the interface."""
    if LAST["place"] != place or told() not in (NOTHING, OLD):
        return None
    tell(OLD)
    return LAST["items"]


def made(place, make):
    """The rows of a list that `make` has to read. Once the scan is over nobody gets them, see above, and Kodi may not have heard of that end yet."""
    if told() is not None:
        tell(LOADING)
    late = over()
    items = [] if late else make()
    if late or over():
        tell(OLD)
        items = []
    elif told() is not None:
        tell(NOTHING)
    note(place, items)
    return items


def over():
    return told() is not None and not scan_runs()


def note(place, items):
    LAST.update(place=place, items=items)


def asks_for_more():
    return told() == OLD
