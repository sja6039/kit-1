// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { loadMuted, saveMuted } from "./mute";

describe("mute", () => {
  it("is off until turned on, and remembers", () => {
    localStorage.clear();
    expect(loadMuted()).toBe(false);
    saveMuted(true);
    expect(loadMuted()).toBe(true);
    saveMuted(false);
    expect(loadMuted()).toBe(false);
  });
});
