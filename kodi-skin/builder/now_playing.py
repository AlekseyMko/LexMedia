"""The two layouts of the screen Now playing: the queue comes up from below, or it stands beside the cover. src/areas/music/includes.xml draws both from what stands here."""
from dataclasses import dataclass
from typing import NamedTuple


class Spot(NamedTuple):
    """Where something stands, in dp, and how wide it is."""
    left: float
    top: float
    wide: float


def ways(*steps):
    """((the condition as it is written, way), ...) of steps that are a way or (condition, way)."""
    return tuple(("", step) if isinstance(step, str) else (f' condition="{step[0]}"', step[1]) for step in steps)


@dataclass(frozen=True)
class Press:
    """A round button."""
    id: int
    spot: Spot
    icon: str
    clicks: tuple  # ((action, when), ...)
    down: tuple
    left: tuple = ways("noop")
    right: tuple = ways("noop")
    up: tuple = ways("701")
    shown: str = "true"
    enabled: str = "true"
    lit: str = "false"
    focus: tuple = ()
    back: tuple = ()
    radio_shift: float = 0
    filled: bool = False  # without the focus too. Such a button hides by itself, not with its group, in which Kodi would leave it the focus
    faces: tuple = ()  # ((icon, when), ...) in place of the one icon
    dead: str = "false"  # drawn as disabled, but it keeps the focus

    @property
    def glyph(self):
        return {44: 20, 46: 22, 56: 28}[self.spot.wide]

    @property
    def pictures(self):
        """((icon, colour, when), ...)"""
        if not self.filled:
            return (self.icon, f"$VAR[LM_MusicInk_{self.id}]", self.enabled), (self.icon, "lm_textFaint", f"![{self.enabled}]")
        focused, alive = f"Control.HasFocus({self.id})", f"[{self.enabled}] + ![{self.dead}]"
        looks = ("$VAR[LM_FocusInk]", focused), ("lm_text", f"!{focused} + {alive}"), ("lm_textFaint", f"!{focused} + ![{alive}]")
        return tuple((icon, colour, f"[{self.shown}] + {when} + {look}") for icon, when in self.faces or ((self.icon, "true"),) for colour, look in looks)


@dataclass(frozen=True)
class Rows:
    """The list of the queue. widths: ((of the box of a row, of its texts, when), ...); buttons: where in a row its round buttons begin."""
    spot: Spot
    edge: float  # the list ends there
    widths: tuple
    buttons: float
    edits: str  # when the round buttons are there, "" for always
    boxed: bool  # a row has its box without the focus too
    opens: bool  # the focus in the queue brings it up from below
    up: str
    left: tuple
    right: tuple
    back: tuple
    lit: str = "Control.HasFocus(50)"
    enabled: tuple = ()  # Kodi puts ".." into an empty list, which could have the focus then


class Lyrics(NamedTuple):
    spot: Spot
    high: float
    align: str
    bar: float  # left of the scroll bar
    right: str


@dataclass(frozen=True)
class NowPlaying:
    name: str
    cover: Spot
    bars: tuple  # the places of the moving bars before the source, one or none
    source: Spot
    title: Spot
    title_font: str
    artist: Spot
    seek: Spot
    times_in: float  # from both ends of the seek bar
    times_top: float
    presses: tuple
    play: Spot
    play_down: tuple
    lyrics: Lyrics
    rows: Rows
    play_focus: tuple = ()
    head: tuple = ()  # the buttons above the queue


RADIO, SONGS = "$EXP[lm_bar_radio]", "Integer.IsGreater(Container(50).NumItems,0)"
FROM_THE_SCREEN = "String.IsEmpty(Window(home).Property(lm.np.queue))"  # else the queue was opened from the player bar
OUT = (f"!{FROM_THE_SCREEN}", "Action(PreviousMenu)"), (f"!{FROM_THE_SCREEN}", "SetFocus($VAR[LM_QueueFrom])")
QUEUE_BACK = (FROM_THE_SCREEN, "708"), *OUT
WAITING_SONG = "SetFocus(50,$INFO[Window(home).Property(lm.queue.at)],absolute)"
LYRICS_SHOWN = "!String.IsEmpty(Window(home).Property(lm.lyrics))"
LYRICS_COME = "SetProperty(lm.lyrics,1,home)", "String.IsEmpty(Window(home).Property(lm.lyrics)) + !String.IsEmpty(MusicPlayer.Lyrics)"
LYRICS_GO = "ClearProperty(lm.lyrics,home)", LYRICS_SHOWN


