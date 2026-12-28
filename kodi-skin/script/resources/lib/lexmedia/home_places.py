"""The places for rows on Home, from the top. A string of the skin for each says what stands there; the builder reads here what it can say."""

USUAL = ("cartoons", "movies", "music", "radio", "shows")  # what stands in each place while its string is empty
JOINED = "movies_cartoons"
ROWS = {**{name: (name,) for name in USUAL}, JOINED: ("movies", "cartoons"), "none": ()}  # what a string can say: the libraries of the row


def string_of(place):
    return f"Skin.String(home_place_{place})"


def libraries(label):
    """The libraries on Home, from the top. label: what gives the text of a string."""
    return [name for place, usual in enumerate(USUAL, 1) for name in ROWS.get(label(string_of(place)) or usual, ())]
