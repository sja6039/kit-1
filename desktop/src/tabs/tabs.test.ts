import { describe, expect, it } from "vitest";
import { initialTabs, MAX_TABS, safeHttpsUrl, tabsReducer, type TabsEvent } from "./tabs";

const run = (...events: TabsEvent[]) => events.reduce(tabsReducer, initialTabs);
const open = (url: string, title = "Page"): TabsEvent => ({ type: "open", url, title });

describe("safeHttpsUrl", () => {
  it.each(["https://www.ti.com/lit/ds/symlink/ne555.pdf", "https://example.com/a?b=c#d"])(
    "accepts %s",
    (url) => {
      expect(safeHttpsUrl(url)).toBe(url);
    },
  );

  it.each([
    "http://example.com",
    "HTTPS://example.com",
    "file:///C:/Windows/system32",
    "javascript:alert(1)",
    "https://user:pass@example.com",
    "https://exa mple.com",
    "https://example.com/\n",
    " https://example.com",
    `https://example.com/${"a".repeat(2000)}`,
    42,
    null,
  ])("refuses %s", (url) => {
    expect(safeHttpsUrl(url)).toBeNull();
  });
});

describe("tabsReducer", () => {
  it("opens a tab and makes it active", () => {
    const state = run(open("https://a.example/1", "NE555 datasheet"));
    expect(state.tabs).toEqual([
      { id: "tab-1", url: "https://a.example/1", title: "NE555 datasheet" },
    ]);
    expect(state.activeId).toBe("tab-1");
  });

  it("refuses anything that isn't https", () => {
    expect(run(open("http://a.example/1"))).toEqual(initialTabs);
  });

  it("switches to a page that's already open instead of opening it twice", () => {
    const state = run(
      open("https://a.example/1"),
      open("https://b.example/2"),
      open("https://a.example/1"),
    );
    expect(state.tabs).toHaveLength(2);
    expect(state.activeId).toBe("tab-1");
  });

  it("closes the oldest tab past the limit", () => {
    const events = Array.from({ length: MAX_TABS + 1 }, (_, n) =>
      open(`https://a.example/${String(n)}`),
    );
    const state = run(...events);
    expect(state.tabs).toHaveLength(MAX_TABS);
    expect(state.tabs[0].url).toBe("https://a.example/1");
  });

  it("closing the active tab shows its neighbour; closing the last leaves none", () => {
    let state = run(
      open("https://a.example/1"),
      open("https://a.example/2"),
      open("https://a.example/3"),
    );
    state = tabsReducer(state, { type: "select", id: "tab-2" });
    state = tabsReducer(state, { type: "close", id: "tab-2" });
    expect(state.activeId).toBe("tab-3");
    state = tabsReducer(state, { type: "close", id: "tab-3" });
    expect(state.activeId).toBe("tab-1");
    state = tabsReducer(state, { type: "close", id: "tab-1" });
    expect(state).toMatchObject({ tabs: [], activeId: null });
  });

  it("closing another tab keeps the active one", () => {
    const state = tabsReducer(run(open("https://a.example/1"), open("https://a.example/2")), {
      type: "close",
      id: "tab-1",
    });
    expect(state.activeId).toBe("tab-2");
  });

  it("names an untitled tab after its site and shortens long titles", () => {
    expect(run(open("https://www.ti.com/x", "  ")).tabs[0].title).toBe("www.ti.com");
    expect(run(open("https://a.example/", "x".repeat(200))).tabs[0].title).toHaveLength(80);
  });

  it("ignores unknown tab ids", () => {
    const state = run(open("https://a.example/1"));
    expect(tabsReducer(state, { type: "select", id: "nope" })).toBe(state);
    expect(tabsReducer(state, { type: "close", id: "nope" })).toBe(state);
  });
});
