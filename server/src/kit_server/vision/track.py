"""Keeps Kit's boxes on their parts as the live video moves (M4-01).

Each box gets OpenCV's CSRT tracker, which follows a sliding or nudged part well but can't tell
when it has lost it: covered by a hand, CSRT happily follows the hand. So every frame the boxed
area is compared with a snapshot of the part taken when the box was placed. When they stop
matching the box is `lost`, and each later frame searches near where the part was last seen,
picking it back up when it reappears. See "Decision: boxes follow parts with CSRT, checked
against a snapshot" in docs/kit-1-design.md for the measurements behind the numbers below.
"""

from dataclasses import dataclass
from typing import Literal

import cv2
import numpy as np
from numpy.typing import NDArray

type Image = NDArray[np.uint8]
type BoxState = Literal["tracking", "lost"]

# How alike the boxed area and the snapshot must look (normalized correlation, -1 to 1).
STILL_THE_PART = 0.45  # below this a tracked box is lost
FOUND_AGAIN = 0.7  # a search hit must score this to pick a lost part back up
# At 15 frames a second a part moves less than its own size between frames, even when the
# board is knocked. A bigger jump means the tracker moved to a look-alike part (a breadboard has
# many identical chips and resistors), so the box is lost. A lost part is looked for only this
# far from where it was last seen, for the same reason.
MAX_JUMP = 1.0  # box widths across, box heights up or down
# A box mostly outside the frame can't be checked, so it's lost.
MIN_VISIBLE = 0.6
MIN_SIDE = 8  # pixels; smaller boxes have too little detail to follow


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


class PartTracker:
    """Follows one box from the frame it was placed on."""

    def __init__(self, frame: Image, box: Box) -> None:
        if box.w < MIN_SIDE or box.h < MIN_SIDE:
            raise ValueError(f"boxes need sides of at least {MIN_SIDE} pixels")
        snapshot = _crop(gray(frame), box)
        if snapshot is None:
            raise ValueError("the box must be mostly inside the frame")
        self._snapshot = snapshot.copy()
        self.box = box
        self.state: BoxState = "tracking"
        self._start(frame, box)

    def _start(self, frame: Image, box: Box) -> None:
        self._tracker = cv2.TrackerCSRT.create()
        self._tracker.init(frame, (box.x, box.y, box.w, box.h))

    def update(self, frame: Image) -> None:
        """Move the box to where its part is in `frame`, or mark it lost."""
        frame_gray = gray(frame)
        if self.state == "tracking":
            ok, (x, y, w, h) = self._tracker.update(frame)
            # Only CSRT's centre is used: with the camera fixed above the desk parts keep their
            # size, and CSRT's own size guess drifts smaller, which spoils the snapshot check.
            cx, cy = x + w / 2, y + h / 2
            moved = Box(
                round(cx - self.box.w / 2), round(cy - self.box.h / 2), self.box.w, self.box.h
            )
            patch = _crop(frame_gray, moved) if ok else None
            if (
                patch is not None
                and self._near(moved)
                and likeness(patch, self._snapshot) >= STILL_THE_PART
            ):
                self.box = moved
                return
        # CSRT lost it, or slipped off it: look nearby before calling it lost, so a box that's
        # a few pixels off is corrected rather than flickering "lost" for a frame.
        found = self._search(frame_gray)
        if found is None:
            self.state = "lost"  # the box stays where the part was last seen
        else:
            self.box, self.state = found, "tracking"
            self._start(frame, found)

    def _near(self, box: Box) -> bool:
        """Whether `box` is within one jump of where the part was last seen."""
        return (
            abs(box.x - self.box.x) <= MAX_JUMP * self.box.w
            and abs(box.y - self.box.y) <= MAX_JUMP * self.box.h
        )

    def _search(self, frame_gray: Image) -> Box | None:
        """Look for the part around where it was last seen."""
        height, width = frame_gray.shape[:2]
        reach_x, reach_y = int(self.box.w * MAX_JUMP), int(self.box.h * MAX_JUMP)
        x1, y1 = max(self.box.x - reach_x, 0), max(self.box.y - reach_y, 0)
        x2 = min(self.box.x + self.box.w + reach_x, width)
        y2 = min(self.box.y + self.box.h + reach_y, height)
        sh, sw = self._snapshot.shape[:2]
        if x2 - x1 < sw or y2 - y1 < sh:
            return None  # the search area is off the frame
        scores = cv2.matchTemplate(frame_gray[y1:y2, x1:x2], self._snapshot, cv2.TM_CCOEFF_NORMED)
        _, best, _, (bx, by) = cv2.minMaxLoc(scores)
        if best < FOUND_AGAIN:
            return None
        # The snapshot may be smaller than the box when the box was partly off the frame.
        return Box(x1 + bx, y1 + by, sw, sh)
