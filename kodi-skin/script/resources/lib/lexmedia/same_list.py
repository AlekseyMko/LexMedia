"""The open list of Music at the end of a scan. Kodi 21 loads it twice then, and if the first load takes more than 100 ms, the second runs within it: both wait for the
helper on one object, both can take the same rows from it, and that ends Kodi. It also holds the lock of its interface for those 100 ms, so a script that asks the
interface anything, a property or a condition, never answers in time.

So the first load is given the rows the viewer sees already. Kodi keeps the Python of a list for the next one, and with it what is noted here. The second load, on its
own then, brings the new rows. A list that is still being made when the scan ends has those loads within its own; it is given no rows, and is loaded anew when all is over.

Several scripts and the service have to know of each other, so what goes on is in a file. It is there from the start of a scan until the service has seen its end."""
from pathlib import Path

import xbmc
import xbmcvfs

LAST = {"place": "", "items": []}
NOTHING, LOADING, GIVEN = "", "loading", "given"  # since the start of the scan: a list is being made, or was given its rows of before


def scan_file():
    return Path(xbmcvfs.translatePath("special://temp/")) / "lexmedia-music-scan"


def told():
    try:
        return scan_file().read_text()
    except FileNotFoundError:
        return None


def tell(what):
    scan_file().write_text(what)


def scan_asked():
    tell(NOTHING)


def scan_begun():
    """As Kodi tells the service. A short scan is over by then, and its first load too, so what was told stays."""
    scan_file().touch()


def scan_forgotten():
    scan_file().unlink(missing_ok=True)


def scan_runs():
    return xbmc.getCondVisibility("Library.IsScanningMusic")


def note(place, items):
    LAST.update(place=place, items=items)


def again(place):
    """The rows given last, for the first load of the same list since the start of a scan. Nothing here may ask the interface."""
    if LAST["place"] != place or told() != NOTHING:
        return None
    tell(GIVEN)
    return LAST["items"]


def load_begins():
    before = told()
    if before not in (None, GIVEN) or before == GIVEN and scan_runs():
        tell(LOADING)


def read_too_soon():
    """At the end of a load: whether the scan ended meanwhile, so that Kodi may have loaded its list within this load."""
    if told() in (None, GIVEN):
        return False
    tell(NOTHING)
    return not scan_runs()
