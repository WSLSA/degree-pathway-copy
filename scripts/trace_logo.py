#!/usr/bin/env python3
"""Trace the official WSLSA logo for dark grounds (assets/wslsa-logo-reversed.png) into src/assets/wslsa-logo.svg.

The logo has two versions. On white it is burgundy with a filled shield (assets/wslsa-logo-source.png, see
make_logo_assets.py), and on a dark ground it is white with the shield as an outline, which is this one. As outlines it is
sharp at any size and one copy serves the masthead, the cover and the footer. The file holds the crest as one path, and the
two lines of the name with every letter as a path of its own, so that the footer can light them one after another.

Needs Pillow and numpy. Run it again only when the source logo changes; the output is committed.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "assets" / "wslsa-logo-reversed.png"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "src" / "assets" / "wslsa-logo.svg"
CLOSE = 0.3    # how far, in pixels of the source, an outline may run from the logo's edge
CORNER = 34    # degrees of turn from which a point is a corner and stays sharp
SPECK = 6      # outlines around less than this many square pixels are left out
# the rows of the source each part is in, from top to bottom, how many units of the drawing go to one of its pixels, and
# how much it is enlarged before it is traced, which the hairlines of the serif letters need
PARTS = [("crest", 0, 720, 2, 1), ("western-sydney", 720, 850, 4, 3), ("law-students", 850, 993, 4, 1)]
# the six chains the scales hang from, from hook to pan. In the source they are rows of beads two pixels wide
CHAINS = [((635, 266), (589, 381)), ((635, 266), (635, 385)), ((635, 266), (683, 381)),
          ((879, 266), (832, 381)), ((879, 266), (879, 385)), ((879, 266), (926, 381))]


def coverage(img):
    """How white each pixel is, from 0 on the burgundy ground to 1 on the logo, with the soft edges in between."""
    a = np.asarray(img.convert("RGB")).astype(float)
    ground = np.median(a[:20].reshape(-1, 3), axis=0)
    white = 255 - ground
    return np.clip(((a - ground) @ white) / (white @ white), 0, 1)


def straighten(c):
    """Gives each chain of the scales one width from hook to pan, which is the average width of its beads."""
    ys, xs = np.mgrid[:c.shape[0], :c.shape[1]].astype(float)
    out = c.copy()
    for a, b in CHAINS:
        a, b = np.array(a, float), np.array(b, float)
        for _ in range(3):  # moves the line onto the middle of the beads
            way, long = unit(b - a), np.hypot(*(b - a))
            along = (xs - a[0]) * way[0] + (ys - a[1]) * way[1]
            off = (ys - a[1]) * way[0] - (xs - a[0]) * way[1]
            near = (along > 6) & (along < long - 6) & (np.abs(off) < 3)
            slope, shift = np.polyfit(along[near], off[near], 1, w=np.sqrt(c[near]))
            side = np.array([-way[1], way[0]])
            a, b = a + side * shift, b + side * (shift + slope * long)
        way, long = unit(b - a), np.hypot(*(b - a))
        along = (xs - a[0]) * way[0] + (ys - a[1]) * way[1]
        off = (ys - a[1]) * way[0] - (xs - a[0]) * way[1]
        near = (along > 0) & (along < long) & (np.abs(off) < 4)
        half = c[near].sum() / long / 2
        # the chain keeps to its own pixels, so that three of them can leave one hook, and runs a little way into it
        near = (along > -4) & (along < long + 1) & (np.abs(off) < 1.7)
        out[near] = np.maximum(np.where(along[near] > 8, 0, c[near]), np.clip(half + 0.5 - np.abs(off[near]), 0, 1))
    return out


def outlines(c):
    """The closed lines along which the coverage is one half, placed between pixels by how far each one is covered."""
    c = np.pad(c, 1)
    inside = c > 0.5
    step = {}

    def across(y, x):  # the crossing between (y, x) and the pixel to its right
        return ("h", y, x)

    def down(y, x):  # and the one between it and the pixel below
        return ("v", y, x)

    corners = inside[:-1, :-1] * 8 + inside[:-1, 1:] * 4 + inside[1:, 1:] * 2 + inside[1:, :-1] * 1
    for y, x in zip(*np.where((corners > 0) & (corners < 15))):
        top, right, bottom, left = across(y, x), down(y, x + 1), across(y + 1, x), down(y, x)
        k = int(corners[y, x])
        joined = c[y:y + 2, x:x + 2].mean() > 0.5
        lines = {1: [(bottom, left)], 2: [(right, bottom)], 3: [(right, left)], 4: [(top, right)], 6: [(top, bottom)], 7: [(top, left)],
                 8: [(left, top)], 9: [(bottom, top)], 11: [(right, top)], 12: [(left, right)], 13: [(bottom, right)], 14: [(left, bottom)],
                 5: [(top, left), (bottom, right)] if joined else [(top, right), (bottom, left)],
                 10: [(left, bottom), (right, top)] if joined else [(left, top), (right, bottom)]}[k]
        for a, b in lines:
            step[a] = b

    def place(edge):
        kind, y, x = edge
        a, b = c[y, x], c[y, x + 1] if kind == "h" else c[y + 1, x]
        t = (0.5 - a) / (b - a)
        return (x - 0.5 + t, y - 0.5) if kind == "h" else (x - 0.5, y - 0.5 + t)

    loops = []
    while step:
        first = next(iter(step))
        loop, at = [], first
        while at in step:
            loop.append(place(at))
            at = step.pop(at)
        loops.append(np.array(loop))
    return loops


def area(p):
    x, y = p[:, 0], p[:, 1]
    return float((x * np.roll(y, -1) - np.roll(x, -1) * y).sum() / 2)


def unit(v):
    n = np.hypot(*v)
    return v / n if n else v


def curve_at(c, t):
    t = np.asarray(t)[:, None]
    return (1 - t) ** 3 * c[0] + 3 * t * (1 - t) ** 2 * c[1] + 3 * t * t * (1 - t) * c[2] + t ** 3 * c[3]


def best_curve(p, u, t1, t2):
    """The cubic from the first point to the last, leaving and arriving along t1 and t2, that runs closest to the rest."""
    b0, b1, b2, b3 = (1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u ** 3
    a1, a2 = b1[:, None] * t1, b2[:, None] * t2
    rest = p - (b0 + b1)[:, None] * p[0] - (b2 + b3)[:, None] * p[-1]
    m = np.array([[(a1 * a1).sum(), (a1 * a2).sum()], [(a1 * a2).sum(), (a2 * a2).sum()]])
    r = np.array([(a1 * rest).sum(), (a2 * rest).sum()])
    span = np.hypot(*(p[-1] - p[0]))
    det = np.linalg.det(m)
    d1, d2 = np.linalg.solve(m, r) if abs(det) > 1e-9 else (0, 0)
    if min(d1, d2) < span * 1e-3 or max(d1, d2) > span * 3:
        d1 = d2 = span / 3
    return np.array([p[0], p[0] + t1 * d1, p[-1] + t2 * d2, p[-1]])


def closer(c, p, u):
    """Moves each point's place along the curve to where the curve passes nearest to it."""
    d1, d2 = 3 * np.diff(c, axis=0), 6 * np.diff(c, 2, axis=0)
    t = u[:, None]
    at = curve_at(c, u) - p
    v1 = (1 - t) ** 2 * d1[0] + 2 * t * (1 - t) * d1[1] + t * t * d1[2]
    v2 = (1 - t) * d2[0] + t * d2[1]
    low = (v1 * v1).sum(1) + (at * v2).sum(1)
    return np.clip(u - np.divide((at * v1).sum(1), low, out=np.zeros_like(u), where=np.abs(low) > 1e-9), 0, 1)


