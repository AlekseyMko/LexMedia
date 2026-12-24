"""A call of the skin, as the builder writes it: NotifyAll(script.lexmedia,<command>|<value>|...), with BETWEEN_FILLED for | when Kodi fills in a value."""
from .text import without_prefix

SENDER = "script.lexmedia"
BETWEEN_FILLED = "\ufdd0"  # Unicode never gives this code to a character, so no name holds it
PREFIX = "Other."  # Kodi puts it before the name of every NotifyAll


def bare(value):
    """$ESCINFO leaves its quotes around a value that stands inside a longer one."""
    return value[1:-1] if len(value) > 1 and value[0] == value[-1] == '"' else value


def arguments(sender, method):
    """[command, value, ...], or None when the message is for somebody else."""
    if sender != SENDER or not method.startswith(PREFIX):
        return None
    message = without_prefix(method, PREFIX)
    return [bare(part) for part in message.split(BETWEEN_FILLED if BETWEEN_FILLED in message else "|")]