def transport(spots, down, right, with_shuffle=()):
    """Shuffle, Previous, Next and Repeat. spots and down: in this order; right: of Repeat; with_shuffle: what else that one does."""
    def step(end):
        return f"PVR.IsPlayingRadio | ![$EXP[{end}] | $EXP[lm_idle_radio]]"

    def plays(action, idle):
        return (action, "Player.HasAudio"), (f"LexMedia({idle})", "$EXP[lm_idle]")
    return (Press(702, spots[0], "lexmedia/icons/Shuffle.png", (("LexMedia(music_shuffle)", "true"), *with_shuffle), down[0], right=ways("703"), shown=f"!{RADIO}", lit="Playlist.IsRandom(music)"),
            Press(703, spots[1], "lexmedia/icons/SkipPrevious.png", plays("PlayerControl(Previous)", "music_resume,-1"), down[1], ways("702"), ways("704"), enabled=step("lm_queue_first")),
            Press(705, spots[2], "lexmedia/icons/SkipNext.png", plays("PlayerControl(Next)", "music_resume,1"), down[2], ways("704"), ways("706"), enabled=step("lm_queue_last")),
            Press(706, spots[3], "$VAR[LM_RepeatIcon]", plays("PlayerControl(Repeat)", "music_repeat"), down[3], ways("705"), right, shown=f"!{RADIO}", lit="Playlist.IsRepeat(music) | Playlist.IsRepeatOne(music)"))


HERE, WAITS = f"!$EXP[lm_queue_waits] + {SONGS}", f"$EXP[lm_queue_waits] + {SONGS}"
TO_QUEUE, ALONE = ways((WAITS, WAITING_SONG), (HERE, "50"), (f"!{SONGS}", "911")), (f"{RADIO} | $EXP[lm_idle]", "708")
BELOW = NowPlaying(
    name="below", cover=Spot(106.6667, 162, 396.6667), bars=(Spot(602, 202.3, 18),), source=Spot(628, 199.3, 534), title=Spot(602, 243.3, 622), title_font="lm_music_title",
    artist=Spot(602, 283.3, 622), seek=Spot(604, 339.3, 618), times_in=6, times_top=27.7, play=Spot(877.3, 407.3, 72), play_down=ways("708"),
    presses=(*transport((Spot(759.3, 420.7, 46), Spot(813.3, 415.3, 56), Spot(957.3, 415.3, 56), Spot(1021.3, 420.7, 46)), (ways("707"), ways(ALONE, "707"), ways(ALONE, "708"), ways("708")), ways("noop")),
             Press(707, Spot(859.3, 487.3, 46), "lexmedia/icons/Lyrics.png", (LYRICS_COME, ("SetFocus(7061)", LYRICS_COME[1]), LYRICS_GO), TO_QUEUE, right=ways("708"), up=ways("704"), shown=f"!{RADIO}",
                   lit=LYRICS_SHOWN, back=ways((LYRICS_SHOWN, "704"))),
             Press(708, Spot(921.3, 487.3, 46), "lexmedia/icons/QueueMusic.png", (("SetFocus(50)", HERE), (WAITING_SONG, WAITS), ("SetFocus(911)", f"!{SONGS}")), TO_QUEUE, ways("707"), up=ways("704"),
                   focus=("ClearProperty(lm.np.queue,home)", "ClearProperty(lm.queue.open,home)"), radio_shift=-31)),
    lyrics=Lyrics(Spot(16, 32, 466), 580, "center", 486, "704"),
    rows=Rows(Spot(106.6667, 84, 1066.6667), 660, ((878, 700, ""),), 890, edits="", boxed=True, opens=True, up="911", left=ways("noop"), right=ways((SONGS, "813"), "noop"), back=ways(*QUEUE_BACK)))

