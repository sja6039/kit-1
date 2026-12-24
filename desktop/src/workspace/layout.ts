/**
 * Kit's desktop of windows (M4-08): where each window sits, which are shown, and which is in
 * front, as pure functions so dragging, snapping and saved layouts are all tested.
 *
 * Rects are fractions of the desk area (0 to 1), not pixels, so a layout still fits when the
 * monitor, the window size or full screen (F11) changes.
 */

export type WindowId = "video" | "chat" | "docs" | "notes" | "history" | "timers";
export const WINDOW_IDS: readonly WindowId[] = [
  "video",
  "chat",
  "docs",
  "notes",
  "history",
  "timers",
];

export type LayoutName = "solder" | "research" | "review";
export const LAYOUT_NAMES: readonly LayoutName[] = ["solder", "research", "review"];

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface WindowState {
  rect: Rect;
  shown: boolean;
  /** The rect to go back to when un-maximizing; null when not maximized. */
  restore: Rect | null;
}

export interface Layout {
  windows: Record<WindowId, WindowState>;
  /** Back to front: the last one is drawn on top. */
  order: WindowId[];
  /** The saved layout this matches, until Sam moves something. */
  preset: LayoutName | null;
}

export interface Size {
  width: number;
  height: number;
}

/** Windows land on an 8 px grid, so edges line up without fiddling. */
export const GRID_PX = 8;
/** Small enough to tuck a timer list away, big enough to keep the title bar usable. */
export const MIN_WIDTH_PX = 240;
export const MIN_HEIGHT_PX = 140;
/** A dragged window always keeps this much of its title bar on the desk, so it can't be lost. */
const KEEP_VISIBLE_PX = 64;
/** Dropping with the pointer this close to an edge snaps the window to that edge. */
export const SNAP_EDGE_PX = 16;

const FULL: Rect = { x: 0, y: 0, w: 1, h: 1 };
/** Where a window opens when the saved layout hides it and Sam shows it from the taskbar. */
const FLOATING: Record<WindowId, Rect> = {
  video: { x: 0.05, y: 0.05, w: 0.6, h: 0.7 },
  chat: { x: 0.6, y: 0.05, w: 0.35, h: 0.85 },
  docs: { x: 0.1, y: 0.06, w: 0.5, h: 0.88 },
  notes: { x: 0.3, y: 0.15, w: 0.34, h: 0.6 },
  history: { x: 0.36, y: 0.1, w: 0.34, h: 0.7 },
  timers: { x: 0.04, y: 0.6, w: 0.26, h: 0.3 },
};

/** The three saved layouts, as on the redesign mockup. Windows not listed are hidden. */
const PRESETS: Record<LayoutName, Partial<Record<WindowId, Rect>>> = {
  // Hands-on work: a big video, the chat beside it, timers and notes at a glance.
  solder: {
    video: { x: 0, y: 0, w: 0.66, h: 0.76 },
    chat: { x: 0.66, y: 0, w: 0.34, h: 1 },
    timers: { x: 0, y: 0.76, w: 0.33, h: 0.24 },
    notes: { x: 0.33, y: 0.76, w: 0.33, h: 0.24 },
  },
  // Reading a datasheet beside the chat, with the desk still in view.
  research: {
    docs: { x: 0, y: 0, w: 0.5, h: 1 },
    chat: { x: 0.5, y: 0, w: 0.5, h: 0.58 },
    video: { x: 0.5, y: 0.58, w: 0.5, h: 0.42 },
  },
  // Looking back over a project's notes and questions.
  review: {
    video: { x: 0, y: 0, w: 0.4, h: 0.48 },
    notes: { x: 0, y: 0.48, w: 0.4, h: 0.52 },
    history: { x: 0.4, y: 0, w: 0.3, h: 1 },
    chat: { x: 0.7, y: 0, w: 0.3, h: 1 },
  },
};

export function presetLayout(name: LayoutName): Layout {
  const windows = {} as Record<WindowId, WindowState>;
  for (const id of WINDOW_IDS) {
    const rect = PRESETS[name][id];
    windows[id] = { rect: rect ?? FLOATING[id], shown: rect !== undefined, restore: null };
  }
  return { windows, order: [...WINDOW_IDS], preset: name };
}

export const DEFAULT_LAYOUT: Layout = presetLayout("solder");

/** Brings a window to the front (on click, focus, or when it's shown). */
export function raise(layout: Layout, id: WindowId): Layout {
  if (layout.order[layout.order.length - 1] === id) return layout;
  return { ...layout, order: [...layout.order.filter((other) => other !== id), id] };
}

/** Shows or hides a window. The video can never be hidden: the desk stays on screen (F-2). */
export function setShown(layout: Layout, id: WindowId, shown: boolean): Layout {
  if (id === "video" && !shown) return layout;
  if (layout.windows[id].shown === shown) return shown ? raise(layout, id) : layout;
  const next = update(layout, id, { shown });
  return shown ? raise(next, id) : next;
}

export function toggleShown(layout: Layout, id: WindowId): Layout {
  return setShown(layout, id, !layout.windows[id].shown);
}

/** Fills the desk with a window, or puts it back where it was. */
export function toggleMaximized(layout: Layout, id: WindowId): Layout {
  const window = layout.windows[id];
  const next = window.restore
    ? update(layout, id, { rect: window.restore, restore: null })
    : update(layout, id, { rect: FULL, restore: window.rect });
  return raise(next, id);
}

