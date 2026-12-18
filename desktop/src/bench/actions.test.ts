import { describe, expect, it } from "vitest";
import type { Action } from "../api/client";
import { inRunOrder, tabsToOpen } from "./actions";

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
