"""Order of a queue: where new songs go and which swaps bring the queue to that order."""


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
