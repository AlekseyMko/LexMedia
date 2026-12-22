"""A library that answers as Kodi 21.3 does: only the fields asked for, an empty result for a missing item, Latin letters alone without case.

Kodi joins songs with their artists. So a song without one is counted but not returned when its artist is asked, and it has no details."""
import re
import string

NOCASE = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)
JOINED = {"artist", "artistid"}
CHANGES = ("librarylastupdated", "librarylastcleaned", "artistlinksupdated", "songslastadded", "albumsmodified", "artistsmodified")
ALWAYS = {"label", "movieid", "tvshowid", "episodeid", "channelid", "songid"}
SCOPE = (("/media/music/",), ())


def song(songid, title, artist="Nobody", album="", file="", number=None, albumid=None):
    return {"songid": songid, "title": title, "artist": [artist], "artistid": [number or songid], "album": album, "albumid": albumid or songid,
            "file": file or f"/media/music/{songid:06}.mp3", "thumbnail": ""}


def shown(area, kind):
    """The names of a kind on screen."""
    return [area.props[f"r.{row}.name"] for row in range(area.module.search.ROWS) if area.props.get(f"r.{row}.kind") == kind]


def like(value, text):
    """SQLite's LIKE; Kodi leaves the % and _ of a text as they are."""
    if not set("%_") & set(value):
        return value in text
    return re.search("".join({"%": ".*", "_": "."}.get(letter, re.escape(letter)) for letter in value), text, re.DOTALL) is not None


class FakeKodi:
    """Songs: songid, file, title, artist, artistid, album, albumid, thumbnail. `credited` are artists of an album without a song of their
    own: (artistid, name, albumid)."""

    def __init__(self, movies=(), shows=(), episodes=(), stations=(), songs=(), credited=(), sources=("/media/music/",)):
        self.video = {"Movie": movies, "TVShow": shows, "Episode": episodes}
        self.stations, self.songs, self.credited, self.sources = stations, songs, credited, sources
        self.changes = dict.fromkeys([*CHANGES, "songsmodified"], "2026-01-01 10:00:00")
        self.asked = []

    def artists(self):
        found = {number: name for song in self.songs for number, name in zip(song.get("artistid", []), song["artist"])}
        found.update({number: name for number, name, _ in self.credited})
        return [{"artistid": number, "artist": name, "label": name, "thumbnail": ""} for number, name in sorted(found.items())]

    def albums(self):
        found = {}
        for song in self.songs:
            if song.get("album"):
                found.setdefault(song["albumid"], {"albumid": song["albumid"], "title": song["album"], "artist": song["artist"], "displayartist": ", ".join(song["artist"]),
                                                   "label": song["album"], "thumbnail": song.get("cover", "")})
        return [found[number] for number in sorted(found)]

    def songs_of(self, field, number):
        albums = {albumid for artistid, _, albumid in self.credited if field == "artistid" and artistid == number}
        return [song for song in self.songs if number in (song.get(field) if field == "artistid" else [song.get(field)]) or song.get("albumid") in albums]

    def lets_through(self, rule, item, kind):
        for how, every in (("and", all), ("or", any)):
            if how in rule:
                return every(self.lets_through(part, item, kind) for part in rule[how])
        field, value = rule["field"], rule["value"]
        if field in ("path", "filename"):
            songs = [item] if kind == "songs" else self.songs_of(f"{kind[:-1]}id", item[f"{kind[:-1]}id"])
            texts = [song["file"].rpartition("/")[2] if field == "filename" else song["file"].rpartition("/")[0] + "/" for song in songs]
        else:
            text = item["title" if kind == "albums" else field]
            texts = text if isinstance(text, list) else [text]
        compare = {"contains": lambda text: like(value.translate(NOCASE), text.translate(NOCASE)), "startswith": lambda text: text.startswith(value),
                   "lessthan": lambda text: text < value, "greaterthan": lambda text: text > value}[rule["operator"]]
        return any(compare(text) for text in texts)

    def listed(self, kind, items, params):
        rule = params.get("filter") or {}
        for field in ("artistid", "albumid"):
            if field in rule:
                items, rule = self.songs_of(field, rule[field]), {}
        found = [item for item in items if not rule or self.lets_through(rule, item, kind)]
        limits = params.get("limits", {})
        start, end = limits.get("start", 0), min(limits.get("end", len(found)), len(found))
        joined = kind == "songs" and JOINED & set(params.get("properties", ()))
        return {kind: [self.answered(item, params, kind) for item in found[start:end] if item.get("artist") or not joined], "limits": {"start": start, "end": end, "total": len(found)}}

    @staticmethod
    def answered(item, params, kind=""):
        kept = {*ALWAYS, *params.get("properties", ()), *{"artists": ("artistid", "artist"), "albums": ("albumid",)}.get(kind, ())}
        return {name: value for name, value in item.items() if name in kept}

    def call(self, method, params):
        self.asked.append((method, params))
        area, _, name = method.partition(".")
        if method == "Files.GetSources":
            return {"sources": [{"file": source} for source in self.sources]}
        if method == "AudioLibrary.GetProperties":
            return {name: self.changes[name] for name in params["properties"]}
        if method == "Settings.GetSettingValue":
            return {"value": False}
        if method == "Player.Open":
            return "OK"
        if method == "PVR.GetChannels":
            return {"channels": [self.answered(item, params) for item in self.stations]}
        kinds = {"Artist": self.artists, "Album": self.albums, "Song": lambda: self.songs} if area == "AudioLibrary" else {}
        if name.endswith("Details"):
            kind = name[3:-7]
            items = kinds[kind]() if kind in kinds else self.video[kind]
            field = f"{kind.lower()}id"
            found = [item for item in items if item[field] == params[field] and (kind != "Song" or item.get("artist"))]
            return {f"{kind.lower()}details": self.answered(found[0], params, f"{kind.lower()}s")} if found else {}
        kind = name[3:-1]
        return self.listed(f"{kind.lower()}s", kinds[kind]() if kind in kinds else list(self.video[kind]), params)

    def call_each(self, method, many):
        return [self.call(method, params) for params in many]
