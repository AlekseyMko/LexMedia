"""A library that answers as Kodi 21.3 does: only the fields asked for, an empty result for a missing item, Latin letters alone without case.

Kodi joins songs with their artists. So a song without one is counted but not returned when its artist is asked, and it has no details."""
import json
import re
import string

from lexmedia.category_paths import file_folder, file_name, first_file

NOCASE = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)
JOINED = {"artist", "artistid"}
CHANGES = ("librarylastupdated", "librarylastcleaned", "artistlinksupdated", "songslastadded", "albumsmodified", "artistsmodified")
SCOPE = (("/media/music/",), ())


def song(songid, title, artist="Nobody", album="", file="", number=None, albumid=None):
    return {"songid": songid, "title": title, "artist": [artist], "artistid": [number or songid], "album": album, "albumid": albumid or songid,
            "file": file or f"/media/music/{songid:06}.mp3", "thumbnail": ""}


def shown(area, kind):
    """The names of a kind on screen."""
    return [area.props[f"r.{row}.name"] for row in range(area.module.search.ROWS) if area.props.get(f"r.{row}.kind") == kind]


def natural(name):
    """Kodi's order of names: numbers by their value, letters without case."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part) for part in re.split(r"(\d+)", name.casefold()) if part]


def like(value, text):
    """SQLite's LIKE; Kodi leaves the % and _ of a text as they are."""
    if not set("%_") & set(value):
        return value in text
    return re.search("".join({"%": ".*", "_": "."}.get(letter, re.escape(letter)) for letter in value), text, re.DOTALL) is not None


def holds(rule, title):
    """Whether Kodi lets a film or a show through that has a folder, tags and genres."""
    return not rule or FakeKodi().lets_through(rule, {"file": f"{title['path']}film.mkv", "tag": title["tags"], "genre": title.get("genres", [])}, "movies")


def settings_of_the_skin(strings, names=None):
    """The answer to Settings.GetSkinSettings. names: those that Kodi had as it loaded the skin, without them all."""
    said = {name: strings.get(name, "") for name in (strings if names is None else sorted(names))}
    return json.dumps({"id": 1, "result": {"skin": "skin.lexmedia", "settings": [{"id": name, "type": "boolean" if value is True else "string", "value": value} for name, value in said.items()]}})


def libraries_are(monkeypatch, module, folders=None, state=None, hidden=()):
    """What a module of the helper that has library_list reads of the files of the profile. hidden: switches of the settings, for a list without own libraries."""
    monkeypatch.setattr(module.library_list, "now", lambda: (state or module.library_list.libraries.from_settings("", hidden), dict(folders or {})))


