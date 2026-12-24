"""Keeps Kit's boxes on their parts as the live video moves (M4-01).

Each box keeps a snapshot of its part, taken when the box was placed, and its part's pose: where
its centre is and how far it has turned. Every frame the part is looked for around where it is
expected to be (where it was, plus how it was moving), at a few angles around the last one, by
matching the snapshot. So a part can slide, be nudged, or be turned all the way round with the
board, and its box turns with it (the box drawn is the upright box around the turned part).

Real webcam frames smear when the board moves fast, so a part isn't called lost the first time
it can't be matched: only after several frames in a row (a hand over it is lost within a fifth
of a second). A lost part is looked for near where it was last seen, at every angle, and is
picked back up only when one place clearly matches: a breadboard has many identical chips and
resistors, and a box mustn't jump to the wrong one.

The box Sam sees is steadied: sub-pixel matches, a One Euro filter, and a hold so a box on a
still part doesn't move at all.

See the Decisions "boxes follow parts with CSRT, checked against a snapshot", "the tracker
turns with its part and rides out blurred frames" and "boxes are steadied with sub-pixel
matches, a One Euro filter and a hold" in docs/kit-1-design.md.
"""

import logging
import math
from dataclasses import dataclass
from typing import Literal

import cv2
import numpy as np
from numpy.typing import NDArray

logger = logging.getLogger(__name__)

type Image = NDArray[np.uint8]
type BoxState = Literal["tracking", "lost"]

# How alike a place and the snapshot must look (normalized correlation, -1 to 1).
STILL_THE_PART = 0.5  # a tracked part's best match must score this
FOUND_AGAIN = 0.65  # a lost part's best match must score this...
CLEAR_WINNER = 0.1  # ...and beat the best match anywhere else by this much
# A part not matched for this many frames in a row is lost (about a fifth of a second at 15
# frames a second); until then its box keeps moving the way the part was moving.
MISSES_BEFORE_LOST = 3
# Where a tracked part is looked for: this far from where it's expected, in box sizes, and at
# least MIN_REACH pixels (a thin resistor's box is only ~14 pixels high, but a nudge moves it
# 20 to 40).
REACH = 0.6
MIN_REACH = 40
# A lost part is looked for only this far (box sizes, at least MIN_REACH) from where it was
# last seen. Further, and a hand over one chip would send its box to an identical chip nearby;
# a box on the wrong part is worse than one marked lost.
LOST_REACH = 1.0
# Among places that match about as well, the one nearest where the part is expected wins: a
# match at the edge of the search costs this much (with identical parts side by side, the raw
# scores tie and noise would pick).
NEARER_IS_BETTER = 0.2
# Angles tried each frame around the expected one, in degrees; the best is then refined.
TURN_STEPS = (-20.0, -10.0, 0.0, 10.0, 20.0)
REFINE = 4.0
LOST_TURN_STEP = 15.0  # a lost part is looked for at every angle, this far apart
# A box mostly outside the frame can't be checked, so it's lost.
MIN_VISIBLE = 0.6
MIN_SIDE = 8  # pixels; smaller boxes have too little detail to follow
# Steadying the box Sam sees (M4-06). The match itself wobbles a pixel or two with sensor noise
# and flicker; the box is smoothed with a One Euro filter (heavy smoothing while the part is
# still, little while it moves, so it doesn't lag a nudge), then only moved when the smoothed
# place has really changed.
STEADY_MIN_CUTOFF = 0.4  # Hz: how much a still box is smoothed (lower is steadier)
STEADY_BETA = 0.25  # how quickly smoothing lets go as the part speeds up (per pixel a second)
STEADY_ANGLE_BETA = 0.3  # the same for turning (per degree a second)
FRAME_RATE = 15.0  # frames a second the app sends at most
HOLD_PIXELS = 1.0  # the box moves only when the smoothed centre is this far from it
HOLD_DEGREES = 3.0  # and turns only when the smoothed angle is this far from its angle
# Big parts are matched scaled down to this many pixels across: a 300 px module matched at full
# size takes over a second a frame when lost, and the detail isn't needed to find it.
MATCH_SIDE = 64


@dataclass(frozen=True)
class Box:
    """A box in pixels of the frames being tracked: top-left corner, width, height."""

    x: int
    y: int
    w: int
    h: int


def gray(frame: Image) -> Image:
    """The frame in grayscale and slightly blurred, for snapshots and searches.

    Colour adds little, and the blur stops a box a couple of pixels off its part (normal for a
    tracker) from looking like a different part.
    """
    flat = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return np.asarray(cv2.GaussianBlur(flat, (5, 5), 0), dtype=np.uint8)


