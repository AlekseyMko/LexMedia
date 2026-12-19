"""White textures with an alpha channel: masks, rings, pills, ramps and icons. numpy and the standard library only."""
import math
import re
import struct
import zlib

import numpy as np


def png(pixels):
    height, width = pixels.shape[:2]
    rows = np.concatenate([np.zeros((height, 1), np.uint8), pixels.reshape(height, -1)], axis=1)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    colour = {3: 2, 4: 6}[pixels.shape[2]]
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, colour, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows.tobytes(), 9)) + chunk(b"IEND", b""))


def tinted(alpha, colour=(255, 255, 255)):
    out = np.empty((*alpha.shape, 4), np.uint8)
    out[..., :3] = colour
    out[..., 3] = np.clip(np.rint(alpha * 255), 0, 255)
    return out


def rounded(width, height, radius):
    x = np.abs(np.arange(width) + 0.5 - width / 2) - (width / 2 - radius)
    y = np.abs(np.arange(height) + 0.5 - height / 2) - (height / 2 - radius)
    x, y = np.meshgrid(x, y)
    distance = np.hypot(np.maximum(x, 0), np.maximum(y, 0)) + np.minimum(np.maximum(x, y), 0) - radius
    return np.clip(0.5 - distance, 0, 1)


def ring(width, height, radius, thickness):
    outer = rounded(width, height, radius)
    inner = np.zeros_like(outer)
    inner[thickness:height - thickness, thickness:width - thickness] = rounded(
        width - 2 * thickness, height - 2 * thickness, max(radius - thickness, 0))
    return outer - inner


def smoothstep(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def ramp(length, stops):
    at = (np.arange(length) + 0.5) / length
    return np.interp(at, [s[0] for s in stops], [s[1] for s in stops])


NUMBER = re.compile(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?")
COMMAND = re.compile(r"([MmLlHhVvCcSsQqTtAaZz])([^MmLlHhVvCcSsQqTtAaZz]*)")
COUNT = dict(m=2, l=2, h=1, v=1, c=6, s=4, q=4, t=2, a=7, z=0)


def arguments(kind, text):
    if kind != "a":
        return [float(n) for n in NUMBER.findall(text)]
    out, at = [], 0
    while True:
        while at < len(text) and text[at] in " ,\n":
            at += 1
        if at >= len(text):
            return out
        if len(out) % 7 in (3, 4):
            out.append(float(text[at]))
            at += 1
        else:
            number = NUMBER.match(text, at)
            out.append(float(number[0]))
            at = number.end()


def arc(start, rx, ry, rotation, large, sweep, end, steps=24):
    (x1, y1), (x2, y2) = start, end
    if rx == 0 or ry == 0 or start == end:
        return [end]
    phi = math.radians(rotation)
    c, s = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    px, py = c * dx + s * dy, -s * dx + c * dy
    grow = math.sqrt(max(1, (px / rx) ** 2 + (py / ry) ** 2))
    rx, ry = abs(rx) * grow, abs(ry) * grow
    root = max(0, (rx * ry) ** 2 - (rx * py) ** 2 - (ry * px) ** 2) / ((rx * py) ** 2 + (ry * px) ** 2)
    k = math.sqrt(root) * (-1 if large == sweep else 1)
    cx, cy = k * rx * py / ry, -k * ry * px / rx
    a1 = math.atan2((py - cy) / ry, (px - cx) / rx)
    turn = (math.atan2((-py - cy) / ry, (-px - cx) / rx) - a1) % (2 * math.pi)
    if not sweep:
        turn -= 2 * math.pi
    middle = c * cx - s * cy + (x1 + x2) / 2, s * cx + c * cy + (y1 + y2) / 2
    points = []
    for i in range(1, steps + 1):
        a = a1 + turn * i / steps
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        points.append((middle[0] + c * ex - s * ey, middle[1] + s * ex + c * ey))
    return points


def outlines(path, steps=16):
    shapes, points, at, start, control, before = [], [], (0.0, 0.0), (0.0, 0.0), None, ""
    for command, text in COMMAND.findall(path):
        kind, relative = command.lower(), command.islower()
        numbers = arguments(kind, text)
        size = COUNT[kind]
        groups = [numbers[i:i + size] for i in range(0, len(numbers), size)] if size else [[]]
        for index, group in enumerate(groups):
            ox, oy = at if relative else (0.0, 0.0)
            if kind == "z":
                at = start
            elif kind == "m" and index == 0:
                if points:
                    shapes.append(points)
                at = start = (ox + group[0], oy + group[1])
                points = [at]
            elif kind in "ml":
                at = (ox + group[0], oy + group[1])
                points.append(at)
            elif kind == "h":
                at = (ox + group[0], at[1])
                points.append(at)
            elif kind == "v":
                at = (at[0], oy + group[0])
                points.append(at)
            elif kind == "a":
                end = (ox + group[5], oy + group[6])
                points.extend(arc(at, group[0], group[1], group[2], bool(group[3]), bool(group[4]), end))
                at = end
            else:
                pairs = [(ox + group[i], oy + group[i + 1]) for i in range(0, len(group), 2)]
                if kind in "st":
                    family = "cs" if kind == "s" else "qt"
                    mirror = (2 * at[0] - control[0], 2 * at[1] - control[1]) if control and before in family else at
                    pairs.insert(0, mirror)
                curve = [at, *pairs]
                degree = len(curve) - 1
                for i in range(1, steps + 1):
                    t = i / steps
                    weights = [math.comb(degree, k) * t ** k * (1 - t) ** (degree - k) for k in range(degree + 1)]
                    points.append((sum(w * p[0] for w, p in zip(weights, curve)), sum(w * p[1] for w, p in zip(weights, curve))))
                control, at = curve[-2], curve[-1]
            before = kind
        if kind == "z" and points:
            shapes.append(points)
            points = [at]
    if len(points) > 2:
        shapes.append(points)
    return shapes


def icon(path, size, viewport=24, samples=8):
    """Nonzero fill: exact coverage along x, `samples` lines per pixel along y."""
    edges = []
    for shape in outlines(path):
        for (x1, y1), (x2, y2) in zip(shape, shape[1:] + shape[:1]):
            if y1 != y2:
                edges.append((x1, y1, x2, y2))
    scale = size / viewport
    edges = np.array(edges) * scale
    out = np.zeros((size, size))
    cells = np.arange(size)
    for line in range(size * samples):
        y = (line + 0.5) / samples
        low, high = np.minimum(edges[:, 1], edges[:, 3]), np.maximum(edges[:, 1], edges[:, 3])
        crossing = edges[(low <= y) & (y < high)]
        if not len(crossing):
            continue
        x = crossing[:, 0] + (y - crossing[:, 1]) * (crossing[:, 2] - crossing[:, 0]) / (crossing[:, 3] - crossing[:, 1])
        order = np.argsort(x)
        winding = np.cumsum(np.where(crossing[:, 3] > crossing[:, 1], 1, -1)[order])
        x = x[order]
        for left, right, inside in zip(x, x[1:], winding):
            if inside:
                out[line // samples] += np.clip(np.minimum(cells + 1, right) - np.maximum(cells, left), 0, 1)
    return np.clip(out / samples, 0, 1)
