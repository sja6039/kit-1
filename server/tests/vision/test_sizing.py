import itertools

import pytest

from kit_server.vision.sizing import (
    HIGH_RES,
    STANDARD,
    ImageLimits,
    PixelBox,
    fitted_size,
    scale_box,
    visual_tokens,
)


def fits(width: int, height: int, limits: ImageLimits) -> bool:
    edge = limits.max_edge
    tiles_w, tiles_h = -(-width // 28), -(-height // 28)
    return tiles_w * 28 <= edge and tiles_h * 28 <= edge and tiles_w * tiles_h <= limits.max_tokens


# --- Worked examples from Anthropic's guide (standard tier) ------------------------------------


def test_guide_example_landscape_screenshot() -> None:
    assert fitted_size(1920, 1080, STANDARD) == (1456, 819)


def test_guide_example_portrait_scan_under_the_edge_limit() -> None:
    assert fitted_size(1075, 1520, STANDARD) == (924, 1307)


# --- Opus 5.5 (high-resolution tier) ----------------------------------------------------------


@pytest.mark.parametrize("size", [(640, 480), (1280, 720), (1920, 1080), (28, 28), (1, 1)])
def test_small_frames_are_left_alone(size: tuple[int, int]) -> None:
    assert fitted_size(*size, HIGH_RES) == size


@pytest.mark.parametrize(
    "size",
    [
        (3000, 2000),
        (3840, 2160),
        (4032, 3024),
        (2000, 3000),
        (2160, 3840),
        (5000, 200),
        (200, 5000),
    ],
)
def test_oversized_frames_shrink_to_the_largest_size_that_fits(size: tuple[int, int]) -> None:
    width, height = fitted_size(*size, HIGH_RES)

    assert fits(width, height, HIGH_RES)
    assert (width, height) != size
    # Largest: one pixel more on the long side, at the same shape, no longer fits.
    if width >= height:
        assert not fits(width + 1, max(round((width + 1) * size[1] / size[0]), 1), HIGH_RES)
    else:
        assert not fits(max(round((height + 1) * size[0] / size[1]), 1), height + 1, HIGH_RES)


@pytest.mark.parametrize("size", [(1920, 1080), (3840, 2160), (4032, 3024)])
def test_portrait_is_the_mirror_of_landscape(size: tuple[int, int]) -> None:
    width, height = fitted_size(*size, HIGH_RES)

    assert fitted_size(size[1], size[0], HIGH_RES) == (height, width)


def test_shape_is_kept_within_a_pixel() -> None:
    for width, height in itertools.product(range(1500, 6000, 397), range(900, 4000, 311)):
        fitted_w, fitted_h = fitted_size(width, height, HIGH_RES)
        assert (
            abs(fitted_w / fitted_h - width / height)
            <= width / height / min(fitted_w, fitted_h) * 2
        )


def test_1080p_webcam_frame_is_sent_whole_at_about_2700_tokens() -> None:
    # Worth knowing for cost: at $4 per million input tokens, about a cent per frame.
    assert fitted_size(1920, 1080, HIGH_RES) == (1920, 1080)
    assert visual_tokens(1920, 1080) == 2691


def test_1440p_frame_fills_the_token_budget_exactly_and_is_sent_whole() -> None:
    assert fitted_size(2560, 1440, HIGH_RES) == (2560, 1440)
    assert visual_tokens(2560, 1440) == HIGH_RES.max_tokens


def test_4k_frame_shrinks_to_the_edge_and_token_limits() -> None:
    assert fitted_size(3840, 2160, HIGH_RES) == (2576, 1449)
    assert visual_tokens(2576, 1449) == HIGH_RES.max_tokens


def test_bad_sizes_are_refused() -> None:
    with pytest.raises(ValueError, match="positive"):
        fitted_size(0, 100, HIGH_RES)


# --- Scaling boxes back -----------------------------------------------------------------------


def test_same_size_leaves_the_box_alone() -> None:
    box = PixelBox(10, 20, 30, 40)

    assert scale_box(box, sent=(640, 480), original=(640, 480)) == box


def test_scales_to_the_original_frame() -> None:
    box = PixelBox(100, 50, 200, 100)

    assert scale_box(box, sent=(1000, 500), original=(2000, 1000)) == PixelBox(200, 100, 400, 200)


def test_overshooting_the_edge_is_clamped_inside_the_frame() -> None:
    box = scale_box(PixelBox(900, 400, 500, 500), sent=(1000, 500), original=(2000, 1000))

    assert box == PixelBox(1800, 800, 200, 200)


def test_a_box_in_the_padding_becomes_a_1px_box_at_the_edge() -> None:
    box = scale_box(PixelBox(1010, 510, 20, 20), sent=(1000, 500), original=(2000, 1000))

    assert box == PixelBox(1999, 999, 1, 1)


def test_negative_coordinates_are_clamped() -> None:
    box = scale_box(PixelBox(-50, -50, 100, 100), sent=(1000, 500), original=(1000, 500))

    assert box == PixelBox(0, 0, 50, 50)
