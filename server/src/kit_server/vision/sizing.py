"""The size Claude processes an image at, and mapping coordinates between sizes.

Ported from Anthropic's "Image coordinates and resizing" guide (checked 2026-12-17):
https://platform.claude.com/docs/en/build-with-claude/vision-coordinates
"""

import math
from dataclasses import dataclass

# Claude pads images to multiples of this many pixels; each 28x28 tile is one visual token.
TILE = 28


@dataclass(frozen=True)
class ImageLimits:
    max_edge: int
    max_tokens: int


# Claude 4.7 and later, Opus 5.5 included.
HIGH_RES = ImageLimits(max_edge=2576, max_tokens=4784)
# Every other model.
STANDARD = ImageLimits(max_edge=1568, max_tokens=1568)


def visual_tokens(width: int, height: int) -> int:
    return math.ceil(width / TILE) * math.ceil(height / TILE)


def _fits(width: int, height: int, limits: ImageLimits) -> bool:
    return (
        math.ceil(width / TILE) * TILE <= limits.max_edge
        and math.ceil(height / TILE) * TILE <= limits.max_edge
        and visual_tokens(width, height) <= limits.max_tokens
    )


def fitted_size(width: int, height: int, limits: ImageLimits) -> tuple[int, int]:
    """The largest same-shape size Claude accepts without resizing.

    Matches the API exactly, including Python's round() (exact halves go to the even
    neighbour), so an image sent at this size is never resized again by the API.
    """
    if width < 1 or height < 1:
        raise ValueError(f"image size must be positive, got {width}x{height}")
    if _fits(width, height, limits):
        return width, height
    if height > width:
        fitted_height, fitted_width = fitted_size(height, width, limits)
        return fitted_width, fitted_height
    aspect = width / height
    low, high = 1, width  # `low` always fits; `high` never does
    while low + 1 < high:
        middle = (low + high) // 2
        if _fits(middle, max(round(middle / aspect), 1), limits):
            low = middle
        else:
            high = middle
    return low, max(round(low / aspect), 1)


@dataclass(frozen=True)
class PixelBox:
    x: int
    y: int
    w: int
    h: int


def scale_box(box: PixelBox, *, sent: tuple[int, int], original: tuple[int, int]) -> PixelBox:
    """Map a box Claude drew on the image we sent back onto the original frame.

    Clamps to the sent image first (Claude can overshoot the edge, or land in the padding),
    then scales, so the result always lies inside the original and is at least 1 px.
    """
    sent_w, sent_h = sent
    original_w, original_h = original
    left = min(max(box.x, 0), sent_w)
    top = min(max(box.y, 0), sent_h)
    right = min(max(box.x + box.w, left), sent_w)
    bottom = min(max(box.y + box.h, top), sent_h)
    scale_x = original_w / sent_w
    scale_y = original_h / sent_h
    new_left = min(round(left * scale_x), original_w - 1)
    new_top = min(round(top * scale_y), original_h - 1)
    new_right = max(round(right * scale_x), new_left + 1)
    new_bottom = max(round(bottom * scale_y), new_top + 1)
    return PixelBox(
        x=new_left,
        y=new_top,
        w=min(new_right, original_w) - new_left,
        h=min(new_bottom, original_h) - new_top,
    )