LISTED, EDITS = "$EXP[lm_queue_listed]", "$EXP[lm_queue_edits]"
LET_GO = "ClearProperty(lm.queue.followed,home)"  # the list goes to the song again, see area_music.follow_song
KNOWN = "Integer.IsGreater(Playlist.Position(music),0)"
PLAYS = f"{LISTED} + !$EXP[lm_queue_waits] + {KNOWN}"
# Kodi counts the playing song from 1 and the rows from 0.
TO_SONG = ways((f"{LISTED} + $EXP[lm_queue_waits]", WAITING_SONG), (PLAYS, "SetFocus(50,$INFO[Playlist.Position(music)],absolute)"),
               (f"{PLAYS} + !String.IsEqual(Playlist.Position(music),Playlist.Length(music))", "Control.Move(50,-1)"),
               (f"{LISTED} + !$EXP[lm_queue_waits] + !{KNOWN}", "50"), (f"!{LISTED}", "707"))
TO_PLAY = ways(LET_GO, "ClearProperty(lm.np.queue,home)", "704")


def step_back(control):
    """Ends the editing first and leaves the focus to this control."""
    return ways((EDITS, f"SetFocus({control})"), (EDITS, "ClearProperty(lm.queue.edits,home)"), *((f"!{EDITS} + {when}", way) for when, way in ((FROM_THE_SCREEN, LET_GO), (FROM_THE_SCREEN, "SetFocus(704)"), *OUT)))


STEPS_BACK = (9990, step_back(50)), (9992, step_back(914))  # from the rows and from the buttons above them


def above_the_queue(number, middle, icon, clicks, **more):
    return Press(number, Spot(middle - 22, 64, 44), icon, clicks, **{"down": ways("50"), **more}, up=ways(("$EXP[lm_idle]", "718"), "709"), back=ways("9992"), filled=True)


BESIDE = NowPlaying(
    name="beside", cover=Spot(88, 64, 400), bars=(), source=Spot(88, 471, 400), title=Spot(88, 492, 400), title_font="lm_header", artist=Spot(88, 528, 400), seek=Spot(88, 557.3, 400), times_in=0,
    times_top=19.7, play=Spot(252, 614, 72), play_down=TO_SONG,
    play_focus=ways(("!$EXP[lm_queue_behind]", "ClearProperty(lm.queue.edits,home)")),
    presses=transport((Spot(88, 627, 46), Spot(172, 622, 56), Spot(348, 622, 56), Spot(442, 627, 46)), (TO_SONG,) * 4, TO_SONG, ((LET_GO, "true"),)),
    lyrics=Lyrics(Spot(0, 0, 648), 540, "left", 668, "707"),
    rows=Rows(Spot(552, 126, 688), 720, ((688, 604, f"!{EDITS}"), (504, 424, EDITS)), 512, edits=EDITS, boxed=False, opens=False, up="914", left=TO_PLAY, right=ways((EDITS, "813"), "914"),
              back=ways("9990"), enabled=("$EXP[lm_queue_behind]",), lit="Control.HasFocus(50) + !System.HasActiveModalDialog"),  # the list of a sheet that lies over this one is a 50 too
    head=(above_the_queue(21, 1106, "lexmedia/icons/PlaylistAdd.png", (), left=TO_PLAY, right=ways("913"), shown=EDITS, enabled=EDITS),
          above_the_queue(913, 1158, "lexmedia/icons/PlaylistRemove.png", (("LexMedia(queue_clear)", "true"),), left=ways("21"), right=ways("914"), shown=EDITS, enabled=EDITS),
          above_the_queue(707, 1158, "lexmedia/icons/Lyrics.png", (LYRICS_COME, LYRICS_GO), left=TO_PLAY, right=ways("914"), down=ways(("$EXP[lm_lyrics_beside]", "7061"), "50"),
                          shown=f"!{RADIO} + !{EDITS}", enabled=f"!{RADIO} + !{EDITS}", lit=LYRICS_SHOWN, dead="$EXP[lm_no_lyrics]"),
          above_the_queue(914, 1210, "", (("SetProperty(lm.queue.edits,1,home)", f"!{EDITS}"), ("ClearProperty(lm.queue.edits,home)", EDITS)), left=ways((EDITS, "913"), "707"), shown="![$EXP[lm_nothing_beside]]", enabled=LISTED,
                          faces=(("lexmedia/icons/Edit.png", f"!{EDITS}"), ("lexmedia/icons/Check.png", EDITS)))))
