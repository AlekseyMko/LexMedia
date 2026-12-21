"""Rows of the player's side panel and what a chosen row does."""
from . import languages, music, playback, titles
from .translations import HELPER

KINDS = ("settings", "sleep", "queue")
BACK_KINDS = ("speed", "sleep", "queue")
EXTEND_MINUTES = 15
SPEEDS = (0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5)
TEXT = HELPER["panel"]["TEXT"]
SLEEP_END_TEXT = HELPER["panel"]["SLEEP_END_TEXT"]
CHANNELS = {6: "5.1", 8: "7.1"}
CODECS = {"dtshd_ma": "DTS-HD MA", "dtshd_hra": "DTS-HD HRA", "ac3": "AC3", "eac3": "E-AC3", "dca": "DTS", "truehd": "TrueHD", "aac": "AAC",
          "mp3": "MP3", "flac": "FLAC", "opus": "Opus", "vorbis": "Vorbis", "pcm": "PCM"}


def row(label, detail, choice, chosen=False):
    return {"label": label, "detail": detail, "choice": choice, "chosen": chosen}


def details(parts):
    return " · ".join(part for part in parts if part)


def texts(language):
    say = languages.said(TEXT, language)
    say["sleep_video"], say["pause_at_end"] = SLEEP_END_TEXT.get(language, SLEEP_END_TEXT["en"])
    return say


def channel_name(count, say):
    return {1: say["mono"], 2: say["stereo"], **CHANNELS}.get(count, str(count or ""))


def codec_name(codec):
    return CODECS.get(codec) or CODECS.get(codec.split("_")[0], codec.upper())


def left_text(minutes, language, say):
    return say["left"].format(music.texts(language)["minutes"].format(minutes))


def settings_rows(tempo, say, tempo_enabled=True, info_on=False, autoplay_on=False, queue_on=False, sleep_detail=""):
    speed = say["normal"] if abs(tempo - 1) < 0.01 else f"{tempo:g}x"
    return ([row(say["queue"], "", "page:queue")] if queue_on else []) + ([row(say["speed"], speed, "speed")] if tempo_enabled else []) + [
            row(say["sleep"], sleep_detail, "sleep"),
            row(say["picture"], "", "window:osdvideosettings"),
            row(say["autoplay"], "", "toggle:autoplay", autoplay_on),
            row(say["show_info"], "", "toggle:info", info_on),
            row(say["info"], "", "window:playerprocessinfo")]


def speed_rows(tempo, say):
    return [row(say["normal"] if speed == 1 else f"{speed:g}x", "", f"speed:{speed}", abs(speed - tempo) < 0.01) for speed in SPEEDS]


def queue_rows(items, position, say, language="en"):
    out = []
    for number, item in enumerate(items):
        if item.get("type") == "episode" and item.get("showtitle"):
            second = details([item["showtitle"], titles.episode_code(item.get("season", 0), item.get("episode", 0), language)])
        else:
            second = str(item.get("year") or "")
        out.append(row(item.get("title") or item.get("label", ""), second, f"goto:{number}", number == position))
    return out


def sleep_rows(minutes, language, left=None, at_end=False, running_minutes=None):
    said = music.texts(language)
    say = texts(language)
    banner = []
    if at_end:
        banner = [row(say["timer_active"], say["pause_at_end"], ""), row(say["cancel"], "", "sleep:0")]
    elif left:
        amount = said["minutes"].format
        banner = [row(say["timer_active"], say["pause_in"].format(amount(left)), ""),
                  row(say["extend"].format(amount(EXTEND_MINUTES)), "", "sleep:extend"),
                  row(say["cancel"], "", "sleep:0")]
    choices = playback.sleep_choices(minutes)
    if running_minutes and not at_end:
        choices = sorted({*choices, running_minutes})
    return banner + [row(said["off"], "", "sleep:0"), row(say["sleep_video"], "", "sleep:video", at_end),
            *(row(music.counted(each, said, "sleep"), "", f"sleep:{each}", not at_end and each == (running_minutes or minutes)) for each in choices)]


def tempo_steps(current, target):
    return round((target - current) * 10)


def command(choice):
    """("rpc", method, params) | ("window", name) | ("page", kind) | ("speed", value) | ("toggle", name) | None"""
    kind, _, value = choice.partition(":")
    if kind == "toggle" and value in ("info", "autoplay"):
        return "toggle", value
    if kind == "window" and value:
        return "window", value
    if choice in ("speed", "sleep"):
        return "page", choice
    if kind == "page" and value in KINDS:
        return "page", value
    if kind == "goto" and value.isdigit():
        return "rpc", "Player.GoTo", {"to": int(value)}
    if choice == "sleep:extend":
        return ("sleep_extend",)
    if choice == "sleep:video":
        return ("sleep_video",)
    if kind == "sleep" and value.isdigit():
        return "sleep", int(value)
    if kind == "speed":
        return "speed", float(value)
    return None
