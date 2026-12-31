"""The second layout of Now playing: the queue stands beside the cover."""
import re

import pytest
from kodi_walk import Walk
from test_page_header import control

FILE = "MyPlaylist.xml"
SONG = ("Player.HasMedia", "Player.HasAudio", "Integer.IsGreater(Player.Duration(secs),0)")
QUEUED = ("Integer.IsGreater(Playlist.Length(music),0)",)
MIXED = "Playlist.IsRandom(music)"


# the state of the queue in words

@pytest.mark.parametrize("facts, said", [((), ""), (QUEUED, ", $LOCALIZE[31414]"), ((*QUEUED, MIXED), ", $LOCALIZE[31415]")])
def test_the_queue_says_whether_it_is_shuffled(skin_built, facts, said):
    walk = Walk(skin_built, FILE, facts=facts)
    assert walk.variable("LM_QueueOrder") == said
    counts = [one.findtext("label") for one in control(walk.root, 7100).iter("control") if "LM_QueueCount" in (one.findtext("label") or "")]
    assert counts and set(counts) == {"$VAR[LM_QueueCount]$VAR[LM_QueueOrder]"}
