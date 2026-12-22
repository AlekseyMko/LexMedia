"""A call of the skin, as the builder writes it: NotifyAll(script.lexmedia,<command>|<value>|...)."""
from .text import without_prefix

SENDER = "script.lexmedia"
PREFIX = "Other."  # Kodi puts it before the name of every NotifyAll


def bare(value):
    """$ESCINFO leaves its quotes around a value that stands inside a longer one."""
    return value[1:-1] if len(value) > 1 and value[0] == value[-1] == '"' else value


def arguments(sender, method):
    """[command, value, ...], or None when the message is for somebody else."""
    if sender != SENDER or not method.startswith(PREFIX):
        return None
    return [bare(part) for part in without_prefix(method, PREFIX).split("|")]
