import { describe, expect, it } from "vitest";
import { sentences } from "./sentences";

describe("sentences", () => {
  it("splits on sentence ends and keeps the why line", () => {
    expect(
      sentences(
        "Use a 220 Ω resistor. That gives about 14 mA!\n\nWhy: a red LED drops about 2 V, which leaves 3 V.",
      ),
    ).toEqual([
      "Use a 220 Ω resistor.",
      "That gives about 14 mA!",
      "Why: a red LED drops about 2 V, which leaves 3 V.",
    ]);
  });

  it("doesn't split decimals or common abbreviations", () => {
    expect(sentences("Feed it 3.3 V, e.g. from the regulator. Done?")).toEqual([
      "Feed it 3.3 V, e.g. from the regulator.",
      "Done?",
    ]);
  });

  it("keeps a last sentence without a full stop, and drops empty bits", () => {
    expect(sentences("First one. And a fragment")).toEqual(["First one.", "And a fragment"]);
    expect(sentences("  \n ... \n")).toEqual([]);
  });

  it("cuts a very long sentence at commas", () => {
    const long = `${"word ".repeat(70)}, ${"more ".repeat(70)}.`;
    const parts = sentences(long);
    expect(parts.length).toBeGreaterThan(1);
    for (const part of parts) expect(part.length).toBeLessThanOrEqual(400);
  });
});