def fit(p, t1, t2):
    """Cubics along a run of points, by Schneider's method: one where it comes close enough, and otherwise two halves."""
    if len(p) < 3:
        return [np.array([p[0], p[0] + (p[-1] - p[0]) / 3, p[-1] - (p[-1] - p[0]) / 3, p[-1]])]
    along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    u = along / along[-1]
    for _ in range(12):
        c = best_curve(p, u, t1, t2)
        off = np.hypot(*(curve_at(c, u) - p).T)
        if off.max() < CLOSE:
            return [c]
        if off.max() > CLOSE * 6:
            break
        u = closer(c, p, u)
    k = min(max(int(off.argmax()), 1), len(p) - 2)
    mid = unit(p[max(k - 2, 0)] - p[min(k + 2, len(p) - 1)])
    return fit(p[:k + 1], t1, mid) + fit(p[k:], -mid, t2)


def corners_of(p):
    """Where the outline turns sharply, measured over about three pixels to each side."""
    n, k = len(p), 4
    a, b = p - np.roll(p, k, axis=0), np.roll(p, -k, axis=0) - p
    turn = np.degrees(np.abs(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1))))
    return [i for i in range(n) if turn[i] > CORNER and turn[i] == max(turn[(i + j) % n] for j in range(-k, k + 1)) and turn[i] != turn[i - 1]]


def between(loop, s, e):
    return loop[s:e + 1] if e > s else np.concatenate([loop[s:], loop[:e + 1]])


def straight(run):
    """The line a run of points lies along, as a point and a direction, or None where it bends."""
    chord = run[-1] - run[0]
    long = np.hypot(*chord)
    if long < 3:
        return None
    core = run[2:-2] if len(run) > 8 else run
    mid = core.mean(0)
    way = np.linalg.svd(core - mid)[2][0] if len(core) > 3 else unit(chord)
    way = way * np.sign(way @ chord)
    off = np.abs(way[0] * (core[:, 1] - mid[1]) - way[1] * (core[:, 0] - mid[0]))
    if off.max() > CLOSE:
        return None
    # an edge within a degree of upright or level is one that was drawn so
    if long > 6 and min(abs(way)) < 0.0175:
        way = np.round(way)
    return mid, way


