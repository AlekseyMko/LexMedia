#!/usr/bin/env python3
"""usage: uv run python kodi-skin/build.py [out folder] - builds skin.lexmedia and script.lexmedia and checks them."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from builder.assemble import build  # noqa: E402
from builder.check import faults  # noqa: E402
from builder.ways import controls  # noqa: E402


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "build"
    skin = build(out)
    (out / "ways.json").write_text(json.dumps(controls(skin / "xml")))
    found = faults(skin)
    print(*found, sep="\n")
    size = sum(file.stat().st_size for file in skin.rglob("*") if file.is_file())
    print(f"{skin}: {size / 1e6:.1f} MB, {len(found)} faults")
    sys.exit(bool(found))


if __name__ == "__main__":
    main()
