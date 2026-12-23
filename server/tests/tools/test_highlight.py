from dataclasses import replace
from typing import Any

import pytest

from kit_server.tools.base import FrameGeometry, ToolInputError
from kit_server.tools.highlight import MAX_BOXES, make_highlight
from tests.tools.situation import SITUATION

# A 1920x1080 webcam frame, sent to Claude at 1456x819 (the standard-tier example in
# Anthropic's vision-coordinates guide); the maths is the same for any fitted size.
WITH_FRAME = replace(SITUATION, frame=FrameGeometry(sent=(1456, 819), original=(1920, 1080)))
SAME_SIZE = replace(SITUATION, frame=FrameGeometry(sent=(1920, 1080), original=(1920, 1080)))


def boxes_of(result: Any) -> list[dict[str, Any]]:
    (action,) = result.actions
    assert action.type == "highlight"
    return [box.model_dump() for box in action.boxes]


def test_corners_become_x_y_w_h_when_sizes_match() -> None:
    result = make_highlight().run(
        {"boxes": [{"label": " 10 kΩ ", "x1": 400, "y1": 180, "x2": 500, "y2": 220}]}, SAME_SIZE
    )
    assert boxes_of(result) == [{"label": "10 kΩ", "x": 400, "y": 180, "w": 100, "h": 40}]
    assert "label" in result.text


def test_boxes_are_scaled_back_to_the_camera_frame() -> None:
    result = make_highlight().run(
        {"boxes": [{"label": "pin 1", "x1": 728, "y1": 409, "x2": 1456, "y2": 819}]}, WITH_FRAME
    )
    # The bottom-right quarter of the sent image is the bottom-right quarter of the frame,
    # to within a pixel (819 is odd, so the sent image has no exact middle row).
    (scaled,) = boxes_of(result)
    assert (scaled["x"], scaled["w"]) == (960, 960)
    assert abs(scaled["y"] - 540) <= 1
    assert scaled["y"] + scaled["h"] == 1080


def test_swapped_corners_and_overshoot_are_fixed() -> None:
    result = make_highlight().run(
        {"boxes": [{"label": "C1", "x1": 2000, "y1": 1000, "x2": 1800, "y2": 900}]}, SAME_SIZE
    )
    assert boxes_of(result) == [{"label": "C1", "x": 1800, "y": 900, "w": 120, "h": 100}]


def test_long_labels_are_cut() -> None:
    result = make_highlight().run(
        {"boxes": [{"label": "x" * 100, "x1": 0, "y1": 0, "x2": 10, "y2": 10}]}, SAME_SIZE
    )
    assert len(boxes_of(result)[0]["label"]) == 40


def test_needs_a_camera_frame() -> None:
    with pytest.raises(ToolInputError, match="No camera frame"):
        make_highlight().run(
            {"boxes": [{"label": "R1", "x1": 0, "y1": 0, "x2": 10, "y2": 10}]}, SITUATION
        )


def box(**changes: Any) -> dict[str, Any]:
    return {"label": "R1", "x1": 10, "y1": 10, "x2": 50, "y2": 50} | changes


@pytest.mark.parametrize(
    "boxes",
    [
        [],
        "not a list",
        [box() for _ in range(MAX_BOXES + 1)],
        ["not a box"],
        [box(label="  ")],
        [box(x1=1.5)],
        [box(x2=True)],
        [box(x1=3000, x2=3100)],  # entirely off the right edge
        [box(x1=-50, x2=-10)],  # entirely off the left edge
        [box(x2=11, y2=11)],  # a speck
    ],
)
def test_bad_boxes_are_explained_to_claude(boxes: Any) -> None:
    with pytest.raises(ToolInputError):
        make_highlight().run({"boxes": boxes}, SAME_SIZE)


def test_the_schema_is_strict_and_asks_for_corners() -> None:
    definition = make_highlight().definition()
    assert definition.get("strict") is True
    schema: Any = definition["input_schema"]
    assert schema["properties"]["boxes"]["items"]["required"] == ["label", "x1", "y1", "x2", "y2"]
