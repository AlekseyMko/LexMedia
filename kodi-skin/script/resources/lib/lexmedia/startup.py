"""What the service does when Kodi starts and where the radio opens, without Kodi."""

FAVOURITES = ("favourites", "favorites", "избранное")
RADIO = "ActivateWindow(RadioChannels)"


def at_start(ask_profile):
    builtins = []
    if ask_profile:
        builtins.append("ActivateWindow(loginscreen)")
    return builtins


def radio_window(groups, favourites_only):
    if favourites_only:
        for group in groups:
            if group.get("label", "").strip().lower() in FAVOURITES:
                return f'ActivateWindow(RadioChannels,"{group["file"]}",return)'
    return RADIO
