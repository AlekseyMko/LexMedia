"""Commit a profile change only after staging it in the same directory."""
from contextlib import nullcontext
from pathlib import Path
from tempfile import NamedTemporaryFile


def replace_contents(path, contents, *, verify=None, replacing=nullcontext()):
    """`contents` is bytes, pieces of bytes that are written as they come, or None to remove the file. `replacing` is held while the new file
    takes the place of the old one."""
    if contents is None:
        path.unlink(missing_ok=True)
        return True
    path.parent.mkdir(parents=True, exist_ok=True)
    file = NamedTemporaryFile(dir=path.parent, prefix=f"{path.name}.", delete=False)
    temporary = Path(file.name)
    try:
        with file:
            file.writelines([contents] if isinstance(contents, bytes) else contents)
        if verify is not None and not verify():
            return False
        with replacing:
            temporary.replace(path)
        return True
    finally:
        temporary.unlink(missing_ok=True)