def _crop(image: Image, box: Box) -> Image | None:
    """The part of `image` under `box`, or None when too little of it is inside the frame."""
    height, width = image.shape[:2]
    x1, y1 = max(box.x, 0), max(box.y, 0)
    x2, y2 = min(box.x + box.w, width), min(box.y + box.h, height)
    if x2 <= x1 or y2 <= y1 or (x2 - x1) * (y2 - y1) < MIN_VISIBLE * box.w * box.h:
        return None
    return image[y1:y2, x1:x2]


def likeness(patch: Image, snapshot: Image) -> float:
    """How alike two grayscale patches look, from -1 to 1; `patch` is resized to match."""
    sh, sw = snapshot.shape[:2]
    if patch.shape[:2] != (sh, sw):
        patch = np.asarray(cv2.resize(patch, (sw, sh), interpolation=cv2.INTER_AREA), np.uint8)
    if float(np.std(patch)) < 1.0 or float(np.std(snapshot)) < 1.0:
        return 0.0  # a flat patch (a hand, a shadow) has nothing to correlate
    score = cv2.matchTemplate(patch, snapshot, cv2.TM_CCOEFF_NORMED)
    return float(score[0, 0])


@dataclass(frozen=True)
class _Match:
    cx: float
    cy: float
    angle: float
    score: float  # how alike, -1 to 1
    rank: float  # the score less the distance cost: what places are chosen by
    runner_up: float  # the best rank well away from this match