class FakeKodi:
    """Songs: songid, file, title, artist, artistid, album, albumid, thumbnail, dateadded, cover (their album's picture). `credited` are artists
    of an album without a song of their own: (artistid, name, albumid). `role` is what the library calls the first role; Jellyfin for Kodi 2.2.0
    leaves it as "Composer". `composed` are songs with a composer: (songid, artistid, name). Kodi links a song without an artist tag to artist 1,
    "[Missing Tag]", and gives that name only with the artists, not with the song."""

    def __init__(self, movies=(), shows=(), episodes=(), stations=(), songs=(), credited=(), sources=("/media/music/",), role="Artist", artist_pictures=None, composed=(), music_videos=()):
        self.video = {"Movie": movies, "TVShow": shows, "Episode": episodes}
        self.stations, self.songs, self.credited, self.sources, self.music_videos = stations, songs, credited, sources, music_videos
        self.changes = dict.fromkeys([*CHANGES, "songsmodified"], "2026-01-01 10:00:00")
        self.asked = []
        self.role, self.artist_pictures, self.composed = role, artist_pictures or {}, composed

    def artists(self):
        found = {number: name for song in self.songs for number, name in zip(song.get("artistid", []), song["artist"])}
        found.update({number: name for number, name, _ in self.credited})
        found.update({number: name for _, number, name in self.composed})
        if 1 in found and not found[1]:
            found[1] = "[Missing Tag]"
        return [{"artistid": number, "artist": name, "label": name, "thumbnail": self.artist_pictures.get(number, "")} for number, name in sorted(found.items())]

    def albums(self):
        found = {}
        for song in self.songs:
            if song.get("album"):
                found.setdefault(song["albumid"], {"albumid": song["albumid"], "title": song["album"], "artist": song["artist"], "displayartist": ", ".join(song["artist"]),
                                                   "artistid": song.get("artistid", []), "label": song["album"], "thumbnail": song.get("cover", ""), "dateadded": ""})
                found[song["albumid"]]["dateadded"] = max(found[song["albumid"]]["dateadded"], song.get("dateadded", ""))
        return [found[number] for number in sorted(found)]

    def genres(self):
        found = {number: name for song in self.songs for number, name in zip(song.get("genreid", []), song.get("genre", []))}
        return [{"genreid": number, "label": name} for number, name in sorted(found.items())]

    def songs_of(self, field, number):
        albums = {albumid for artistid, _, albumid in self.credited if field == "artistid" and artistid == number}
        return [song for song in self.songs if number in (song.get(field) if field in ("artistid", "genreid") else [song.get(field)]) or song.get("albumid") in albums]

    def is_begun(self, show):
        """Some of its episodes are watched and some are not, or one was left half way."""
        episodes = [one for one in self.video["Episode"] if one["tvshowid"] == show["tvshowid"]]
        return len({bool(one.get("playcount")) for one in episodes}) == 2 or any(one.get("resume", {}).get("position") for one in episodes)

    def lets_through(self, rule, item, kind):
        for how, every in (("and", all), ("or", any)):
            if how in rule:
                return every(self.lets_through(part, item, kind) for part in rule[how])
        field, values = rule["field"], rule["value"] if isinstance(rule["value"], list) else [rule["value"]]
        if field == "inprogress":
            return bool(item.get("resume", {}).get("position"))
        if field == "role":
            return rule["operator"] == "is" and values == [self.role] and any(item["artistid"] in song.get("artistid", []) for song in self.songs)
        if field == "path" and kind in ("movies", "tvshows", "episodes", "musicvideos"):
            texts = [file_folder(first_file(item["file"]))]
        elif field == "filename" and kind == "movies":
            texts = [file_name(item["file"])]
        elif field == "actor":
            texts = [one["name"] for one in item.get("cast", [])]
        elif field in ("path", "filename"):
            songs = [item] if kind == "songs" else self.songs_of(f"{kind[:-1]}id", item[f"{kind[:-1]}id"])
            if kind == "artists":
                songs = songs + [song for song in self.songs if (song["songid"], item["artistid"], item["artist"]) in self.composed]
            texts = [song["file"].rpartition("/")[2] if field == "filename" else song["file"].rpartition("/")[0] + "/" for song in songs]
        else:
            text = item["title" if kind == "albums" else field]
            texts = text if isinstance(text, list) else [text]
        if rule["operator"] == "between":
            return any(values[0] <= text <= values[1] for text in texts)
        compare = {"contains": lambda value, text: like(value.translate(NOCASE), text.translate(NOCASE)), "startswith": lambda value, text: like(value.translate(NOCASE) + "%", text.translate(NOCASE)) if set("%_") & set(value) else text.translate(NOCASE).startswith(value.translate(NOCASE)),
                   **dict.fromkeys(("is", "isnot"), lambda value, text: text.translate(NOCASE) == value.translate(NOCASE)), "lessthan": lambda value, text: text < value, "greaterthan": lambda value, text: text > value}[rule["operator"]]
        return any(compare(value, text) for value in values for text in texts) is not (rule["operator"] == "isnot")

    def listed(self, kind, items, params):
        rule = params.get("filter") or {}
        for field in ("artistid", "albumid", "genreid"):
            if field in rule:
                items, rule = self.songs_of(field, rule[field]), {}
        of_show = [field for field in ("tvshowid", "season") if kind == "episodes" and field in params]
        found = [item for item in items if all(item[field] == params[field] for field in of_show) and (not rule or self.lets_through(rule, item, kind))]
        sort =params.get("sort")
        if sort:
            field = {"artist": "label", "album": "label"}.get(sort["method"], sort["method"])
            number = {"artists": "artistid", "albums": "albumid", "songs": "songid"}[kind]
            found.sort(key=lambda item: (natural(item.get(field, "")), item[number]), reverse=sort["order"] == "descending")
        limits = params.get("limits", {})
        start, end = limits.get("start", 0), min(limits.get("end", len(found)), len(found))
        joined = kind == "songs" and JOINED & set(params.get("properties", ()))
        return {kind: [self.answered(item, params, kind) for item in found[start:end] if item.get("artist") or not joined], "limits": {"start": start, "end": end, "total": len(found)}}

    @staticmethod
    def answered(item, params, kind):
        """The number of the item itself comes unasked, that of its show only with the fields."""
        kept = {"label", f"{kind[:-1]}id", *params.get("properties", ()), *(["artist"] if kind == "artists" else [])}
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
        if method == "Settings.GetSkinSettings":
            return {"settings": []}
        if method == "Player.Open":
            return "OK"
        if method == "AudioLibrary.GetGenres":
            return {"genres": self.genres()}
        if method == "AudioLibrary.GetRoles":
            return {"roles": [{"roleid": 1, "label": self.role}, *([{"roleid": 2, "label": "Composer"}] if self.composed else [])]}
        if method == "PVR.GetChannels":
            return {"channels": [self.answered(item, params, "channels") for item in self.stations]}
        if method == "VideoLibrary.GetInProgressTVShows":
            return {"tvshows": [self.answered(show, params, "tvshows") for show in self.video["TVShow"] if self.is_begun(show)]}
        if method == "VideoLibrary.GetMovieSetDetails":
            films = [one for one in self.video["Movie"] if one.get("setid") == params["setid"]]
            return {"setdetails": {"setid": params["setid"], "title": films[0]["set"], "movies": [self.answered(one, params.get("movies", {}), "movies") for one in films]}} if films else {}
        if method == "VideoLibrary.GetSeasons":
            episodes = self.listed("episodes", self.video["Episode"], {"tvshowid": params["tvshowid"], "properties": ["season", "playcount"]})["episodes"]
            return {"seasons": [{"seasonid": params["tvshowid"] * 100 + season, "season": season, "title": "", "episode": len(of_season), "watchedepisodes": sum(map(bool, of_season))}
                                for season in sorted({one["season"] for one in episodes}) for of_season in [[one.get("playcount") for one in episodes if one["season"] == season]]]}
        kinds = {"Artist": self.artists, "Album": self.albums, "Song": lambda: self.songs} if area == "AudioLibrary" else {}
        if name.endswith("Details"):
            kind = name[3:-7]
            items = kinds[kind]() if kind in kinds else self.video[kind]
            field = f"{kind.lower()}id"
            found = [item for item in items if item[field] == params[field] and (kind != "Song" or item.get("artist"))]
            return {f"{kind.lower()}details": self.answered(found[0], params, f"{kind.lower()}s")} if found else {}
        kind = name[3:-1]
        if kind == "MusicVideo":
            return self.listed("musicvideos", list(self.music_videos), params)
        return self.listed(f"{kind.lower()}s", kinds[kind]() if kind in kinds else list(self.video[kind]), params)

    def call_each(self, method, many):
        return [self.call(method, params) for params in many]
