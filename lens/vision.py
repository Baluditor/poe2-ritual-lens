"""Locate the Favours panel and compare its grid to bundled inventory samples."""
import base64
from dataclasses import dataclass
from functools import lru_cache
import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import cv2
import numpy as np

from .catalog import ITEMS, ROOT

cv2.setNumThreads(2)
ANCHOR = cv2.imdecode(np.frombuffer((ROOT / "anchor.png").read_bytes(), np.uint8), 0)
PITCH = 35
COLS, ROWS = 12, 10


@dataclass(frozen=True)
class Hit:
    key: str
    col: int
    row: int
    w: int
    h: int
    score: float

    def cells(self):
        return {(i, j) for j in range(self.row, self.row + self.h)
                for i in range(self.col, self.col + self.w)}


@dataclass
class Board:
    x: int
    y: int
    scale: float
    hits: list[Hit]
    unread: tuple[tuple[int, int], ...] = ()
    possible_omens: tuple[str, ...] = ()

    def position(self, hit):
        return self.x + hit.col * PITCH, self.y + hit.row * PITCH


def sample(key):
    return np.frombuffer(base64.b64decode(ITEMS[key]["sample"]), np.uint8).reshape((32, 32, 3))


def unit(tiles):
    features = np.asarray(tiles, dtype=np.float32).reshape(len(tiles), -1, 3)
    features -= features.mean(axis=1, keepdims=True) * .75
    features = features.reshape(len(tiles), -1)
    features -= features.mean(axis=1, keepdims=True)
    return features / (np.linalg.norm(features, axis=1, keepdims=True) + 1e-6)


def feature(image, w, h):
    # Ignore border flourishes, stack counts and deferral markers near the corners.
    dx, dy = (5 if w == 1 else 4), (5 if h == 1 else 4)
    patch = image[dy:-dy, dx:-dx]
    tile = cv2.resize(patch, (16, 16), interpolation=cv2.INTER_AREA)
    if w == h == 1:
        return tile[SMALL_MASK]
    else:
        tile[-2:, -2:] = (37, 17, 17)
    return tile


SMALL_MASK = np.ones((16, 16), bool)
SMALL_MASK[-6:, -6:] = False
SMALL_MASK[:3, :3] = False


def library():
    sizes = {}
    for key, item in ITEMS.items():
        # This historical name uses the current Omen of Bartering icon.
        if key == "Omen of Recombination":
            continue
        sizes.setdefault((item["w"], item["h"]), []).append(key)
    refs = {}
    for (w, h), keys in sizes.items():
        tiles = []
        scales = (1, .94, 1.06) if w == h == 1 else (1,)
        for key in keys:
            for scale in scales:
                tw, th = w * PITCH, h * PITCH
                dw, dh = round(tw * (scale-1) / 2), round(th * (scale-1) / 2)
                art = cv2.resize(sample(key), (tw + 2*dw, th + 2*dh))
                if dw > 0:
                    art = art[dh:dh+th, dw:dw+tw]
                elif dw < 0:
                    art = cv2.copyMakeBorder(art, -dh, -dh, -dw, -dw, cv2.BORDER_CONSTANT,
                                             value=(37, 17, 17))
                tiles.append(feature(cv2.GaussianBlur(art, (5, 5), .85), w, h))
        refs[w, h] = (keys, unit(tiles), len(scales))
    return refs


def _anchor(frame, scale):
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (round(w / scale), round(h / scale)), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small[:360], cv2.COLOR_BGR2GRAY)
    score, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(gray, ANCHOR, cv2.TM_CCOEFF_NORMED))[1::2]
    x -= 347
    y += 52
    if (score < .66 or x < 3 or x + COLS * PITCH + 3 > small.shape[1]
            or y + ROWS * PITCH + 3 > small.shape[0]):
        return None
    return small, x, y, scale


