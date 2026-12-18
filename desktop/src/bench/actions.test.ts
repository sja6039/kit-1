import { describe, expect, it } from "vitest";
import type { Action } from "../api/client";
import { inRunOrder, safetyNote, tabsToOpen } from "./actions";

describe("inRunOrder", () => {
  it("puts safety first and keeps the rest in order", () => {
    const actions: Action[] = [
      { type: "open_tab", url: "https://a.example", title: "A" },
      { type: "set_timer", id: "t-1" },
      { type: "safety", message: "Unplug it first." },
    ];
    expect(inRunOrder(actions).map((action) => action.type)).toEqual([
      "safety",
      "open_tab",
      "set_timer",
    ]);
  });
});

describe("tabsToOpen", () => {
  it("keeps valid https tabs, at most two, and skips everything else", () => {
    const actions: Action[] = [
      { type: "open_tab", url: "http://insecure.example", title: "no" },
      { type: "open_tab", url: "https://a.example", title: "A" },
      { type: "highlight", boxes: [] },
      { type: "open_tab", url: "https://b.example" },
      { type: "open_tab", url: "https://c.example", title: "C" },
      { type: "something_new" },
    ];
    expect(tabsToOpen(actions)).toEqual([
      { url: "https://a.example", title: "A" },
      { url: "https://b.example", title: "" },
    ]);
  });
});

describe("safetyNote", () => {
  it("returns the first safety message, trimmed", () => {
    expect(
      safetyNote([
        { type: "open_tab", url: "https://example.com", title: "x" },
        { type: "safety", message: "  Unplug it first: there's mains voltage inside.  " },
      ]),
    ).toBe("Unplug it first: there's mains voltage inside.");
  });

  it("is null without a usable note", () => {
    expect(safetyNote([])).toBeNull();
    expect(safetyNote([{ type: "safety", message: "   " }])).toBeNull();
    expect(safetyNote([{ type: "safety", message: 42 }])).toBeNull();
    expect(safetyNote([{ type: "safety" }])).toBeNull();
  });

  it("caps a runaway message", () => {
    expect(safetyNote([{ type: "safety", message: "x".repeat(1000) }])?.length).toBe(300);
  });
});
