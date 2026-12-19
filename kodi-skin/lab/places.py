"""Which lab a script belongs to, told by the folder it lies in, and the ports of its homes.

JSON-RPC answers on the port, Kodi's event server listens on the next one.
"""
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
FIRST = {"skin-lab": 19190, "lab-a": 19200, "lab-b": 19210, "lab-c": 19220, "lab-d": 19230}
STEP = {"home21": 0, "home22": 2, "projector": 4}


def port(home, lab=None):
    return FIRST[lab or LAB.name] + STEP[home]
