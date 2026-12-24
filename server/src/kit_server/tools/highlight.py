"""highlight: labeled boxes on the live video, over the parts Kit means (PRD F-4).

Claude draws on the image it was sent, which is the camera frame fitted to its limits
(vision/frames.py). Boxes come in as corners in those pixels, the form Claude places most
accurately (Anthropic's vision-coordinates guide), and go out scaled back to the camera frame's
own pixels as {label, x, y, w, h} (docs/calling-kit.md#actions), so the app draws them as is.
"""

from collections.abc import Mapping
from typing import Any

from kit_server.answers import Box, HighlightAction
from kit_server.tools.base import Situation, Tool, ToolInputError, ToolResult
from kit_server.vision.sizing import PixelBox, scale_box

MAX_BOXES = 4
MAX_LABEL_LENGTH = 40


def make_highlight() -> Tool:
    def run(tool_input: Mapping[str, Any], situation: Situation) -> ToolResult:
        frame = situation.frame
        if frame is None:
            raise ToolInputError(
                "No camera frame came with this question, so there's nothing to draw on. "
                "Describe where the part is instead."
            )
        raw_boxes: object = tool_input.get("boxes")
        if not isinstance(raw_boxes, list) or not raw_boxes:
            raise ToolInputError("boxes needs at least one box.")
        if len(raw_boxes) > MAX_BOXES:  # pyright: ignore[reportUnknownArgumentType]  # JSON
            raise ToolInputError(f"At most {MAX_BOXES} boxes; pick the parts that matter most.")
        sent_w, sent_h = frame.sent
        boxes: list[Box] = []
        for raw in raw_boxes:  # pyright: ignore[reportUnknownVariableType]  # JSON from Claude
            if not isinstance(raw, Mapping):
                raise ToolInputError("Each box is {label, x1, y1, x2, y2}.")
            box: Mapping[str, Any] = raw  # pyright: ignore[reportUnknownVariableType]
            label = box.get("label")
            if not isinstance(label, str) or not label.strip():
                raise ToolInputError("Each box needs a short label.")
            label = label.strip()[:MAX_LABEL_LENGTH]
            corners = [box.get(key) for key in ("x1", "y1", "x2", "y2")]
            if not all(isinstance(c, int) and not isinstance(c, bool) for c in corners):
                raise ToolInputError("x1, y1, x2 and y2 are whole pixels.")
            x1, y1, x2, y2 = (int(c) for c in corners)  # pyright: ignore[reportArgumentType]
            left, right = sorted((x1, x2))
            top, bottom = sorted((y1, y2))
            if right <= 0 or bottom <= 0 or left >= sent_w or top >= sent_h:
                raise ToolInputError(
                    f"The box for '{label}' is outside the {sent_w}x{sent_h} image."
                )
            if right - left < 2 or bottom - top < 2:
                raise ToolInputError(f"The box for '{label}' is too small to see.")
            scaled = scale_box(
                PixelBox(x=left, y=top, w=right - left, h=bottom - top),
                sent=frame.sent,
                original=frame.original,
            )
            boxes.append(Box(label=label, x=scaled.x, y=scaled.y, w=scaled.w, h=scaled.h))
        return ToolResult(
            "Drawn on the live video. In your answer, refer to each part by its box label.",
            actions=(HighlightAction(boxes=boxes),),
        )

    return Tool(
        name="highlight",
        description=(
            "Draw labeled boxes on Sam's live video around the parts you're talking about, so "
            "he can see which one you mean: 'the 10 kΩ resistor', 'pin 1 of the 555', 'this "
            "capacitor is in backwards'. Use it whenever you refer to a specific part he'd "
            "otherwise have to hunt for. Give each box's top-left (x1, y1) and bottom-right "
            "(x2, y2) corners in pixels of the camera image you were sent; its size is in the "
            "[Kit] line. Fit each box closely around the part. Labels are 1 to 4 words. At "
            f"most {MAX_BOXES} boxes, and call it once per answer. Only when a camera frame "
            "came with the question."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "boxes": {
                    "type": "array",
                    "description": f"1 to {MAX_BOXES} boxes, most important first.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "label": {
                                "type": "string",
                                "description": "What it is, in 1 to 4 words: '10 kΩ', 'pin 1'.",
                            },
                            "x1": {"type": "integer", "description": "Left edge, in pixels."},
                            "y1": {"type": "integer", "description": "Top edge, in pixels."},
                            "x2": {"type": "integer", "description": "Right edge, in pixels."},
                            "y2": {"type": "integer", "description": "Bottom edge, in pixels."},
                        },
                        "required": ["label", "x1", "y1", "x2", "y2"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["boxes"],
            "additionalProperties": False,
        },
        run=run,
        needs_reply=False,
    )
