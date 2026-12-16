import { describe, expect, it } from "vitest";
import { contrastRatio } from "./contrast";

describe("contrastRatio", () => {
  it("is 21 for black on white, either way round", () => {
    expect(contrastRatio("#000000", "#ffffff")).toBeCloseTo(21, 5);
    expect(contrastRatio("#ffffff", "#000000")).toBeCloseTo(21, 5);
  });

  it("is 1 for a color on itself", () => {
    expect(contrastRatio("#7f7f7f", "#7f7f7f")).toBeCloseTo(1, 5);
  });

  it("matches a known reference value", () => {
    // #767676 on white is the classic "just passes 4.5:1" grey.
    expect(contrastRatio("#767676", "#ffffff")).toBeCloseTo(4.54, 2);
  });

  it("rejects colors that aren't six-digit hex", () => {
    expect(() => contrastRatio("red", "#ffffff")).toThrow(
      'Expected a color like #1a2b3c, got "red".',
    );
  });
});