class PartTracker:
    """Follows one box from the frame it was placed on."""

    def __init__(self, frame: Image, box: Box) -> None:
        if box.w < MIN_SIDE or box.h < MIN_SIDE:
            raise ValueError(f"boxes need sides of at least {MIN_SIDE} pixels")
        snapshot = _crop(gray(frame), box)
        if snapshot is None:
            raise ValueError("the box must be mostly inside the frame")
        self._snapshot = snapshot.copy()
        self._sh, self._sw = self._snapshot.shape[:2]
        # What matching uses: the snapshot scaled by `_k` (1 for parts up to MATCH_SIDE).
        self._k = min(1.0, MATCH_SIDE / max(self._sw, self._sh))
        self._small = np.asarray(
            cv2.resize(
                self._snapshot,
                (max(round(self._sw * self._k), 4), max(round(self._sh * self._k), 4)),
                interpolation=cv2.INTER_AREA,
            ),
            np.uint8,
        )
        self._th, self._tw = self._small.shape[:2]
        x1, y1 = max(box.x, 0), max(box.y, 0)
        self._cx: float = x1 + self._sw / 2
        self._cy: float = y1 + self._sh / 2
        self._angle: float = 0.0  # degrees the part has turned since the snapshot, anticlockwise
        # How it moved last frame, smoothed: pixels and degrees.
        self._vx: float = 0.0
        self._vy: float = 0.0
        self._turn: float = 0.0
        self._misses = 0
        self._lost_frames = 0
        self.state: BoxState = "tracking"
        self.box = box
        self._steady = _Steady(self._cx, self._cy, 0.0)

    def update(self, frame: Image) -> None:
        """Move the box to where its part is in `frame`, or mark it lost."""
        frame_gray = gray(frame)
        if self.state == "tracking":
            self._follow(frame_gray)
        else:
            self._look_again(frame_gray)

    # --- Tracking ------------------------------------------------------------------------------

    def _follow(self, frame_gray: Image) -> None:
        ex, ey = self._cx + self._vx, self._cy + self._vy
        expected_angle = self._angle + self._turn
        reach = max(REACH * max(self._sw, self._sh), MIN_REACH)
        match = self._best(frame_gray, ex, ey, reach, [expected_angle + s for s in TURN_STEPS])
        if match is not None and match.score >= STILL_THE_PART:
            self._move_to(match)
            self._misses = 0
            return
        self._misses += 1
        if self._misses >= MISSES_BEFORE_LOST:
            logger.info(
                "box lost after %d unmatched frames (best %.2f)",
                self._misses,
                match.score if match else -1.0,
            )
            self.state = "lost"
            self._lost_frames = 0
            self._vx = self._vy = self._turn = 0.0
            return
        # A smeared frame or two: carry on the way the part was moving.
        self._cx, self._cy, self._angle = ex, ey, expected_angle
        self._place()
        if self._outside(frame_gray):
            self.state = "lost"

    def _look_again(self, frame_gray: Image) -> None:
        self._lost_frames += 1
        reach = max(LOST_REACH * max(self._sw, self._sh), MIN_REACH)
        angles = [self._angle + LOST_TURN_STEP * i for i in range(round(360 / LOST_TURN_STEP))]
        match = self._best(frame_gray, self._cx, self._cy, reach, angles)
        if match is None or match.score < FOUND_AGAIN:
            return
        if match.rank - match.runner_up < CLEAR_WINNER:
            return  # two places look like the part: don't guess
        logger.info("box found again after %d frames (%.2f)", self._lost_frames, match.score)
        self._vx = self._vy = self._turn = 0.0
        self._cx, self._cy, self._angle = match.cx, match.cy, match.angle
        self._steady = _Steady(match.cx, match.cy, match.angle)  # a fresh start, no glide
        self._place()
        self._misses = 0
        self.state = "tracking"

    def _move_to(self, match: _Match) -> None:
        # Velocity is smoothed: a single jittery frame shouldn't send the next search astray.
        self._vx = 0.5 * self._vx + 0.5 * (match.cx - self._cx)
        self._vy = 0.5 * self._vy + 0.5 * (match.cy - self._cy)
        self._turn = 0.5 * self._turn + 0.5 * _angle_between(self._angle, match.angle)
        self._cx, self._cy, self._angle = match.cx, match.cy, match.angle
        self._place()

    # --- Matching ------------------------------------------------------------------------------

    def _best(
        self, frame_gray: Image, cx: float, cy: float, reach: float, angles: list[float]
    ) -> _Match | None:
        """The best place and angle for the part within `reach` of (cx, cy), refined."""
        found: list[_Match] = []
        for angle in angles:
            match = self._match_at(frame_gray, cx, cy, reach, angle)
            if match is not None:
                found.append(match)
        if not found:
            return None
        best = max(found, key=lambda m: m.rank)
        for angle in (best.angle - REFINE, best.angle + REFINE):
            match = self._match_at(frame_gray, cx, cy, reach, angle)
            if match is not None and match.rank > best.rank:
                best = match
        # The runner-up: the best of the other angles' matches that are somewhere else.
        apart = 0.6 * min(self._sw, self._sh)
        others = [m.rank for m in found if math.hypot(m.cx - best.cx, m.cy - best.cy) > apart]
        runner_up = max([best.runner_up, *others])
        return _Match(best.cx, best.cy, best.angle, best.score, best.rank, runner_up)

    def _match_at(
        self, frame_gray: Image, cx: float, cy: float, reach: float, angle: float
    ) -> _Match | None:
        """Turn the area around (cx, cy) back by `angle` and look for the upright snapshot."""
        k = self._k
        side = int(2 * (math.hypot(self._sw, self._sh) / 2 + reach) * k)
        if side < max(self._tw, self._th) + 2:
            return None
        # A side x side window centred on (cx, cy), turned back by `angle` and scaled by k: the
        # part, if it's there at that angle, appears upright, as in the (scaled) snapshot.
        turn = cv2.getRotationMatrix2D((cx, cy), -angle, k)
        turn[0, 2] += side / 2 - cx
        turn[1, 2] += side / 2 - cy
        window = np.asarray(
            cv2.warpAffine(
                frame_gray,
                turn,
                (side, side),
                flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=0,
            ),
            np.uint8,
        )
        scores = np.asarray(
            cv2.matchTemplate(window, self._small, cv2.TM_CCOEFF_NORMED), np.float32
        )
        # Score each place less the further it is from where the part is expected.
        rows, cols = scores.shape
        ox = (np.arange(cols, dtype=np.float32) + self._tw / 2 - side / 2) / k
        oy = (np.arange(rows, dtype=np.float32) + self._th / 2 - side / 2) / k
        far = (ox[np.newaxis, :] ** 2 + oy[:, np.newaxis] ** 2) / (reach * reach)
        ranked = scores - NEARER_IS_BETTER * np.minimum(far, 1.0)
        _, _, _, (bx, by) = cv2.minMaxLoc(ranked)
        best = float(scores[by, bx])
        fbx, fby = bx + _peak_offset(ranked, bx, by, 1, 0), by + _peak_offset(ranked, bx, by, 0, 1)
        # The best rank away from this one, so a look-alike part nearby can be noticed.
        rx, ry = self._tw // 2 + 1, self._th // 2 + 1
        masked = ranked.copy()
        masked[max(by - ry, 0) : by + ry + 1, max(bx - rx, 0) : bx + rx + 1] = -1.0
        runner_up = float(masked.max()) if masked.size else -1.0
        # Back from window pixels to frame pixels.
        wx = (fbx + self._tw / 2 - side / 2) / k
        wy = (fby + self._th / 2 - side / 2) / k
        rad = math.radians(angle)
        fx = cx + wx * math.cos(rad) + wy * math.sin(rad)
        fy = cy - wx * math.sin(rad) + wy * math.cos(rad)
        if not self._on_frame(frame_gray, fx, fy, angle):
            return None
        return _Match(fx, fy, angle, best, float(ranked[by, bx]), runner_up)

    # --- The box ---------------------------------------------------------------------------

    def _turned_size(self, angle: float) -> tuple[int, int]:
        """The upright box around the part turned by `angle`."""
        rad = math.radians(angle)
        c, s = abs(math.cos(rad)), abs(math.sin(rad))
        return round(self._sw * c + self._sh * s), round(self._sw * s + self._sh * c)

    def _place(self) -> None:
        cx, cy, angle = self._steady.update(self._cx, self._cy, self._angle)
        w, h = self._turned_size(angle)
        self.box = Box(round(cx - w / 2), round(cy - h / 2), w, h)

    def _on_frame(self, frame_gray: Image, cx: float, cy: float, angle: float) -> bool:
        w, h = self._turned_size(angle)
        box = Box(round(cx - w / 2), round(cy - h / 2), w, h)
        return _crop(frame_gray, box) is not None

    def _outside(self, frame_gray: Image) -> bool:
        return not self._on_frame(frame_gray, self._cx, self._cy, self._angle)


