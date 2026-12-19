import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kodi-skin/script/resources/lib"))

from lexmedia import artcache


def test_missing_art_only_requests_distinct_remote_images_not_already_cached():
    poster = "https://images.example/poster.jpg"
    fanart = "https://images.example/fan art.jpg"
    items = [{"art": {"poster": poster, "fanart": fanart, "thumb": "/local.png"}},
             {"art": {"poster": "image://https%3a%2f%2fimages.example%2fposter.jpg/", "fanart": fanart}}]
    assert list(artcache.missing(items, {poster})) == [fanart]


def test_library_events_are_coalesced_and_cancelled_when_disabled():
    schedule = artcache.Schedule()
    schedule.request(10)
    schedule.request(12)
    assert not schedule.ready(13, True)
    assert schedule.ready(30, True)
    assert not schedule.ready(31, True)
    schedule.request(35)
    assert not schedule.ready(50, False)
    assert not schedule.ready(60, True)


def test_precache_uses_only_kodi_loopback_and_does_not_follow_redirects(monkeypatch):
    seen = []

    class Connection:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("127.0.0.1", 8080)

        def request(self, method, path, headers):
            assert method == "GET"
            seen.append(path)

        def getresponse(self):
            from io import BytesIO
            response = BytesIO(b"image")
            response.status = 302 if len(seen) == 1 else 200
            return response

        def close(self):
            pass

    def call(method, params):
        if method == "Settings.GetSettingValue":
            return {"value": {"services.webserver": True, "services.webserverport": 8080}.get(params["setting"], False)}
        if method == "Textures.GetTextures":
            return {"textures": [{"url": "image://https%3a%2f%2fexample.org%2fcached/"}]}
        return {"movies": [{"art": {"poster": "image://https%3a%2f%2fexample.org%2fcached/",
                                    "fanart": "https://example.org/bg.jpg", "banner": "https://example.org/banner.jpg"}}]}

    monkeypatch.setattr(artcache.http.client, "HTTPConnection", Connection)
    waits = []
    assert artcache.cache(call, lambda: False, lambda: waits.append(len(seen))) == (1, 1)
    assert waits == [0, 1]
    assert len(seen) == 2
    assert seen[0].startswith("/image/image%3A%2F%2Fhttps%253A")
    assert artcache.cache(call, lambda: True, lambda: False) == (0, 0)
    assert artcache.cache(call, lambda: False, lambda: True) == (0, 0)
    assert len(seen) == 2


def test_busy_kodi_defers_art_until_idle_and_shutdown_interrupts_the_wait():
    waits = []
    busy = iter([True, True, False])
    assert not artcache.defer(lambda seconds: waits.append(seconds), lambda: next(busy))
    assert waits == [0.2, 2, 2]
    assert artcache.defer(lambda seconds: True, lambda: True)
