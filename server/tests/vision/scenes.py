"""Generated desk video for tracker tests: a breadboard, chips that move, a hand that covers.

Synthetic only (CLAUDE.md rule 2): no recorded video or camera images.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field

import cv2
import numpy as np
from numpy.typing import NDArray

from kit_server.vision.track import Box

type Image = NDArray[np.uint8]

WIDTH, HEIGHT = 1280, 720
CHIP_W, CHIP_H = 96, 48


def _board(rng: np.random.Generator) -> Image:
    """A breadboard: light plastic with a grid of holes, and some grain."""
    img = np.full((HEIGHT, WIDTH, 3), (200, 205, 195), np.uint8)
    for y in range(20, HEIGHT, 24):
        for x in range(20, WIDTH, 24):
            cv2.circle(img, (x, y), 3, (90, 95, 90), -1)
    grain = rng.integers(-12, 12, (HEIGHT, WIDTH, 3))
    return np.clip(img.astype(np.int16) + grain, 0, 255).astype(np.uint8)


def _chip() -> Image:
    """A DIP chip: dark body, pins top and bottom, a pin-1 dot and printed marks."""
    chip = np.full((CHIP_H, CHIP_W, 3), (40, 40, 45), np.uint8)
    for x in range(6, CHIP_W - 6, 12):
        chip[:5, x : x + 5] = (190, 190, 190)
        chip[-5:, x : x + 5] = (190, 190, 190)
    cv2.circle(chip, (10, CHIP_H // 2), 4, (120, 120, 120), -1)
    for i in range(4):
        start, end = (24 + i * 16, CHIP_H // 2 - 4), (34 + i * 16, CHIP_H // 2 + 4)
        cv2.line(chip, start, end, (150, 150, 150), 2)
    return chip


@dataclass
class Step:
    """One frame: where the chip is, whether a hand covers it, and whether it can be seen."""

    x: int
    y: int
    visible: bool = True
    hand: tuple[int, int, int, int] | None = None  # x1, y1, x2, y2
    brightness: int = 0
    twins: list[tuple[int, int]] = field(default_factory=lambda: [])  # identical chips


class Scene:
    """Draws frames for a list of steps, with fresh sensor noise on each."""

    def __init__(self, seed: int = 7) -> None:
        self._rng = np.random.default_rng(seed)
        self._board = _board(self._rng)
        self._chip = _chip()

    def frame(self, step: Step) -> Image:
        img = self._board.copy()
        for x, y in [*step.twins, (step.x, step.y)]:
            self._paste(img, x, y)
        if step.hand:
            x1, y1, x2, y2 = step.hand
            cv2.rectangle(img, (x1, y1), (x2, y2), (150, 120, 110), -1)
        noise = self._rng.integers(-6, 6, img.shape) + step.brightness
        return np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)

    def _paste(self, img: Image, x: int, y: int) -> None:
        x1, y1 = max(x, 0), max(y, 0)
        x2, y2 = min(x + CHIP_W, WIDTH), min(y + CHIP_H, HEIGHT)
        if x2 > x1 and y2 > y1:
            img[y1:y2, x1:x2] = self._chip[y1 - y : y2 - y, x1 - x : x2 - x]

    def play(self, steps: list[Step]) -> Iterator[tuple[Step, Image]]:
        for step in steps:
            yield step, self.frame(step)


def truth(step: Step) -> Box:
    return Box(step.x, step.y, CHIP_W, CHIP_H)


def overlap(a: Box, b: Box) -> float:
    """Intersection over union of two boxes, 0 to 1."""
    ix = max(0, min(a.x + a.w, b.x + b.w) - max(a.x, b.x))
    iy = max(0, min(a.y + a.h, b.y + b.h) - max(a.y, b.y))
    inter = ix * iy
    return inter / (a.w * a.h + b.w * b.h - inter)


def slide() -> list[Step]:
    """Sam slides the breadboard steadily across the desk."""
    return [Step(300 + 6 * i, 300 + 2 * i) for i in range(60)]


def bump() -> list[Step]:
    """Sam knocks the board: a 60 by 30 pixel jump in one frame, then a slow drift."""
    return [Step(500, 300)] * 10 + [Step(560 + i, 330) for i in range(30)]


def leave_frame() -> list[Step]:
    """The board slides off the right edge of the camera."""
    return [Step(1000 + 12 * i, 400, visible=1000 + 12 * i + CHIP_W <= WIDTH) for i in range(30)]


def covered() -> list[Step]:
    """A hand covers the chip for 20 frames, then moves away."""
    hand = (560, 250, 760, 420)
    return (
        [Step(600, 300)] * 10
        + [Step(600, 300, visible=False, hand=hand)] * 20
        + [Step(600, 300)] * 15
    )


def covered_and_moved() -> list[Step]:
    """A hand covers the chip and nudges it 40 pixels while covered."""
    hand = (540, 240, 800, 440)
    return (
        [Step(600, 300)] * 10
        + [Step(600, 300, visible=False, hand=hand)] * 10
        + [Step(640, 310, visible=False, hand=hand)] * 10
        + [Step(640, 310)] * 15
    )


def lighting() -> list[Step]:
    """The room gets steadily brighter, by 50 levels over the scene."""
    return [Step(400 + i, 300, brightness=i) for i in range(50)]


def twin_nearby() -> list[Step]:
    """An identical chip sits nearby; a hand covers ours, which must not jump to the twin."""
    twin = [(760, 300)]
    hand = (580, 280, 700, 370)
    return (
        [Step(600, 300, twins=twin)] * 10
        + [Step(600, 300, visible=False, hand=hand, twins=twin)] * 20
        + [Step(600, 300, twins=twin)] * 10
    )


SCENES = {
    "slide": slide,
    "bump": bump,
    "leave frame": leave_frame,
    "covered": covered,
    "covered and moved": covered_and_moved,
    "lighting": lighting,
    "twin nearby": twin_nearby,
}
