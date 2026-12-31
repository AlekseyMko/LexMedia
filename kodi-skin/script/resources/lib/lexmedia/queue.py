"""Order of a queue: where new songs go and which swaps bring the queue to that order."""
from collections import Counter


def begun(add, size, items, first, batch):
    """Adds the items before the one that plays, then that one and what follows it. Tells its place in the queue and how many items were handed over: Kodi
    leaves out files it does not find, so the place is counted by Kodi, and for an item that is not there the next one plays."""
    if first:
        add(items[:first])
    place, given = size(), first
    while given < len(items) and size() == place:
        add(items[given:given + batch])
        given += batch
    return place, given


def inserted(files, position, new):
    return [*files[:position], *new, *files[position:]]


def behind(files, late):
    """How many files at the end are among `late`, each as often as it is there."""
    left = Counter(late)
    for number, file in enumerate(reversed(files)):
        if not left[file]:
            return number
        left[file] -= 1
    return len(files)


def outlived(ended, size, part):
    """Whether a part of this many songs is surely in none of the queues that ended, by how many songs had come into each. The first of them held `size`
    songs before the part. How many any other had of its own is not known, so it is sure only of one that got fewer than the part has."""
    return all(came < size + part for came in ended[:1]) and all(came < part for came in ended[1:])


def taken_back(songs, items):
    """The places of these items among the songs (file, number), each item once and the last places first: the same songs before them belong to what plays.
    None at all when an item is missing: then the items are not in this queue, and those found belong to what plays too."""
    numbers, files, places = Counter(item.get("songid") for item in items), Counter(item.get("file") for item in items), []
    for place, (file, number) in reversed(list(enumerate(songs))):
        found, name = (numbers, number) if numbers[number] else (files, file)
        if found[name]:
            found[name] -= 1
            places.append(place)
    return places if len(places) == len(items) else []


def swaps(files, wanted):
    """Pairs (i, j) that turn `files` into `wanted` from the left, by selection."""
    work, pairs = list(files), []
    for i, target in enumerate(wanted):
        if work[i] == target:
            continue
        j = next(place for place in range(i + 1, len(work)) if work[place] == target)
        work[i], work[j] = work[j], work[i]
        pairs.append((i, j))
    return pairs


def to_second_row(song, selected, first, length, rows):
    """How far the selected row of a list has to move, in turn, until the song is selected below the one before it. first: the uppermost row that is seen; all from 0.
    Kodi scrolls only when the selected row would leave what is seen."""
    wanted = max(0, min(song - 1, length - rows))
    edge = wanted + rows - 1 if wanted > first else wanted if wanted < first else selected
    return [step for step in (edge - selected, song - edge) if step]


def upcoming(length, position):
    """Places after the current one, highest first, so that removing one does not move the next."""
    return list(range(length - 1, position, -1))


def after_removal(length, removed, current):
    """What playing needs when `removed` leaves the queue: stop, next, previous or nothing."""
    if length <= 1:
        return "stop"
    if removed != current:
        return ""
    return "previous" if current == length - 1 else "next"


def remaining_place(length, removed, current):
    return min(current - int(removed < current), length - 2)


def swapped_place(current, first, second):
    if current == first:
        return second
    if current == second:
        return first
    return current
