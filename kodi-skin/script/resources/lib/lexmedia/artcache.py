"""Warm Kodi's own texture cache through its loopback image endpoint."""
import base64
import http.client
from urllib.parse import quote

from . import artwork


class Schedule:
    def __init__(self):
        self.due = None

    def request(self, now):
        self.due = now + 5

    def ready(self, now, enabled):
        if self.due is None or now < self.due:
            return False
        self.due = None
        return enabled


def missing(items, cached):
    seen = set(cached)
    for item in items:
        for picture in item.get("art", {}).values():
            url = artwork.unwrapped(picture or "")
            if url.startswith(("https://", "http://")) and url not in seen:
                seen.add(url)
                yield url


def library(call, stopped):
    for kind in ("Movies", "TVShows", "Seasons", "Episodes"):
        if stopped():
            return
        result = call(f"VideoLibrary.Get{kind}", {"properties": ["art"]})
        if not result:
            raise RuntimeError("Artwork library query failed")
        yield from result.get(kind.lower(), [])


def defer(wait, busy):
    delay = 0.2
    while not wait(delay):
        if not busy():
            return False
        delay = 2
    return True


def cache(call, stopped, defer_request):
    def setting(key):
        return call("Settings.GetSettingValue", {"setting": "services.webserver" + key}).get("value")

    if not setting("") or setting("ssl"):
        return None
    port = setting("port")
    if not isinstance(port, int):
        return None
    headers = {}
    if setting("authentication"):
        user, password = setting("username"), setting("password")
        if not user or not password:
            return None
        headers["Authorization"] = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
    textures = call("Textures.GetTextures", {"properties": ["url"]})
    if "textures" not in textures and textures.get("limits", {}).get("total") != 0:
        return None
    known = {artwork.unwrapped(item["url"]) for item in textures.get("textures", [])}
    loaded = failed = 0
    for url in missing(library(call, stopped), known):
        if defer_request() or stopped():
            break
        image = "image://" + quote(url, safe="") + "/"
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            connection.request("GET", "/image/" + quote(image, safe=""), headers=headers)
            with connection.getresponse() as response:
                if response.status in (401, 403):
                    return None
                if response.status == 200:
                    while response.read(1048576):
                        if stopped():
                            return loaded, failed
                    loaded += 1
                else:
                    failed += 1
        except (OSError, http.client.HTTPException):
            failed += 1
        finally:
            connection.close()
    return loaded, failed
