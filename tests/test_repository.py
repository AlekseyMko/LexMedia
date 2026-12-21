import hashlib
import html
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from repository import publish


@pytest.mark.parametrize("guide", ["README.md", "docs/index.html", "RELEASE_NOTES.md"])
def test_migration_switches_away_from_lexmedia_before_reinstalling_the_skin(guide):
    source = (Path(__file__).resolve().parents[1] / guide).read_text(encoding="utf-8")
    section = source.split("Already installed the two ZIPs?", 1)[1].split("</details>", 1)[0]
    steps = html.unescape(re.sub(r"<[^>]+>", "", section)).replace("**", "").split("Leave automatic updates", 1)[0]
    assert "even if the version" in steps
    helper = steps.index("LexMedia helper > Versions")
    estuary = steps.index("Estuary")
    skin = steps.index("Skin > LexMedia > Versions")
    assert helper < estuary < skin
    assert "LexMedia Repository" in steps[helper:estuary]
    assert "LexMedia Repository" in steps[skin:]
    assert "switch back to LexMedia" in steps[skin:]


def candidate(folder, helper="0.2.0"):
    sums = []
    for name, version in (("skin.lexmedia", "0.1.0"), ("script.lexmedia", helper)):
        path = folder / f"{name}-{version}.zip"
        with zipfile.ZipFile(path, "w") as archive:
            root = ET.Element("addon", id=name, version=version)
            if name == "skin.lexmedia":
                ET.SubElement(ET.SubElement(root, "requires"), "import", addon="script.lexmedia", version="0.2.0")
            assets = ET.SubElement(ET.SubElement(root, "extension", point="xbmc.addon.metadata"), "assets")
            ET.SubElement(assets, "icon").text = "resources/icon.png"
            archive.writestr(f"{name}/resources/icon.png", b"icon")
            archive.writestr(f"{name}/addon.xml", ET.tostring(root))
        sums.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}")
    (folder / "SHA256SUMS").write_text("\n".join(sums))


def test_installable_repository(tmp_path):
    candidate(tmp_path)
    site = tmp_path / "site"
    publish(tmp_path, site, "v0.1.0")
    index = site / "addons.xml"
    assert (site / "addons.xml.sha256").read_text().strip() == hashlib.sha256(index.read_bytes()).hexdigest()
    addons = ET.parse(index).getroot()
    assert sorted(a.get("id") for a in addons) == ["repository.lexmedia", "script.lexmedia", "skin.lexmedia"]
    for addon in addons:
        name = addon.attrib["id"]
        package = site / name / f"{name}-{addon.attrib['version']}.zip"
        assert package.with_suffix(".zip.sha256").read_text().strip() == hashlib.sha256(package.read_bytes()).hexdigest()
        if name != "repository.lexmedia":
            assert (site / name / "resources/icon.png").read_bytes() == b"icon"
            assert package.read_bytes() == (tmp_path / package.name).read_bytes()
        else:
            assert (site / "repository.lexmedia.zip").read_bytes() == package.read_bytes()
            with zipfile.ZipFile(package) as archive:
                directory = ET.fromstring(archive.read("repository.lexmedia/addon.xml")).find("extension/dir")
                assert directory.findtext("datadir") == "https://alekseymko.github.io/LexMedia/kodi/"
                assert directory.findtext("hashes") == "sha256"


def test_invalid_release(tmp_path):
    candidate(tmp_path)
    with pytest.raises(ValueError):
        publish(tmp_path, tmp_path / "wrong", "v0.2.0")
    (tmp_path / "skin.lexmedia-0.1.0.zip").write_bytes(b"damaged")
    with pytest.raises(ValueError, match="checksum"):
        publish(tmp_path, tmp_path / "broken", "v0.1.0")


def test_outdated_helper(tmp_path):
    candidate(tmp_path, "0.1.9")
    with pytest.raises(ValueError, match="helper"):
        publish(tmp_path, tmp_path / "site", "v0.1.0")
