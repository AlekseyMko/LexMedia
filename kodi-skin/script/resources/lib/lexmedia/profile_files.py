"""Commit a profile change only after staging it in the same directory."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile


@contextmanager
def staged(path):
    """A new file beside `path` to write and close, for its place. It is removed when it has not been moved there."""
    path.parent.mkdir(parents=True, exist_ok=True)
    file = NamedTemporaryFile(dir=path.parent, prefix=f"{path.name}.", delete=False)
    try:
        with file:
            yield file
    finally:
        Path(file.name).unlink(missing_ok=True)


def file_contents(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def replace_contents(path, contents):
    """`contents` is bytes, or None to remove the file."""
    if contents is None:
        path.unlink(missing_ok=True)
        return
    with staged(path) as file:
        file.write(contents)
        file.close()
        Path(file.name).replace(path)
