import { describe, expect, it } from "vitest";
import {
  DEFAULT_LAYOUT,
  LAYOUT_NAMES,
  MIN_HEIGHT_PX,
  MIN_WIDTH_PX,
  WINDOW_IDS,
  isCovered,
  loadLayout,
  moved,
  place,
  presetLayout,
  raise,
  resized,
  saveLayout,
  setShown,
  snapZone,
  toggleMaximized,
  toggleShown,
  zoneRect,
} from "./layout";

const desk = { width: 1600, height: 800 };

function memoryStorage(initial: Record<string, string> = {}): Storage {
  const data = new Map(Object.entries(initial));
  return {
    get length() {
      return data.size;
    },
    clear: () => {
      data.clear();
    },
    getItem: (key) => data.get(key) ?? null,
    key: (index) => [...data.keys()][index] ?? null,
    removeItem: (key) => {
      data.delete(key);
    },
    setItem: (key, value) => {
      data.set(key, value);
    },
  };
}

describe("presets", () => {
  it.each(LAYOUT_NAMES)("%s shows the video and keeps every shown window on the desk", (name) => {
    const layout = presetLayout(name);
    expect(layout.windows.video.shown).toBe(true);
    expect(layout.preset).toBe(name);
    for (const id of WINDOW_IDS) {
      const { rect } = layout.windows[id];
      expect(rect.x).toBeGreaterThanOrEqual(0);
      expect(rect.y).toBeGreaterThanOrEqual(0);
      expect(rect.x + rect.w).toBeLessThanOrEqual(1 + 1e-9);
      expect(rect.y + rect.h).toBeLessThanOrEqual(1 + 1e-9);
    }
  });

  it.each(LAYOUT_NAMES)("%s tiles its shown windows without overlap", (name) => {
    const layout = presetLayout(name);
    for (const id of WINDOW_IDS) {
      if (layout.windows[id].shown) expect(isCovered(layout, id)).toBe(false);
    }
  });

  it("starts in the solder layout", () => {
    expect(DEFAULT_LAYOUT.preset).toBe("solder");
  });
});

describe("showing and hiding", () => {
  it("never hides the video", () => {
    expect(setShown(DEFAULT_LAYOUT, "video", false)).toBe(DEFAULT_LAYOUT);
    expect(toggleShown(DEFAULT_LAYOUT, "video").windows.video.shown).toBe(true);
  });

  it("brings a window it shows to the front", () => {
    const layout = setShown(DEFAULT_LAYOUT, "docs", true);
    expect(layout.windows.docs.shown).toBe(true);
    expect(layout.order[layout.order.length - 1]).toBe("docs");
  });

  it("hides and shows again", () => {
    const hidden = toggleShown(DEFAULT_LAYOUT, "chat");
    expect(hidden.windows.chat.shown).toBe(false);
    expect(toggleShown(hidden, "chat").windows.chat.shown).toBe(true);
  });

  it("raises without changing an already-front window", () => {
    const front = DEFAULT_LAYOUT.order[DEFAULT_LAYOUT.order.length - 1];
    expect(raise(DEFAULT_LAYOUT, front)).toBe(DEFAULT_LAYOUT);
    const raised = raise(DEFAULT_LAYOUT, "video");
    expect(raised.order[raised.order.length - 1]).toBe("video");
  });
});

