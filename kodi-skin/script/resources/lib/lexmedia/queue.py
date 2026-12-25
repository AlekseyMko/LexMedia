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
    """Whether a part of this many songs is surely not in one of the queues that ended, by the lengths they had. The first of them held `size` songs
    before the part, so it had the part when it ended with exactly these more. How many songs any other had of its own is not known: only a queue
    shorter than the part did not have it. An empty queue ends without a word, so then the first one is such another."""
    first, *others = ended if size else [0, *ended]
    return first != size + part and all(length < part for length in others)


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