def locate(frame):
    h, w = frame.shape[:2]
    if h < 360 or w < 480:
        return None
    result = _anchor(frame, h / 720)
    if result is None:
        return None
    _, x, y, scale = result
    # A cropped screenshot can lose a few pixels of height. Measure the actual
    # divider spacing on the quiet side of the panel before reading bottom rows.
    strip = frame[:, round((x+120)*scale):round((x+410)*scale)]
    profile = np.median(cv2.cvtColor(strip, cv2.COLOR_BGR2GRAY), axis=1)
    radius = max(4, round(6*scale))
    peaks = []
    for j in range(1, ROWS):
        start = round((y + j*PITCH)*scale) - radius
        band = profile[start:start+2*radius+1]
        if band.max() - np.median(band) > 18:
            peaks.append((j, start+int(band.argmax())))
    if len(peaks) >= 7:
        slopes = [(b-a)/(j-i) for i, a in peaks for j, b in peaks if j-i >= 4]
        measured = float(np.median(slopes)) / PITCH
        if .005 < abs(measured / scale - 1) < .03:
            return _anchor(frame, measured) or result
    return result


def _interior(art):
    # Dim rewards lose most color. Look for fine strokes inside the silhouette.
    gray = cv2.cvtColor(art, cv2.COLOR_BGR2GRAY).astype(np.float32)
    lines = cv2.GaussianBlur(gray, (3, 3), .52) - cv2.GaussianBlur(gray, (9, 9), 1.8)
    patch = lines[12:32, 9:26].copy()
    patch[10:, 13:] = 0  # deferred marker
    return patch.reshape(-1)


def _normalize_lines(rows):
    features = np.asarray(rows, dtype=np.float32)
    features -= features.mean(axis=1, keepdims=True)
    return features / (np.linalg.norm(features, axis=1, keepdims=True) + 1e-6)


def _monochrome(vectors):
    bgr = vectors.reshape(len(vectors), -1, 3)
    return _normalize_lines(bgr[:, :, 0]*.114 + bgr[:, :, 1]*.587 + bgr[:, :, 2]*.299)


@lru_cache(maxsize=1)
def _omen_templates():
    keys, templates = [], []
    for key, row in ITEMS.items():
        if row["kind"] != "Omen" or key == "Omen of Recombination":
            continue
        keys.append(key)
        for side in (35, 37):
            art = cv2.resize(sample(key), (side, side), interpolation=cv2.INTER_CUBIC)
            d = (side - PITCH) // 2
            templates.append(_interior(art[d:d+PITCH, d:d+PITCH]))
    return keys, _normalize_lines(templates)


OFFSETS = tuple((dx, dy) for dy in range(-2, 3) for dx in range(-2, 3))
COARSE = ((-1, -1), (-1, 1), (1, -1), (1, 1))


def _tiles(image, x, y, w, h, points, offsets):
    tiles = []
    for i, j in points:
        u, v = x + PITCH*i, y + PITCH*j
        for dx, dy in offsets:
            tiles.append(feature(image[v+dy:v+dy+h*PITCH, u+dx:u+dx+w*PITCH], w, h))
    return unit(tiles)


def _confirm_omen(image, u, v, key):
    names, refs = _omen_templates()
    rows = [_interior(image[v+dy:v+dy+PITCH, u+dx:u+dx+PITCH]) for dx, dy in OFFSETS]
    scores = (_normalize_lines(rows) @ refs.T).reshape(len(rows), len(names), 2).max((0, 2))
    runner, first = scores.argsort()[-2:]
    return (names[first] == key and scores[first] >= .70
            and scores[first] - scores[runner] >= .035)


