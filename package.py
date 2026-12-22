"""Build and validate a local Kodi release candidate."""
import hashlib
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def archive(addon, output):
    metadata = ET.parse(addon / "addon.xml").getroot()
    if metadata.get("id") != addon.name:
        raise ValueError("Add-on directory must match its ID")
    target = output / f"{addon.name}-{metadata.attrib['version']}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(addon.rglob("*")):
            if path.is_symlink():
                raise ValueError("Symlinks cannot be included in an add-on")
            if path.is_file() and path.name not in {".DS_Store", ".gitkeep"} and path.suffix != ".pyc":
                info = zipfile.ZipInfo(path.relative_to(addon.parent).as_posix())
                info.external_attr = 0o100644 << 16
                bundle.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(target) as bundle:
        if bundle.testzip() or bundle.read(f"{addon.name}/addon.xml") != (addon / "addon.xml").read_bytes():
            raise ValueError("Invalid Kodi archive")
    return target


def stamp(build, number):
    """A nightly is X.Y.Z+N: newer than X.Y.Z and earlier nightlies, older than the next release. Kodi updates an add-on only from
    the repository it came from, so changing channel is a manual step."""
    for name in ("script.lexmedia", "skin.lexmedia"):
        path = build / name / "addon.xml"
        tree = ET.parse(path)
        tree.getroot().set("version", f"{tree.getroot().get('version')}+{int(number)}")
        tree.write(path, encoding="utf-8", xml_declaration=True)


def main(number=None):
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        build = Path(folder)
        subprocess.run([sys.executable, str(ROOT / "kodi-skin/build.py"), folder], check=True)
        if number is not None:
            stamp(build, number)
        files = [archive(build / name, build) for name in ("script.lexmedia", "skin.lexmedia")]
        files.append(build / "lexmedia.xml")
        sums = []
        for path in files:
            sums.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n")
            shutil.copyfile(path, output / path.name)
        (output / "SHA256SUMS").write_text("".join(sums), encoding="ascii")


if __name__ == "__main__":
    main(*sys.argv[1:2])
