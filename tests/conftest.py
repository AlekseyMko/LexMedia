import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin"))


class NeedsTheBuildPython:
    """The helper is also tested on Python 3.8, the one inside Kodi 21 for Windows. A test that reaches the build tools is skipped there."""

    TOOLS = ("builder", "fontTools", "numpy", "repository")

    @classmethod
    def find_spec(cls, name, path=None, target=None):
        if name in cls.TOOLS:
            pytest.skip("the build tools need Python 3.12", allow_module_level=True)


if sys.version_info < (3, 12):
    sys.meta_path.insert(0, NeedsTheBuildPython)


@pytest.fixture(scope="session")
def skin_out(tmp_path_factory):
    from builder import assemble
    out = tmp_path_factory.mktemp("skin")
    assemble.build(out)
    return out


@pytest.fixture(scope="session")
def skin_built(skin_out):
    return skin_out / "skin.lexmedia"