def path_of(loop, origin, scale):
    """One closed outline as SVG path data, in whole units and relative steps, which is the shortest way to write it."""
    cuts = corners_of(loop)
    # a corner on what is one long straight edge is a roughness of the source and not a corner
    i = 0
    while len(cuts) > 3 and i < len(cuts):
        run = between(loop, cuts[i - 1], cuts[(i + 1) % len(cuts)])
        if np.hypot(*(run[-1] - run[0])) > 24 and straight(run):
            cuts.pop(i)
        else:
            i += 1
    smooth = not cuts
    cuts = cuts or [0]
    runs = [between(loop, s, cuts[(k + 1) % len(cuts)]) for k, s in enumerate(cuts)]
    lines = [None if smooth else straight(r) for r in runs]
    # a corner stands where the lines on either side of it meet, or at the end of the one there is
    nodes = []
    for k, r in enumerate(runs):
        at, before, after = r[0], lines[k - 1], lines[k]
        if before and after and abs(np.cross(np.append(before[1], 0), np.append(after[1], 0))[2]) > 0.2:
            m = np.array([before[1], -after[1]]).T
            new = before[0] + before[1] * np.linalg.solve(m, after[0] - before[0])[0]
        elif before or after:
            q, way = after or before
            new = q + way * ((at - q) @ way)
        else:
            new = at
        nodes.append(new if np.hypot(*(new - at)) < 1.3 else at)
    curves = []
    for k, r in enumerate(runs):
        head, tail = nodes[k], nodes[(k + 1) % len(nodes)]
        if lines[k]:
            curves.append([head, tail])
            continue
        r = np.concatenate([[head], r[1:-1], [tail]])
        near = min(3, len(r) - 1)
        t1, t2 = unit(r[near] - r[0]), unit(r[-1 - near] - r[-1])
        if smooth:
            t1 = unit(r[near] - r[-1 - near])
            t2 = -t1
        curves += fit(r, t1, t2)
    spell = lambda n: "".join(("" if i == 0 or str(v).startswith("-") else " ") + str(v) for i, v in enumerate(n))
    whole = lambda q: np.round((q - origin) * scale).astype(int)
    here = whole(curves[0][0])
    out, last = "M" + spell(here.tolist()), "M"
    for c in curves:
        pts = [whole(q) for q in c[1:]]
        flat = [int(v) for q in pts for v in (q - here)]
        if not any(flat):
            continue
        kind = "c" if len(pts) == 3 else "h" if flat[1] == 0 else "v" if flat[0] == 0 else "l"
        text = spell(flat if len(pts) == 3 or kind == "l" else [flat[0] or flat[1]])
        out += (kind if kind != last else "" if text.startswith("-") else " ") + text
        last, here = kind, pts[-1]
    return out + "z"


def letters(loops):
    """Groups the outlines of a line of the name into letters: each outer line with the holes inside it, from left to right."""
    boxes = [(l[:, 0].min(), l[:, 1].min(), l[:, 0].max(), l[:, 1].max()) for l in loops]
    outer = [i for i, b in enumerate(boxes) if not any(o[0] < b[0] and o[1] < b[1] and o[2] > b[2] and o[3] > b[3] for o in boxes)]
    outer.sort(key=lambda i: boxes[i][0])
    inside = lambda b, o: o[0] <= b[0] and o[1] <= b[1] and o[2] >= b[2] and o[3] >= b[3]
    return [[loops[j] for j in range(len(loops)) if inside(boxes[j], boxes[i])] for i in outer]


def main():
    c = straighten(coverage(Image.open(SRC)))
    groups, notes = [], []
    for name, top, bottom, scale, zoom in PARTS:
        part = c[top:bottom]
        if zoom > 1:
            part = np.asarray(Image.fromarray(part.astype(np.float32)).resize((part.shape[1] * zoom, part.shape[0] * zoom), Image.BICUBIC)).astype(float)
        loops = [l for l in outlines(part) if abs(area(l)) > SPECK * zoom * zoom]
        box = np.concatenate(loops) / zoom
        low, high = np.floor(box.min(0)), np.ceil(box.max(0))
        size = ((high - low) * scale).astype(int)
        groups_of = [loops] if name == "crest" else letters(loops)
        art = "".join('<path fill-rule="evenodd" d="' + "".join(path_of(l, low * zoom, scale / zoom) for l in one) + '"/>' for one in groups_of)
        groups.append(f'<svg id="{name}" x="{int(low[0])}" y="{int(low[1]) + top}" width="{int(high[0] - low[0])}" height="{int(high[1] - low[1])}" viewBox="0 0 {size[0]} {size[1]}">{art}</svg>')
        notes.append(f"{name} {size[0]}x{size[1]} {len(art) / 1024:.1f} KB in {len(groups_of)}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    h, w = c.shape
    OUT.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" fill="#fff">\n' + "\n".join(groups) + "\n</svg>\n", encoding="utf-8", newline="\n")
    print(f"Wrote {OUT.name} ({OUT.stat().st_size / 1024:.1f} KB): " + ", ".join(notes))


if __name__ == "__main__":
    main()
