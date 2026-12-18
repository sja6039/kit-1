/**
 * What the app does with an answer's actions (docs/calling-kit.md, Actions): `safety` first,
 * then the rest in order; at most two tabs per answer; unknown types skipped, so a newer
 * server works with an older app.
 */
import type { Action } from "../api/client";
import { safeHttpsUrl } from "../tabs/tabs";

export const MAX_TABS_PER_ANSWER = 2;

export interface OpenTab {
  url: string;
  title: string;
}

/** Safety notes first, everything else in the order the server sent it. */
export function inRunOrder(actions: readonly Action[]): Action[] {
  return [
    ...actions.filter((action) => action.type === "safety"),
    ...actions.filter((action) => action.type !== "safety"),
  ];
}

/** The answer's safety note (at most one is sent), trimmed and capped; null when there's none. */
export function safetyNote(actions: readonly Action[]): string | null {
  for (const action of actions) {
    if (action.type !== "safety" || typeof action.message !== "string") continue;
    const message = action.message.trim().slice(0, MAX_SAFETY_CHARACTERS);
    if (message) return message;
  }
  return null;
}

/** One short sentence is asked for; this only stops a runaway message filling the screen. */
const MAX_SAFETY_CHARACTERS = 300;

/** The valid open_tab actions, at most two, in order. Anything else about them is dropped. */
export function tabsToOpen(actions: readonly Action[]): OpenTab[] {
  const tabs: OpenTab[] = [];
  for (const action of inRunOrder(actions)) {
    if (action.type !== "open_tab") continue;
    const url = safeHttpsUrl(action.url);
    if (!url) continue;
    tabs.push({ url, title: typeof action.title === "string" ? action.title : "" });
    if (tabs.length === MAX_TABS_PER_ANSWER) break;
  }
  return tabs;
}
