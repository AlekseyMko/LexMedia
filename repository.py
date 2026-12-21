"""Publish the two verified ZIPs from one GitHub release as a Kodi repository."""
import hashlib
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path, PurePosixPath

from package import archive

BASE = "https://alekseymko.github.io/LexMedia/kodi/"
CHANNELS = {
    "release": ("repository.lexmedia", "LexMedia Repository", BASE),
    "nightly": ("repository.lexmedia.nightly", "LexMedia Nightly Repository", "https://alekseymko.github.io/LexMedia/kodi-nightly/"),
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checksum(path, value=None):
    path.with_name(path.name + ".sha256").write_text((value or digest(path)) + "\n", encoding="ascii")


def bootstrap(site, base, ident="repository.lexmedia", name="LexMedia Repository"):
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / ident
        source.mkdir()
        root = ET.parse(Path(__file__).with_name("repository.xml"))
        root.getroot().set("id", ident)
        root.getroot().set("name", name)
        for field in ("info", "checksum", "datadir"):
            node = root.find(f"extension/dir/{field}")
            node.text = base + (node.text or "")
        root.write(source / "addon.xml", encoding="utf-8", xml_declaration=True)
        target = site / source.name
        target.mkdir()
        package = archive(source, target)
        checksum(package)
        shutil.copyfile(package, site / f"{ident}.zip")
        return root.getroot()


def version(value):
    """A release is X.Y.Z; a nightly adds +N, which Kodi orders above X.Y.Z and below the next release."""
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:\+[0-9]+)?", value):
        raise ValueError("Invalid version")
    return tuple(map(int, re.split(r"[.+]", value)))


def stage(source, site, name, sums):
    package, = source.glob(f"{name}-*.zip")
    verified = digest(package)
    if sums.get(package.name) != verified:
        raise ValueError("Release checksum mismatch")
    with zipfile.ZipFile(package) as bundle:
        addon = ET.fromstring(bundle.read(f"{name}/addon.xml"))
        number = addon.attrib["version"]
        version(number)
        if addon.get("id") != name or package.name != f"{name}-{number}.zip" or bundle.testzip():
            raise ValueError("Invalid release archive")
        target = site / name
        target.mkdir()
        for asset in addon.findall("extension/assets/*"):
            path = PurePosixPath(asset.text)
            if path.is_absolute() or ".." in path.parts or path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
                raise ValueError("Invalid artwork path")
            (target / path).parent.mkdir(parents=True, exist_ok=True)
            (target / path).write_bytes(bundle.read(f"{name}/{path}"))
        shutil.copyfile(package, target / package.name)
        checksum(target / package.name, verified)
        return addon


def publish(source, site, tag, channel="release"):
    ident, name, base = CHANNELS[channel]
    sums = {}
    for line in (source / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        value, filename = line.split()
        sums[filename] = value
    site.mkdir(parents=True, exist_ok=False)
    skin = stage(source, site, "skin.lexmedia", sums)
    helper = stage(source, site, "script.lexmedia", sums)
    if tag != "v" + skin.attrib["version"]:
        raise ValueError("Release tag differs from skin version")
    required = skin.find("requires/import[@addon='script.lexmedia']")
    if required is None or version(helper.attrib["version"]) < version(required.attrib["version"]):
        raise ValueError("Incompatible helper version")
    index = ET.Element("addons")
    index.extend([bootstrap(site, base, ident, name), helper, skin])
    ET.ElementTree(index).write(site / "addons.xml", encoding="utf-8", xml_declaration=True)
    checksum(site / "addons.xml")


if __name__ == "__main__":
    publish(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], *sys.argv[4:5])