def _angle_between(a: float, b: float) -> float:
    """The turn from angle a to angle b, in degrees, from -180 to 180."""
    return (b - a + 180.0) % 360.0 - 180.0


def _peak_offset(scores: NDArray[np.float32], x: int, y: int, dx: int, dy: int) -> float:
    """Where between pixels the peak at (x, y) really is, along (dx, dy): -0.5 to 0.5.

    A parabola through the peak and its two neighbours; matching on whole pixels alone makes a
    still box hop by a pixel as noise moves the best one.
    """
    rows, cols = scores.shape
    if not (0 < x + dx < cols and x - dx >= 0 and 0 < y + dy < rows and y - dy >= 0):
        return 0.0
    before = float(scores[y - dy, x - dx])
    peak = float(scores[y, x])
    after = float(scores[y + dy, x + dx])
    curve = before - 2 * peak + after
    if curve >= 0:
        return 0.0  # not a peak along this line
    return max(-0.5, min(0.5, 0.5 * (before - after) / curve))


class _OneEuro:
    """The One Euro filter (Casiez et al., 2012): a low-pass whose cutoff rises with speed."""

    def __init__(self, value: float, min_cutoff: float, beta: float) -> None:
        self._value = value
        self._speed = 0.0
        self._min_cutoff = min_cutoff
        self._beta = beta

    def update(self, value: float) -> float:
        dt = 1.0 / FRAME_RATE
        speed = (value - self._value) / dt
        self._speed += _alpha(1.0, dt) * (speed - self._speed)
        cutoff = self._min_cutoff + self._beta * abs(self._speed)
        self._value += _alpha(cutoff, dt) * (value - self._value)
        return self._value


def _alpha(cutoff: float, dt: float) -> float:
    return 1.0 / (1.0 + 1.0 / (2 * math.pi * cutoff * dt))


class _Steady:
    """The pose the box is drawn at: smoothed, and held still until it really changes."""

    def __init__(self, cx: float, cy: float, angle: float) -> None:
        self._x = _OneEuro(cx, STEADY_MIN_CUTOFF, STEADY_BETA)
        self._y = _OneEuro(cy, STEADY_MIN_CUTOFF, STEADY_BETA)
        self._angle = _OneEuro(angle, STEADY_MIN_CUTOFF, STEADY_ANGLE_BETA)
        self._shown = (cx, cy, angle)

    def update(self, cx: float, cy: float, angle: float) -> tuple[float, float, float]:
        sx, sy = self._x.update(cx), self._y.update(cy)
        # The angle is filtered as a continuous number: unwrap it next to the last one.
        last_angle = self._shown[2]
        sa = self._angle.update(last_angle + _angle_between(last_angle, angle))
        x, y, a = self._shown
        if math.hypot(sx - x, sy - y) >= HOLD_PIXELS:
            x, y = sx, sy
        if abs(_angle_between(a, sa)) >= HOLD_DEGREES:
            a = sa
        self._shown = (x, y, a)
        return self._shown
