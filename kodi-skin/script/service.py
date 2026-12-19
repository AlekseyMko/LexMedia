import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "resources/lib"))
from lexmedia import listener  # noqa: E402

listener.serve()
