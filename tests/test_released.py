import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from released import faults  # noqa: E402

FILES = {"resources/a.py": b"a", "resources/b.py": b"b"}


def addons(folder, version="0.2.1", files=FILES, changed="script.lexmedia"):
    """A folder with the two ZIPs; `version` and `files` are those of `changed`, the other add-on stays as released."""
    folder.mkdir()
    for name in ("script.lexmedia", "skin.lexmedia"):
        number, content = (version, files) if name == changed else ("0.2.1", FILES)
        with zipfile.ZipFile(folder / f"{name}-{number}.zip", "w") as bundle:
            bundle.writestr(f"{name}/addon.xml", f'<addon id="{name}" version="{number}"/>')
            for path, data in content.items():
                bundle.writestr(f"{name}/{path}", data)
    return folder


@pytest.mark.parametrize("name", ["script.lexmedia", "skin.lexmedia"])
@pytest.mark.parametrize("version, files, fault", [
    ("0.2.1", FILES, None),
    ("0.2.1", {**FILES, "resources/a.py": b"other"}, "resources/a.py"),
    ("0.2.1", {**FILES, "resources/c.py": b"c"}, "resources/c.py"),
    ("0.2.1", {"resources/a.py": b"a"}, "resources/b.py"),
    ("0.10.0", {**FILES, "resources/a.py": b"other"}, None),
    ("0.2.0", FILES, "lower than the released 0.2.1"),
])
def test_a_changed_addon_needs_a_higher_version(tmp_path, name, version, files, fault):
    found = list(faults(addons(tmp_path / "released"), addons(tmp_path / "dist", version, files, name)))
    if fault is None:
        assert found == []
    else:
        message, = found
        assert message.startswith(f"{name} {version}") and fault in message


def test_addon_xml_counts_as_content(tmp_path):
    released, built = addons(tmp_path / "released"), addons(tmp_path / "dist")
    with zipfile.ZipFile(built / "skin.lexmedia-0.2.1.zip", "w") as bundle:
        bundle.writestr("skin.lexmedia/addon.xml", '<addon id="skin.lexmedia" version="0.2.1" name="Other"/>')
        for path, data in FILES.items():
            bundle.writestr(f"skin.lexmedia/{path}", data)
    message, = faults(released, built)
    assert "skin.lexmedia/addon.xml" in message


def test_a_folder_without_the_zip_is_not_taken_for_unchanged(tmp_path):
    (tmp_path / "released").mkdir()
    with pytest.raises(ValueError, match="script.lexmedia"):
        list(faults(tmp_path / "released", addons(tmp_path / "dist")))


@pytest.mark.parametrize("files, code", [(FILES, 0), ({}, 1)])
def test_command_line_exit_code(tmp_path, files, code):
    released, built = addons(tmp_path / "released"), addons(tmp_path / "dist", files=files)
    run = subprocess.run([sys.executable, str(ROOT / "released.py"), str(released), str(built)], capture_output=True, text=True)
    assert run.returncode == code
    assert ("script.lexmedia 0.2.1" in run.stderr) == bool(code)
