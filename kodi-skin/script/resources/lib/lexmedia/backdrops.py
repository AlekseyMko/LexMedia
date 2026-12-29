"""The home backdrop baked ahead: the picture shrunk to 48 cells, blurred, at 30 % over black, with its two fades.

The fades end in clear pixels, so the theme's background shows through and a theme needs no pictures of its own.
A dark picture has only a few levels left on the screen, so its colours carry a grain of one such level, which hides the steps between them.
"""
import io
import json

from . import continue_watching
from .profile_files import replace_contents

CELLS = 48
WIDTH, HEIGHT = 320, 126
OPACITY = 0.3
BOTTOM_FROM = 0.3
LEFT_TO = 0.6
VERSION = 2
KEPT_EVERY = 50
DITHER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))


def smoothstep(value, start, end):
    t = min(1.0, max(0.0, (value - start) / (end - start)))
    return t * t * (3 - 2 * t)


def opacity(x, y):
    """x and y from 0 to 1 over the backdrop's area."""
    return OPACITY * (1 - smoothstep(y, BOTTOM_FROM, 1)) * smoothstep(x, 0, LEFT_TO)


def dither(x, y):
    """From 0 to 1, evenly spread over each four by four pixels."""
    return (DITHER[y % 4][x % 4] + 0.5) / 16


def mask(image_module):
    """The fades, and the grain for the colours around 128: the clearer a pixel, the more its colour has to change for one level on the screen."""
    fades, grain = image_module.new("L", (WIDTH, HEIGHT)), image_module.new("L", (WIDTH, HEIGHT))
    places = [(x, y) for y in range(HEIGHT) for x in range(WIDTH)]
    alphas = [int(255 * opacity((x + 0.5) / WIDTH, (y + 0.5) / HEIGHT) + dither(x, y)) for x, y in places]
    fades.putdata(alphas)
    grain.putdata([max(0, min(255, round(128 + (dither(x, y) - 0.5) * 255 / max(1, alpha)))) for (x, y), alpha in zip(places, alphas)])
    return fades, image_module.merge("RGB", (grain, grain, grain))


def render(data, fades, grain):
    from PIL import Image, ImageChops, ImageFilter
    image = Image.open(io.BytesIO(data))
    image.draft("RGB", (CELLS * 4, CELLS * 4))
    image = image.convert("RGB")
    image = image.resize((CELLS, max(1, round(CELLS * image.height / image.width))), Image.BOX)
    for _ in range(3):
        image = image.filter(ImageFilter.BoxBlur(1))
    scale = max(WIDTH / image.width, HEIGHT / image.height)
    size = max(WIDTH, round(image.width * scale)), max(HEIGHT, round(image.height * scale))
    image = image.resize(size, Image.BICUBIC).crop((size[0] - WIDTH, 0, size[0], HEIGHT))
    image = ImageChops.add(image, grain, 1, -128)
    image.putalpha(fades)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def wanted(call, state, folders):
    """(name, picture address) of everything the home rows can focus. state and folders: as in `libraries`."""
    for kind, method in (("movie", "GetMovies"), ("tvshow", "GetTVShows")):
        for item in call(f"VideoLibrary.{method}", {"properties": ["art"]}).get(f"{kind}s", []):
            if picture := item["art"].get("fanart"):
                yield f"{kind}-{item[kind + 'id']}", picture
    for item in continue_watching.collect(call, state, folders):
        picture = item["art"].get("fanart") or item["art"].get("tvshow.fanart")
        if item["dbtype"] == "episode" and picture:
            yield f"episode-{item['dbid']}", picture


def of_albums(call_each, albums, unreadable):
    """The same for the albums of the row on home, with the cover after the fanart. Kodi gives the fanart of an album, else that of its artist."""
    asked = [{"albumid": int(album["dbid"]), "properties": ["fanart"]} for album in albums]
    for album, answer in zip(albums, call_each("AudioLibrary.GetAlbumDetails", asked)):
        given = [picture for picture in dict.fromkeys((answer.get("albumdetails", {}).get("fanart"), album["thumb"])) if picture]
        if given:
            yield (album["dbid"], *([picture for picture in given if picture not in unreadable] or given))


def file_of(name):
    """Kodi shows its own copy of a picture for a day after the file has changed, so another version has another address."""
    return f"{name}.{VERSION}.png"


def due(pictures, index, existing):
    return [(name, picture, *others) for name, picture, *others in pictures if index.get(name) != [VERSION, picture] or file_of(name) not in existing]


def unused(pictures, existing):
    """Nothing is unused while the library answers with nothing: that is a failed question, not an empty shelf."""
    names = {file_of(name) for name, *_ in pictures}
    return existing - names if names else set()


def bake(pictures, folder, read, stopped, first=tuple):
    """(how many were made, how many addresses could not be read, those of them another picture was made instead of).
    A picture is (name, address, addresses to take instead of an unreadable one). `first` gives the names to begin with."""
    index_file = folder / "index.json"

    def keep():
        replace_contents(index_file, json.dumps(index).encode())

    try:
        index = json.loads(index_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        index = {}
    folder.mkdir(parents=True, exist_ok=True)
    pictures, existing = list(pictures), {file.name for file in folder.glob("*.png")}
    gone = unused(pictures, existing)
    for name in gone:
        (folder / name).unlink(missing_ok=True)
        index.pop(name.partition(".")[0], None)
    work = due(pictures, index, existing)
    if not work:
        if gone:
            keep()
        return 0, 0, []
    try:
        from PIL import Image
    except ImportError:
        return 0, len(work), []
    places = {name: place for place, name in enumerate(first())}
    work.sort(key=lambda row: places.get(row[0], len(places)))
    (fades, grain), done, failed, replaced = mask(Image), 0, 0, []
    for name, *choices in work:
        for at, picture in enumerate(choices):
            if stopped():
                break
            try:
                (folder / file_of(name)).write_bytes(render(read(picture), fades, grain))
            except (OSError, ValueError, ImportError):
                failed += 1
                continue
            index[name] = [VERSION, picture]
            done += 1
            replaced += choices[:at]
            if done % KEPT_EVERY == 0:
                keep()
            break
    keep()
    return done, failed, replaced
