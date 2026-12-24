"""The tracker on generated desk video (tests/vision/scenes.py): each scene is a way Sam's desk
moves, and the tracker must keep the box on the chip or say it's lost, never box something else.
"""

import numpy as np
import pytest

from kit_server.vision.track import MIN_SIDE, Box, PartTracker, likeness
from tests.vision.scenes import (
    SCENES,
    Scene,
    Step,
    covered,
    leave_frame,
    overlap,
    truth,
    twin_nearby,
)


def run(steps: list[Step]) -> list[tuple[Step, Box, str]]:
    """Track the chip through `steps`: what each frame showed, and where the box ended up."""
    frames = list(Scene().play(steps))
    first, image = frames[0]
    tracker = PartTracker(image, truth(first))
    seen: list[tuple[Step, Box, str]] = []
    for step, image in frames[1:]:
        tracker.update(image)
        seen.append((step, tracker.box, tracker.state))
    return seen


@pytest.mark.parametrize("name", list(SCENES))
def test_the_box_stays_on_the_chip_while_it_can_be_seen(name: str) -> None:
    visible = [(step, box) for step, box, _ in run(SCENES[name]()) if step.visible]

    hits = [overlap(box, truth(step)) for step, box in visible]
    assert np.mean(hits) >= 0.85, f"{name}: mean overlap {np.mean(hits):.2f}"


@pytest.mark.parametrize("name", list(SCENES))
def test_a_visible_chip_is_never_called_lost(name: str) -> None:
    lost = [step for step, _, state in run(SCENES[name]()) if step.visible and state == "lost"]

    assert lost == []


@pytest.mark.parametrize("name", list(SCENES))
def test_a_hidden_chip_is_never_boxed_somewhere_else(name: str) -> None:
    wrong = [
        box
        for step, box, state in run(SCENES[name]())
        if not step.visible and state == "tracking" and overlap(box, truth(step)) < 0.5
    ]

    assert wrong == []


def test_a_covered_chip_is_lost_then_found_when_the_hand_moves() -> None:
    states = [state for _, _, state in run(covered())]

    assert states[12] == "lost"  # under the hand
    assert states[-1] == "tracking"


def test_a_chip_that_leaves_the_frame_is_lost() -> None:
    assert run(leave_frame())[-1][2] == "lost"


def test_a_covered_chip_isnt_swapped_for_an_identical_one_nearby() -> None:
    hidden = [state for step, _, state in run(twin_nearby()) if not step.visible]

    assert set(hidden) == {"lost"}


def test_flat_patches_look_like_nothing() -> None:
    flat = np.full((48, 96), 150, np.uint8)
    chip = Scene().frame(Step(0, 0))[:48, :96, 0].copy()

    assert likeness(flat, chip) == 0.0
    assert likeness(chip, chip) == pytest.approx(1.0)


def test_tiny_boxes_and_boxes_off_the_frame_are_refused() -> None:
    image = Scene().frame(Step(600, 300))

    with pytest.raises(ValueError, match="at least"):
        PartTracker(image, Box(600, 300, MIN_SIDE - 1, 40))
    with pytest.raises(ValueError, match="inside the frame"):
        PartTracker(image, Box(1250, 300, 96, 48))
