def without_prefix(text, prefix):
    """Kodi 21 for Windows embeds Python 3.8, which has no str.removeprefix."""
    return text[len(prefix):] if text.startswith(prefix) else text


def quoted(text):
    """One value of a builtin. Kodi reads \\" as a quote inside the value, so a folder such as C:\\Music\\ would swallow the values after it."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