/** `start` moved by a pointer delta in pixels, on the grid and kept reachable on the desk. */
export function moved(start: Rect, dx: number, dy: number, desk: Size): Rect {
  if (desk.width <= 0 || desk.height <= 0) return start;
  const keepX = Math.min(KEEP_VISIBLE_PX / desk.width, start.w);
  const x = clamp(snapToGrid(start.x + dx / desk.width, desk.width), keepX - start.w, 1 - keepX);
  // The title bar never goes above the desk, where it couldn't be grabbed again.
  const y = clamp(
    snapToGrid(start.y + dy / desk.height, desk.height),
    0,
    1 - KEEP_VISIBLE_PX / desk.height,
  );
  return { ...start, x, y };
}

/** `start` resized from its bottom-right corner by a pointer delta in pixels. */
export function resized(start: Rect, dx: number, dy: number, desk: Size): Rect {
  if (desk.width <= 0 || desk.height <= 0) return start;
  const minW = Math.min(MIN_WIDTH_PX / desk.width, 1);
  const minH = Math.min(MIN_HEIGHT_PX / desk.height, 1);
  const w = clamp(snapToGrid(start.w + dx / desk.width, desk.width), minW, 1 - start.x);
  const h = clamp(snapToGrid(start.h + dy / desk.height, desk.height), minH, 1 - start.y);
  return { ...start, w: Math.max(w, minW), h: Math.max(h, minH) };
}

export type SnapZone = "left" | "right" | "full";

/** Which edge a window dropped with the pointer at `point` (desk pixels) snaps to, if any. */
export function snapZone(point: { x: number; y: number }, desk: Size): SnapZone | null {
  if (point.x <= SNAP_EDGE_PX) return "left";
  if (point.x >= desk.width - SNAP_EDGE_PX) return "right";
  if (point.y <= SNAP_EDGE_PX / 2) return "full";
  return null;
}

export function zoneRect(zone: SnapZone): Rect {
  if (zone === "left") return { x: 0, y: 0, w: 0.5, h: 1 };
  if (zone === "right") return { x: 0.5, y: 0, w: 0.5, h: 1 };
  return FULL;
}

/** Puts a window at `rect` after Sam moves it, so the layout no longer matches a preset. */
export function place(layout: Layout, id: WindowId, rect: Rect): Layout {
  return { ...update(layout, id, { rect, restore: null }), preset: null };
}

/**
 * Whether a window is hidden or partly under a window in front of it. The docs window holds
 * native browser panes, which draw above everything in the app, so they hide while covered.
 */
export function isCovered(layout: Layout, id: WindowId): boolean {
  const window = layout.windows[id];
  if (!window.shown) return true;
  const above = layout.order.slice(layout.order.indexOf(id) + 1);
  return above.some((other) => {
    const o = layout.windows[other];
    return o.shown && overlaps(o.rect, window.rect);
  });
}

const STORAGE_KEY = "kit.workspace";

/** The saved layout; anything missing or damaged falls back to the default layout. */
export function loadLayout(storage: Storage = localStorage): Layout {
  try {
    const parsed: unknown = JSON.parse(storage.getItem(STORAGE_KEY) ?? "null");
    return parsed === null ? DEFAULT_LAYOUT : validLayout(parsed);
  } catch {
    return DEFAULT_LAYOUT;
  }
}

export function saveLayout(layout: Layout, storage: Storage = localStorage): void {
  storage.setItem(STORAGE_KEY, JSON.stringify(layout));
}

function validLayout(value: unknown): Layout {
  if (typeof value !== "object" || value === null) return DEFAULT_LAYOUT;
  const saved = value as Partial<Layout>;
  const windows = {} as Record<WindowId, WindowState>;
  for (const id of WINDOW_IDS) {
    const window = saved.windows?.[id];
    const rect = validRect(window?.rect);
    windows[id] = rect
      ? {
          rect,
          // The video is always shown, whatever was saved.
          shown: id === "video" || window?.shown === true,
          restore: validRect(window?.restore) ?? null,
        }
      : DEFAULT_LAYOUT.windows[id];
  }
  const order = Array.isArray(saved.order)
    ? saved.order.filter((id): id is WindowId => WINDOW_IDS.includes(id))
    : [];
  const complete = [...WINDOW_IDS.filter((id) => !order.includes(id)), ...new Set(order)];
  const preset = LAYOUT_NAMES.includes(saved.preset as LayoutName)
    ? (saved.preset as LayoutName)
    : null;
  return { windows, order: complete, preset };
}

function validRect(value: unknown): Rect | null {
  if (typeof value !== "object" || value === null) return null;
  const { x, y, w, h } = value as Partial<Rect>;
  const numbers = [x, y, w, h];
  if (!numbers.every((n) => typeof n === "number" && Number.isFinite(n))) return null;
  const rect = { x, y, w, h } as Rect;
  // A window from another screen size must still be on this desk and big enough to grab.
  if (rect.w <= 0.05 || rect.h <= 0.05 || rect.w > 1 || rect.h > 1) return null;
  if (rect.x < -rect.w + 0.05 || rect.x > 0.95 || rect.y < 0 || rect.y > 0.95) return null;
  return rect;
}

function update(layout: Layout, id: WindowId, patch: Partial<WindowState>): Layout {
  return { ...layout, windows: { ...layout.windows, [id]: { ...layout.windows[id], ...patch } } };
}

function overlaps(a: Rect, b: Rect): boolean {
  // A hair of tolerance: windows that only share an edge don't cover each other.
  const e = 0.001;
  return a.x < b.x + b.w - e && b.x < a.x + a.w - e && a.y < b.y + b.h - e && b.y < a.y + a.h - e;
}

function snapToGrid(fraction: number, pixels: number): number {
  return (Math.round((fraction * pixels) / GRID_PX) * GRID_PX) / pixels;
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}
