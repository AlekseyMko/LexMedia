"""What the service does when Kodi starts and where the radio and the TV channels open, without Kodi."""
from urllib.parse import unquote

FAVOURITES = ("favourites", "favorites", "избранное")
TV_CHANNELS = 10700  # Kodi's window of the TV channels, which the startup option Live TV opens


def at_start(ask_profile):
    builtins = []
    if ask_profile:
        builtins.append("ActivateWindow(loginscreen)")
    return builtins


def channel_groups(base, folders):
    """The channel groups under pvr://channels/tv/ or /radio/ from the folder names Kodi lists there, <name>@<client>; Kodi's JSON-RPC refuses pvr:// folders."""
    return [{"label": unquote(name.rpartition("@")[0] or name), "file": f"{base}{name}/"} for name in folders]


def channels_window(window, groups, favourites_only, word=""):
    """The call that opens RadioChannels or TVChannels: on the group Favourites when it is wanted and there is one. The provider names the
    group, so it is found by the English names and by `word`, Kodi's own in the chosen language; Enigma2 adds " (TV)" or " (Radio)"."""
    if favourites_only:
        names = {*FAVOURITES, word.lower()} - {""}
        for group in groups:
            if group.get("label", "").lower().partition(" (")[0].strip() in names:
                return f'ActivateWindow({window},"{group["file"]}",return)'
    return f"ActivateWindow({window})"


def leave_empty_start(startup_window, has_tv, on_tv):
    """True when Kodi started on the TV channels and still shows them without any once the PVR is ready: Home opens in their place."""
    return startup_window == TV_CHANNELS and not has_tv and on_tv