describe("dragging", () => {
  const start = { x: 0.25, y: 0.25, w: 0.5, h: 0.5 };

  it("moves by the pointer's pixels, on an 8 px grid", () => {
    const rect = moved(start, 163, 37, desk);
    expect(rect.x * desk.width).toBeCloseTo(400 + 160);
    expect(rect.y * desk.height).toBeCloseTo(200 + 40);
    expect(rect.w).toBe(start.w);
  });

  it("keeps the title bar on the desk", () => {
    expect(moved(start, 0, -5000, desk).y).toBe(0);
    const right = moved(start, 99999, 0, desk);
    expect(right.x * desk.width).toBeLessThanOrEqual(desk.width - 64);
    const left = moved(start, -99999, 0, desk);
    expect((left.x + left.w) * desk.width).toBeGreaterThanOrEqual(64 - 1e-6);
  });

  it("resizes but never below the minimum size or past the desk", () => {
    const small = resized(start, -99999, -99999, desk);
    expect(small.w * desk.width).toBeCloseTo(MIN_WIDTH_PX);
    expect(small.h * desk.height).toBeCloseTo(MIN_HEIGHT_PX);
    const big = resized(start, 99999, 99999, desk);
    expect(start.x + big.w).toBeCloseTo(1);
    expect(start.y + big.h).toBeCloseTo(1);
  });

  it("does nothing before the desk has a size", () => {
    expect(moved(start, 10, 10, { width: 0, height: 0 })).toBe(start);
  });

  it("leaves the preset once Sam places a window", () => {
    expect(place(DEFAULT_LAYOUT, "chat", start).preset).toBeNull();
  });
});

describe("snapping", () => {
  it("snaps to the half by the edge the pointer was dropped on, or fills from the top", () => {
    expect(snapZone({ x: 4, y: 300 }, desk)).toBe("left");
    expect(snapZone({ x: desk.width - 2, y: 300 }, desk)).toBe("right");
    expect(snapZone({ x: 800, y: 0 }, desk)).toBe("full");
    expect(snapZone({ x: 800, y: 300 }, desk)).toBeNull();
    expect(zoneRect("left")).toEqual({ x: 0, y: 0, w: 0.5, h: 1 });
    expect(zoneRect("right")).toEqual({ x: 0.5, y: 0, w: 0.5, h: 1 });
  });

  it("maximizes and restores", () => {
    const before = DEFAULT_LAYOUT.windows.chat.rect;
    const max = toggleMaximized(DEFAULT_LAYOUT, "chat");
    expect(max.windows.chat.rect).toEqual({ x: 0, y: 0, w: 1, h: 1 });
    expect(toggleMaximized(max, "chat").windows.chat.rect).toEqual(before);
  });
});

describe("covered windows", () => {
  it("counts a hidden window, or one under another, as covered", () => {
    expect(isCovered(DEFAULT_LAYOUT, "docs")).toBe(true);
    const docs = setShown(DEFAULT_LAYOUT, "docs", true);
    expect(isCovered(docs, "docs")).toBe(false);
    expect(isCovered(raise(docs, "video"), "docs")).toBe(true);
    // The chat sits beside the floating docs window, not over it.
    expect(isCovered(raise(docs, "chat"), "docs")).toBe(false);
  });
});

describe("saving", () => {
  it("survives a save and load", () => {
    const storage = memoryStorage();
    const layout = place(presetLayout("review"), "chat", { x: 0.1, y: 0.1, w: 0.3, h: 0.3 });
    saveLayout(layout, storage);
    expect(loadLayout(storage)).toEqual(layout);
  });

  it("falls back to the default when nothing or something damaged is saved", () => {
    expect(loadLayout(memoryStorage())).toBe(DEFAULT_LAYOUT);
    expect(loadLayout(memoryStorage({ "kit.workspace": "{oops" }))).toBe(DEFAULT_LAYOUT);
  });

  it("repairs one bad window and keeps the rest", () => {
    const layout = presetLayout("research");
    const saved = JSON.parse(JSON.stringify(layout)) as typeof layout;
    saved.windows.chat.rect = { x: 5, y: -3, w: 0, h: 9 };
    saved.windows.video.shown = false;
    const loaded = loadLayout(memoryStorage({ "kit.workspace": JSON.stringify(saved) }));
    expect(loaded.windows.chat).toEqual(DEFAULT_LAYOUT.windows.chat);
    expect(loaded.windows.docs).toEqual(layout.windows.docs);
    expect(loaded.windows.video.shown).toBe(true);
    expect([...loaded.order].sort()).toEqual([...WINDOW_IDS].sort());
  });
});
