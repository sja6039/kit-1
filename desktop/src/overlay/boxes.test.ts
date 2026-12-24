import { describe, expect, it } from "vitest";
import { highlightBoxes, MAX_BOXES, placeBoxes } from "./boxes";

describe("highlightBoxes", () => {
  it("takes the first highlight action's boxes", () => {
    expect(
      highlightBoxes([
        { type: "safety", message: "x" },
        { type: "highlight", boxes: [{ label: "10 kΩ", x: 412, y: 188, w: 96, h: 40 }] },
        { type: "highlight", boxes: [{ label: "second", x: 0, y: 0, w: 1, h: 1 }] },
      ]),
    ).toEqual([{ label: "10 kΩ", x: 412, y: 188, w: 96, h: 40 }]);
  });

  it("drops malformed boxes and keeps the rest", () => {
    expect(
      highlightBoxes([
        {
          type: "highlight",
          boxes: [
            null,
            "box",
            { label: 5, x: 0, y: 0, w: 10, h: 10 },
            { label: "nan", x: Number.NaN, y: 0, w: 10, h: 10 },
            { label: "flat", x: 0, y: 0, w: 0, h: 10 },
            { label: "negative", x: -1, y: 0, w: 10, h: 10 },
            { label: "ok", x: 1, y: 2, w: 3, h: 4 },
          ],
        },
      ]),
    ).toEqual([{ label: "ok", x: 1, y: 2, w: 3, h: 4 }]);
  });

  it("is empty without a usable action, and caps the count", () => {
    expect(highlightBoxes([])).toEqual([]);
    expect(highlightBoxes([{ type: "highlight", boxes: "nope" }])).toEqual([]);
    const many = Array.from({ length: 9 }, (_, n) => ({
      label: String(n),
      x: n,
      y: 0,
      w: 5,
      h: 5,
    }));
    expect(highlightBoxes([{ type: "highlight", boxes: many }])).toHaveLength(MAX_BOXES);
  });
});

describe("placeBoxes", () => {
  const frame = { width: 1920, height: 1080 };
  const box = { label: "R1", x: 960, y: 540, w: 192, h: 108 };

  it("scales straight across when the element has the frame's shape", () => {
    expect(placeBoxes({ boxes: [box], frame }, { width: 960, height: 540 })).toEqual([
      { label: "R1", left: 480, top: 270, width: 96, height: 54, lost: false },
    ]);
  });

  it("allows for bars above and below in a tall element", () => {
    // 960 wide shows the frame 540 tall, centred in 740: 100 px bars.
    expect(placeBoxes({ boxes: [box], frame }, { width: 960, height: 740 })).toEqual([
      { label: "R1", left: 480, top: 370, width: 96, height: 54, lost: false },
    ]);
  });

  it("allows for bars at the sides in a wide element", () => {
    // 540 tall shows the frame 960 wide, centred in 1160: 100 px bars.
    expect(placeBoxes({ boxes: [box], frame }, { width: 1160, height: 540 })).toEqual([
      { label: "R1", left: 580, top: 270, width: 96, height: 54, lost: false },
    ]);
  });

  it("places nothing before the element has a size", () => {
    expect(placeBoxes({ boxes: [box], frame }, { width: 0, height: 0 })).toEqual([]);
  });
});
