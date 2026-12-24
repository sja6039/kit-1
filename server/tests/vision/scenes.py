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


# --- Webcam-like scenes -------------------------------------------------------------------------
# The scenes above move one crisp chip over a still board. A real desk is messier: Sam moves the
# whole board, so everything slides and turns together; quick moves smear the image; parts can
# be small and thin; and every frame is a JPEG. These scenes add all of that, still generated.

RESISTOR_W, RESISTOR_H = 44, 14
JPEG_QUALITY = 80  # the app sends tracking frames at 0.8


def _resistor() -> Image:
    """An axial resistor seen from above: tan body, colour bands, grey leads at each end."""
    part = np.full((RESISTOR_H, RESISTOR_W, 3), (200, 205, 195), np.uint8)
    part[RESISTOR_H // 2 - 1 : RESISTOR_H // 2 + 2, :] = (160, 160, 160)  # the leads
    cv2.rectangle(part, (9, 1), (RESISTOR_W - 10, RESISTOR_H - 2), (120, 180, 215), -1)
    for x, colour in [
        (13, (30, 60, 140)),
        (18, (20, 20, 20)),
        (23, (20, 110, 230)),
        (30, (40, 180, 220)),
    ]:
        part[2 : RESISTOR_H - 2, x : x + 3] = colour
    return part


@dataclass
class Pose:
    """Where the board is in one frame: shifted by (dx, dy) pixels and turned by `angle` degrees
    about the frame centre. `hand` covers part of the frame (x1, y1, x2, y2), in frame pixels."""

    dx: float = 0.0
    dy: float = 0.0
    angle: float = 0.0
    hand: tuple[int, int, int, int] | None = None


class DeskScene:
    """A breadboard with a chip and a resistor (and a second, identical resistor) that Sam
    moves around. Frames are smeared along the motion and JPEG-compressed like the app's."""

    CHIP_AT = (520, 300)
    RESISTOR_AT = (700, 340)
    TWIN_AT = (700, 400)  # an identical resistor 60 px below: a look-alike to avoid

    def __init__(self, seed: int = 11, *, rough: bool = False) -> None:
        """`rough` makes a cheaper webcam in a real room: stronger sensor noise, lights and
        auto-exposure flickering the brightness, and the mount wobbling by under a pixel."""
        self._rough = rough
        rng = np.random.default_rng(seed)
        self._rng = rng
        board = _board(rng)
        for (x, y), part in [
            (self.CHIP_AT, _chip()),
            (self.RESISTOR_AT, _resistor()),
            (self.TWIN_AT, _resistor()),
        ]:
            h, w = part.shape[:2]
            board[y : y + h, x : x + w] = part
        self._board = board
        self._last: Pose | None = None

    def boxes(self, pose: Pose) -> dict[str, Box]:
        """Where each part's box should be in a frame with this pose (box size stays fixed)."""
        out: dict[str, Box] = {}
        for name, (x, y), (w, h) in [
            ("chip", self.CHIP_AT, (CHIP_W, CHIP_H)),
            ("resistor", self.RESISTOR_AT, (RESISTOR_W, RESISTOR_H)),
        ]:
            cx, cy = self._moved(pose, x + w / 2, y + h / 2)
            out[name] = Box(round(cx - w / 2), round(cy - h / 2), w, h)
        return out

    def visible(self, pose: Pose, name: str) -> bool:
        box = self.boxes(pose)[name]
        inside = box.x >= 0 and box.x + box.w <= WIDTH and box.y >= 0 and box.y + box.h <= HEIGHT
        if not inside:
            return False
        if pose.hand is None:
            return True
        x1, y1, x2, y2 = pose.hand
        ix = max(0, min(box.x + box.w, x2) - max(box.x, x1))
        iy = max(0, min(box.y + box.h, y2) - max(box.y, y1))
        return ix * iy < 0.3 * box.w * box.h

    def frame(self, pose: Pose) -> Image:
        last = self._last or pose
        self._last = pose
        matrix = self._matrix(pose)
        if self._rough:
            matrix[:, 2] += self._rng.normal(0, 0.4, 2)  # the mount's wobble
        img = np.asarray(
            cv2.warpAffine(self._board, matrix, (WIDTH, HEIGHT), borderMode=cv2.BORDER_REFLECT),
            np.uint8,
        )
        # Motion blur: the shutter is open for about half the frame gap.
        sx, sy = (pose.dx - last.dx) / 2, (pose.dy - last.dy) / 2
        length = round(max(abs(sx), abs(sy)))
        if length >= 2:
            kernel = np.zeros((2 * length + 1, 2 * length + 1), np.float32)
            cv2.line(
                kernel,
                (round(length - sx), round(length - sy)),
                (round(length + sx), round(length + sy)),
                1.0,
                1,
            )
            img = np.asarray(cv2.filter2D(img, -1, kernel / kernel.sum()), np.uint8)
        img = np.asarray(cv2.GaussianBlur(img, (3, 3), 0.8), np.uint8)  # webcam softness
        if pose.hand:
            x1, y1, x2, y2 = pose.hand
            cv2.rectangle(img, (x1, y1), (x2, y2), (150, 120, 110), -1)
        noise = self._rng.normal(0, 9 if self._rough else 4, img.shape)
        gain = 1.0 + (float(self._rng.normal(0, 0.03)) if self._rough else 0.0)  # flicker
        img = np.clip(img.astype(np.float32) * gain + noise, 0, 255).astype(np.uint8)
        ok, jpeg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        assert ok
        return np.asarray(cv2.imdecode(jpeg, cv2.IMREAD_COLOR), np.uint8)

    @staticmethod
    def _matrix(pose: Pose) -> NDArray[np.float64]:
        m = cv2.getRotationMatrix2D((WIDTH / 2, HEIGHT / 2), pose.angle, 1.0)
        m[0, 2] += pose.dx
        m[1, 2] += pose.dy
        return np.asarray(m, np.float64)

    def _moved(self, pose: Pose, x: float, y: float) -> tuple[float, float]:
        m = self._matrix(pose)
        return (m[0, 0] * x + m[0, 1] * y + m[0, 2], m[1, 0] * x + m[1, 1] * y + m[1, 2])


def ease(start: Pose, end: Pose, frames: int) -> list[Pose]:
    """A hand move from `start` to `end`: speeds up, then slows down."""
    out: list[Pose] = []
    for i in range(1, frames + 1):
        t = i / frames
        t = t * t * (3 - 2 * t)
        out.append(
            Pose(
                start.dx + (end.dx - start.dx) * t,
                start.dy + (end.dy - start.dy) * t,
                start.angle + (end.angle - start.angle) * t,
            )
        )
    return out


def nudges() -> list[Pose]:
    """Sam nudges the board a few times: 30 to 80 px each, some with a small turn, fast
    enough to smear the frames in the middle of each move (up to about 20 px a frame)."""
    poses = [Pose()] * 8
    for target in [
        Pose(40, 10),
        Pose(40, -30, 2.0),
        Pose(-20, -30, 2.0),
        Pose(-20, 20, -1.5),
        Pose(50, 30, 0.0),
    ]:
        poses += ease(poses[-1], target, 6) + [target] * 6
    return poses


def shaky() -> list[Pose]:
    """Sam holds the board and adjusts it: small irregular moves every frame."""
    rng = np.random.default_rng(3)
    poses = [Pose()] * 5
    dx = dy = angle = 0.0
    for _ in range(60):
        dx += float(rng.normal(0, 6))
        dy += float(rng.normal(0, 6))
        angle = float(np.clip(angle + rng.normal(0, 0.3), -3, 3))
        poses.append(Pose(dx, dy, angle))
    return poses


def quick_shove() -> list[Pose]:
    """A quick 120 px shove: about 40 px a frame at its fastest, then still."""
    return [Pose()] * 8 + ease(Pose(), Pose(120, 15), 5) + [Pose(120, 15)] * 15


def covered_then_moved() -> list[Pose]:
    """A hand covers the parts, Sam slides the board 70 px under it, then lifts the hand."""
    hand = (420, 220, 860, 470)
    still = [Pose()] * 8
    under = [Pose(dx, 0, 0, hand) for dx in np.linspace(0, 70, 10)] + [Pose(70, 0, 0, hand)] * 5
    return still + under + [Pose(70, 0)] * 15


def turned_sideways() -> list[Pose]:
    """Sam turns the board a quarter turn over about a second and a half, then back halfway."""
    return (
        [Pose()] * 8
        + ease(Pose(), Pose(0, 0, 90.0), 22)
        + [Pose(0, 0, 90.0)] * 8
        + ease(Pose(0, 0, 90.0), Pose(10, 0, 45.0), 12)
        + [Pose(10, 0, 45.0)] * 8
    )


def slid_and_turned() -> list[Pose]:
    """Sam slides the board while turning it: 150 px and 60 degrees together."""
    return [Pose()] * 8 + ease(Pose(), Pose(150, 40, -60.0), 18) + [Pose(150, 40, -60.0)] * 10


DESK_SCENES = {
    "nudges": nudges,
    "shaky": shaky,
    "quick shove": quick_shove,
    "covered then moved": covered_then_moved,
    "turned sideways": turned_sideways,
    "slid and turned": slid_and_turned,
}
