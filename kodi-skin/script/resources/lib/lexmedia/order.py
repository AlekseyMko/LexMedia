"""The order of the libraries: four digits, 1 movies, 2 series, 3 music, 4 radio. Without Kodi."""
NAMES = {"1": "movies", "2": "series", "3": "music", "4": "radio"}
DEFAULT = "1342"


def digits(text):
    return text if len(text) == 4 and sorted(text) == ["1", "2", "3", "4"] else DEFAULT


def read(text):
    return [NAMES[digit] for digit in digits(text)]


def moved(text, name, way):
    found = list(digits(text))
    digit = next(key for key, value in NAMES.items() if value == name)
    place = found.index(digit)
    target = place - 1 if way == "up" else place + 1
    if 0 <= target < 4:
        found[place], found[target] = found[target], found[place]
    return "".join(found)
