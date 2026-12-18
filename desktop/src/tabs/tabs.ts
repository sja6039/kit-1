/**
 * The tabs Kit opens beside the camera view (PRD F-3), as a pure reducer: open (or switch to
 * an already-open page), select, close. Only https:// pages open (CLAUDE.md rule 6); the
 * server checks too, and the app checks again here.
 */

export interface Tab {
  id: string;
  url: string;
  title: string;
}

export interface TabsState {
  tabs: Tab[];
  activeId: string | null;
  nextNumber: number;
}

export type TabsEvent =
  | { type: "open"; url: string; title: string }
  | { type: "select"; id: string }
  | { type: "close"; id: string };

/** Enough for a few datasheets; opening one more closes the oldest. */
export const MAX_TABS = 6;
const MAX_URL_LENGTH = 2000;
const MAX_TITLE_LENGTH = 80;

export const initialTabs: TabsState = { tabs: [], activeId: null, nextNumber: 1 };

/** The URL if it's a plain https:// page address, else null. Mirrors the server's check. */
export function safeHttpsUrl(raw: unknown): string | null {
  if (typeof raw !== "string" || raw.length > MAX_URL_LENGTH) return null;
  // The text itself must start with lowercase https:// ("HTTPS://" is refused, as on the server).
  if (!raw.startsWith("https://")) return null;
  // No spaces or control characters anywhere.
  for (const char of raw) {
    const code = char.charCodeAt(0);
    if (code <= 0x20 || code === 0x7f) return null;
  }
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    return null;
  }
  if (url.protocol !== "https:" || !url.hostname || url.username || url.password) return null;
  return raw;
}

export function tabsReducer(state: TabsState, event: TabsEvent): TabsState {
  switch (event.type) {
    case "open": {
      const url = safeHttpsUrl(event.url);
      if (!url) return state;
      const existing = state.tabs.find((tab) => tab.url === url);
      if (existing) return { ...state, activeId: existing.id };
      const tab: Tab = {
        id: `tab-${String(state.nextNumber)}`,
        url,
        title: tidyTitle(event.title, url),
      };
      const kept = state.tabs.length >= MAX_TABS ? state.tabs.slice(1) : state.tabs;
      return { tabs: [...kept, tab], activeId: tab.id, nextNumber: state.nextNumber + 1 };
    }
    case "select":
      if (!state.tabs.some((tab) => tab.id === event.id)) return state;
      return { ...state, activeId: event.id };
    case "close": {
      const index = state.tabs.findIndex((tab) => tab.id === event.id);
      if (index === -1) return state;
      const tabs = state.tabs.filter((tab) => tab.id !== event.id);
      if (state.activeId !== event.id) return { ...state, tabs };
      // Closing the active tab shows its neighbour, like a browser.
      const neighbour = tabs[Math.min(index, tabs.length - 1)] as Tab | undefined;
      return { ...state, tabs, activeId: neighbour?.id ?? null };
    }
  }
}

function tidyTitle(title: string, url: string): string {
  const trimmed = title.trim();
  if (!trimmed) return new URL(url).hostname;
  return trimmed.length > MAX_TITLE_LENGTH ? `${trimmed.slice(0, MAX_TITLE_LENGTH - 1)}…` : trimmed;
}
