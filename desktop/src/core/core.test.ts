import { describe, expect, it } from "vitest";
import { coreState } from "./core";

describe("coreState", () => {
  it("follows the question first, then Kit's voice", () => {
    expect(coreState("ready", false)).toBe("idle");
    expect(coreState("ready", true)).toBe("speaking");
    expect(coreState("listening", true)).toBe("listening");
    expect(coreState("thinking", false)).toBe("thinking");
  });
});
