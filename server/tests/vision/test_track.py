"""The tracker on generated desk video (tests/vision/scenes.py): each scene is a way Sam's desk
moves, and the tracker must keep the box on the chip or say it's lost, never box something else.
"""

import math

import numpy as np
import pytest

from kit_server.vision.track import MIN_SIDE, MISSES_BEFORE_LOST, Box, PartTracker, likeness
from tests.vision.scenes import (
    DESK_SCENES,
    RESISTOR_H,
    RESISTOR_W,
    SCENES,
    DeskScene,
    Pose,
    Scene,
    Step,
    covered,
    covered_then_moved,
    ease,
    leave_frame,
    overlap,
    truth,
    turned_sideways,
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
    hidden = [(box, state) for step, box, state in run(twin_nearby()) if not step.visible]

    # A frame or two of grace (a smeared frame looks like a covered one), with the box staying
    # put on the chip, then lost for as long as the hand is there.
    grace = MISSES_BEFORE_LOST - 1
    assert all(overlap(box, truth(Step(600, 300))) > 0.9 for box, _ in hidden[:grace])
    assert {state for _, state in hidden[grace:]} == {"lost"}


# --- Webcam-like scenes: the whole board moves, smears, turns; a thin resistor and its twin ---


def run_desk(
    poses: list[Pose], scene: DeskScene | None = None
) -> list[tuple[Pose, dict[str, tuple[Box, str]]]]:
    """Track the chip and the resistor through `poses`."""
    scene = scene or DeskScene()
    first = scene.frame(poses[0])
    trackers = {name: PartTracker(first, box) for name, box in scene.boxes(poses[0]).items()}
    seen: list[tuple[Pose, dict[str, tuple[Box, str]]]] = []
    for pose in poses[1:]:
        frame = scene.frame(pose)
        for tracker in trackers.values():
            tracker.update(frame)
        seen.append((pose, {name: (t.box, t.state) for name, t in trackers.items()}))
    return seen


def on_part(box: Box, part: Box) -> bool:
    """Whether the box's centre is on the part (overlap is too harsh for a 14 px resistor)."""
    return (
        abs(box.x + box.w / 2 - (part.x + part.w / 2)) <= part.w / 2
        and abs(box.y + box.h / 2 - (part.y + part.h / 2)) <= part.h / 2
    )


@pytest.mark.parametrize("name", list(DESK_SCENES))
def test_desk_parts_are_followed_and_never_boxed_wrongly(name: str) -> None:
    scene = DeskScene()
    for pose, boxes in run_desk(DESK_SCENES[name]()):
        truth_boxes = scene.boxes(pose)
        for part, (box, state) in boxes.items():
            if state == "tracking":
                assert on_part(box, truth_boxes[part]), f"{name}: {part} boxed off the part"


@pytest.mark.parametrize("name", [n for n in DESK_SCENES if n != "covered then moved"])
def test_desk_parts_in_view_are_never_lost(name: str) -> None:
    scene = DeskScene()
    for pose, boxes in run_desk(DESK_SCENES[name]()):
        for part, (_, state) in boxes.items():
            if scene.visible(pose, part):
                assert state == "tracking", f"{name}: {part} lost while in view"


def test_a_box_turns_with_its_part() -> None:
    _, boxes = run_desk(turned_sideways())[29]  # a quarter turn, held
    box, state = boxes["resistor"]

    assert state == "tracking"
    # Turned sideways, the resistor's box stands up.
    assert abs(box.w - RESISTOR_H) <= 3
    assert abs(box.h - RESISTOR_W) <= 3


def test_a_part_moved_far_under_a_hand_stays_lost_rather_than_guessing() -> None:
    # The resistor slides 70 px while covered; its identical twin is 60 px below it. Picking
    # either back up would be a guess, so it stays lost. The chip, bigger, is found again.
    _, boxes = run_desk(covered_then_moved())[-1]

    assert boxes["resistor"][1] == "lost"
    assert boxes["chip"][1] == "tracking"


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


# --- Steady boxes (M4-06): a rough webcam in a real room, a still board ---------------------


@pytest.mark.parametrize("seed", [11, 12, 13])
def test_a_box_on_a_still_part_stays_still(seed: int) -> None:
    scene = DeskScene(seed, rough=True)
    first = scene.frame(Pose())
    trackers = {name: PartTracker(first, box) for name, box in scene.boxes(Pose()).items()}
    moves = 0
    for _ in range(60):
        frame = scene.frame(Pose())
        for tracker in trackers.values():
            before = tracker.box
            tracker.update(frame)
            after = tracker.box
            # Never more than a pixel, and hardly ever at all (noise, flicker and the mount's
            # wobble shook it by up to 3 px, on a third of frames or more, before smoothing).
            assert abs(after.x - before.x) <= 1 and abs(after.y - before.y) <= 1
            assert (after.w, after.h) == (before.w, before.h)
            moves += after != before
    assert moves <= 3  # of 120 box updates


def test_smoothing_doesnt_make_boxes_lag_a_nudge() -> None:
    scene = DeskScene(rough=True)
    poses = [Pose()] * 5 + ease(Pose(), Pose(150, 40), 12) + [Pose(150, 40)] * 8
    for pose, boxes in run_desk(poses, scene):
        truth_boxes = scene.boxes(pose)
        for part, (box, _) in boxes.items():
            part_box = truth_boxes[part]
            off = math.hypot(
                box.x + box.w / 2 - (part_box.x + part_box.w / 2),
                box.y + box.h / 2 - (part_box.y + part_box.h / 2),
            )
            assert off <= 5, f"{part} {off:.1f} px behind"
