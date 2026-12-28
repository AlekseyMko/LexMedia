import sys
from pathlib import Path

import xbmc

first = xbmc.Monitor()  # Kodi says only once that the script has to stop, and the modules take a while to load
sys.path.insert(0, str(Path(__file__).parent / "resources/lib"))
from lexmedia import listener, odd_names  # noqa: E402

odd_names.let_in()
listener.serve(first.abortRequested)
