import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin"))


@pytest.fixture(scope="session")
def skin_out(tmp_path_factory):
    from builder import assemble
    out = tmp_path_factory.mktemp("skin")
    assemble.build(out)
    return out


@pytest.fixture(scope="session")
def skin_built(skin_out):
    return skin_out / "skin.lexmedia"
