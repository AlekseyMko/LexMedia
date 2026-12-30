import sys
from pathlib import Path

LIBRARY = str(Path(__file__).parent / "resources/lib")
if LIBRARY not in sys.path:
    sys.path.insert(0, LIBRARY)
from lexmedia import kodi, main, odd_names  # noqa: E402

odd_names.let_in()
kodi.ask_one_at_a_time()
main.directory(sys.argv[0], int(sys.argv[1]), sys.argv[2])