@lru_cache(maxsize=12)
def _gear_templates(names, w, h):
    # Socket rims and the deferral icon can cover much of a dimmed item.
    # Compare the center of each socket and the artwork between sockets.
    width, height = w*PITCH, h*PITCH
    y, x = np.ogrid[:height, :width]
    r2 = (x % PITCH - PITCH//2)**2 + (y % PITCH - PITCH//2)**2
    mask = ((r2 < 9**2) | (r2 > 15**2)) & (x >= 4) & (x < width-4) & (y >= 4) & (y < height-4)
    mask[:9, :9] = False
    mask[-15:, -15:] = False
    templates = []
    for key in names:
        art = cv2.resize(sample(key), (width, height))
        gray = cv2.cvtColor(cv2.GaussianBlur(art, (5, 5), .85), cv2.COLOR_BGR2GRAY)
        templates.append(gray[mask])
    return mask, _normalize_lines(templates)


def _gear_score(image, u, v, w, h, names, candidate, full_score, full_gap):
    mask, templates = _gear_templates(tuple(names), w, h)
    area = image[v-2:v+h*PITCH+2, u-2:u+w*PITCH+2]
    gray = cv2.cvtColor(area, cv2.COLOR_BGR2GRAY)
    rows = [gray[2+dy:2+dy+h*PITCH, 2+dx:2+dx+w*PITCH][mask] for dx, dy in OFFSETS]
    scores = (_normalize_lines(rows) @ templates.T).max(axis=0)
    second, first = scores.argsort()[-2:]
    if first != candidate:
        return None
    score = float(scores[first])
    gap = score - scores[second]
    if gap >= .075 and score >= (.85 if full_score >= .60 else .90):
        return score
    # Near-identical variants need a close fit to the visible art and a
    # consistent lead over the runner-up in both comparisons.
    if score >= .985 and full_score >= .90 and min(gap, full_gap) >= .015:
        return score
    return None


def _visible_part(art):
    # A saved screenshot can contain our previous price tags across the bottom.
    top = cv2.GaussianBlur(art, (3, 3), .65)[5:-18, 5:-5]
    return np.concatenate((top[:7, 5:].reshape(-1, 3), top[7:].reshape(-1, 3)))


@lru_cache(maxsize=4)
def _badge_refs(names, side):
    return unit([_visible_part(cv2.resize(sample(k), (side, side), interpolation=cv2.INTER_CUBIC))
                 for k in names])


def _under_badge(image, u, v, side, names):
    rows = [_visible_part(image[v+dy:v+dy+side, u+dx:u+dx+side]) for dx, dy in OFFSETS]
    scores = (unit(rows) @ _badge_refs(tuple(names), side).T).max(axis=0)
    runner, first = scores.argsort()[-2:]
    minimum = .90 if side == PITCH else .83
    if scores[first] >= minimum and scores[first] - scores[runner] >= .05:
        return names[first], float(scores[first])
    return None


def scan(frame, refs, diagnostics=None):
    located = locate(frame)
    if located is None:
        return None
    raw, x, y, scale = located
    image = cv2.GaussianBlur(raw, (5, 5), .85)
    field = image[y:y+PITCH*ROWS, x:x+PITCH*COLS].reshape(ROWS, PITCH, COLS, PITCH, 3)
    centers = field[:, 3:-3, :, 3:-3]
    means = centers.mean(axis=(1, 3))
    filled = ((centers.max(axis=(1, 3, 4)) > 60) | (np.ptp(means, axis=2) > 8)
              | (centers.std(axis=(1, 3, 4)) > 6))
    candidates, uncertain = [], {}
    grid = raw[y:y+PITCH*ROWS, x:x+PITCH*COLS].reshape(ROWS, PITCH, COLS, PITCH, 3)
    # Disabled rewards are gray on a blue background, including multi-slot gear.
    inner = grid[:, 7:25, :, 7:25].astype(np.int16)
    neutral = np.abs(inner[..., 1] - inner[..., 2]) <= 1
    blue_base = (inner[..., 0] - inner[..., 1]).mean(axis=(1, 3)) > 2
    dimmed = (blue_base & (neutral.mean(axis=(1, 3)) > .90)
              & (inner.mean(axis=(1, 3, 4)) < 65))
    tags = np.abs(grid[:, -14:].astype(np.int16) - np.array([210, 229, 156], np.int16))
    tagged = (tags.max(axis=4) < 22).sum(axis=(1, 3)) >= 15
    has_overlay = tagged.sum() >= 2
    for (w, h), (names, templates, n) in refs.items():
        points = []
        for j in range(ROWS-h+1):
            for i in range(COLS-w+1):
                if filled[j:j+h, i:i+w].sum() < w * h - (1 if w*h >= 4 else 0):
                    continue
                points.append((i, j))
        # A tooltip can make dozens of empty cells look occupied. Skip the full
        # offset search for obvious mismatches, keeping dimmed and tagged slots.
        if w*h > 1 and len(points) > 4:
            rough = _tiles(image, x, y, w, h, points, COARSE) @ templates.T
            best = rough.reshape(len(points), -1).max(axis=1)
            points = [(i, j) for (i, j), score in zip(points, best)
                      if score >= .40 or dimmed[j, i] or (has_overlay and tagged[j+h-1, i])]
        if not points:
            continue
        vectors = _tiles(image, x, y, w, h, points, OFFSETS)
        shape = (len(points), len(OFFSETS), len(names), n)
        scores = (vectors @ templates.T).reshape(shape).max((1, 3))
        indices = [p for p, (i, j) in enumerate(points)
                   if dimmed[j, i] and dimmed[j:j+h, i:i+w].all()]
        if indices:
            subset = vectors.reshape(len(points), len(OFFSETS), -1)[indices]
            mono = _monochrome(subset.reshape(-1, vectors.shape[1]))
            values = mono @ _monochrome(templates).T
            scores[indices] = values.reshape(len(indices), *shape[1:]).max((1, 3))
        for (i, j), row in zip(points, scores):
            k = int(row.argmax())
            best = float(row[k])
            runner_up = np.partition(row, -2)[-2] if len(row) > 1 else 0
            hit = Hit(names[k], i, j, w, h, best)
            if diagnostics is not None:
                diagnostics.append((hit, float(runner_up)))
            gap = best - runner_up
            u, v = x + PITCH*i, y + PITCH*j
            accepted = best >= .81 and gap >= .045
            if w == h == 1 and not accepted and best >= .80 and ITEMS[hit.key]["kind"] == "Omen":
                # Close matches require independent evidence from the center of the icon.
                accepted = best >= .89 and gap >= .012 and _confirm_omen(raw, u, v, hit.key)
                if not accepted and best >= .88:
                    uncertain[i, j] = [names[p] for p in row.argsort()[-3:]
                                       if row[p] >= best-.07 and ITEMS[names[p]]["kind"] == "Omen"]
            if accepted:
                candidates.append(hit)
                continue
            if (w*h > 1 and len(names) > 1 and ITEMS[hit.key]["kind"] == "Unique"
                    and (best >= .60 or (best >= .40 and dimmed[j:j+h, i:i+w].all()))):
                score = _gear_score(image, u, v, w, h, names, k, best, gap)
                if score is not None:
                    candidates.append(Hit(hit.key, i, j, w, h, score))
                    continue
            if has_overlay and w == h and w <= 2 and tagged[j+h-1, i:i+w].all():
                alternate = _under_badge(raw, u, v, w*PITCH, names)
                if alternate:
                    key, score = alternate
                    candidates.append(Hit(key, i, j, w, h, score))

    used = set()
    hits = []
    for hit in sorted(candidates, key=lambda a: -a.score):
        cells = hit.cells()
        if used.isdisjoint(cells):
            hits.append(hit)
            used.update(cells)
    unread = tuple((i, j) for j in range(ROWS) for i in range(COLS)
                   if filled[j, i] and (i, j) not in used)
    omens = tuple(sorted({key for cell in unread for key in uncertain.get(cell, [])}))
    return Board(x, y, scale, hits, unread, omens)
