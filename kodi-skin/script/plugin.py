import sys
from pathlib import Path

LIBRARY = str(Path(__file__).parent / "resources/lib")
if LIBRARY not in sys.path:
    sys.path.insert(0, LIBRARY)
from lexmedia import main  # noqa: E402

main.directory(sys.argv[0], int(sys.argv[1]), sys.argv[2])
