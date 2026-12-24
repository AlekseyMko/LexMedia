"""usage: released.py <folder of the latest release> <dist> - Kodi installs a change only under a higher version."""
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from repository import version

ADDONS = ("script.lexmedia", "skin.lexmedia")


def contents(folder, name):
    packages = sorted(folder.glob(f"{name}-*.zip"))
    if len(packages) != 1:
        raise ValueError(f"{folder} must hold one {name} ZIP, it holds {len(packages)}")
    with zipfile.ZipFile(packages[0]) as bundle:
        files = {entry: bundle.read(entry) for entry in bundle.namelist()}
    return ET.fromstring(files[f"{name}/addon.xml"]).get("version"), files


def faults(released, built):
    for name in ADDONS:
        old, before = contents(released, name)
        new, after = contents(built, name)
        if version(new) < version(old):
            yield f"{name} {new} is lower than the released {old}"
        elif version(new) == version(old) and after != before:
            changed = sorted(entry for entry in before.keys() | after.keys() if before.get(entry) != after.get(entry))
            yield f"{name} {new} is released already, raise its version. Changed: {', '.join(changed)}"


if __name__ == "__main__":
    found = list(faults(Path(sys.argv[1]), Path(sys.argv[2])))
    print(*found, sep="\n", file=sys.stderr)
    sys.exit(bool(found))
