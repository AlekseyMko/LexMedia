"""The home backdrop baked ahead: the picture shrunk to 48 cells, blurred, at 30 % over black, with its two fades.

The fades end in clear pixels, so the theme's background shows through and a theme needs no pictures of its own.
"""
import io
import json

from . import continue_watching

CELLS = 48
WIDTH, HEIGHT = 320, 126
OPACITY = 0.3
BOTTOM_FROM = 0.3
LEFT_TO = 0.6
VERSION = 1


def smoothstep(value, start, end):
    t = min(1.0, max(0.0, (value - start) / (end - start)))
    return t * t * (3 - 2 * t)


def opacity(x, y):
    """x and y from 0 to 1 over the backdrop's area."""
    return OPACITY * (1 - smoothstep(y, BOTTOM_FROM, 1)) * smoothstep(x, 0, LEFT_TO)


def dither(x, y):
    return ((x * 7 + y * 13) ^ (x * 3 + y * 5)) % 8 / 8


def mask(image_module):
    out = image_module.new("L", (WIDTH, HEIGHT))
    out.putdata([int(255 * opacity((x + 0.5) / WIDTH, (y + 0.5) / HEIGHT) + dither(x, y)) for y in range(HEIGHT) for x in range(WIDTH)])
    return out


def render(data, alpha):
    from PIL import Image, ImageFilter
    image = Image.open(io.BytesIO(data))
    image.draft("RGB", (CELLS * 4, CELLS * 4))
    image = image.convert("RGB")
    image = image.resize((CELLS, max(1, round(CELLS * image.height / image.width))), Image.BOX)
    for _ in range(3):
        image = image.filter(ImageFilter.BoxBlur(1))
    scale = max(WIDTH / image.width, HEIGHT / image.height)
    size = max(WIDTH, round(image.width * scale)), max(HEIGHT, round(image.height * scale))
    image = image.resize(size, Image.BICUBIC).crop((size[0] - WIDTH, 0, size[0], HEIGHT))
    image.putalpha(alpha)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def wanted(call):
    """(name, picture address) of everything the home rows can focus."""
    for kind, method in (("movie", "GetMovies"), ("tvshow", "GetTVShows")):
        for item in call(f"VideoLibrary.{method}", {"properties": ["art"]}).get(f"{kind}s", []):
            if picture := item["art"].get("fanart"):
                yield f"{kind}-{item[kind + 'id']}", picture
    for item in continue_watching.collect(call):
        picture = item["art"].get("fanart") or item["art"].get("tvshow.fanart")
        if item["dbtype"] == "episode" and picture:
            yield f"episode-{item['dbid']}", picture


def due(pictures, index, existing):
    return [(name, picture) for name, picture in pictures if index.get(name) != [VERSION, picture] or f"{name}.png" not in existing]


def unused(pictures, existing):
    """Nothing is unused while the library answers with nothing: that is a failed question, not an empty shelf."""
    names = {f"{name}.png" for name, _ in pictures}
    return existing - names if names else set()


def bake(call, folder, read, stopped):
    index_file = folder / "index.json"
    try:
        index = json.loads(index_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        index = {}
    folder.mkdir(parents=True, exist_ok=True)
    pictures, existing = list(wanted(call)), {file.name for file in folder.glob("*.png")}
    gone = unused(pictures, existing)
    for name in gone:
        (folder / name).unlink(missing_ok=True)
        index.pop(name.removesuffix(".png"), None)
    work = due(pictures, index, existing)
    if not work:
        if gone:
            index_file.write_text(json.dumps(index), encoding="utf-8")
        return 0, 0
    try:
        from PIL import Image
    except ImportError:
        return 0, len(work)
    alpha, done, failed = mask(Image), 0, 0
    for name, picture in work:
        if stopped():
            break
        try:
            (folder / f"{name}.png").write_bytes(render(read(picture), alpha))
        except (OSError, ValueError, ImportError):
            failed += 1
            continue
        index[name] = [VERSION, picture]
        done += 1
    index_file.write_text(json.dumps(index), encoding="utf-8")
    return done, failed
