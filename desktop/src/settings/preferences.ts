/**
 * Sam's preferences (M4-04), kept in local storage across restarts. The camera and mute keep
 * their own keys (camera/preferences.ts, speech/mute.ts) from before this screen existed.
 */
import { DEFAULT_HOTKEY, hotkeyById } from "../ptt/hotkey";

/** "server" sends no effort, so the server's KIT_CLAUDE_EFFORT applies. */
export type Effort = "server" | "low" | "medium" | "high";
export const EFFORTS: readonly Effort[] = ["server", "low", "medium", "high"];

export interface Preferences {
  hotkeyId: string;
  /** Whether Kit reads out the "Why:" line, or only shows it. */
  speakWhy: boolean;
  effort: Effort;
}

export const DEFAULT_PREFERENCES: Preferences = {
  hotkeyId: DEFAULT_HOTKEY.id,
  speakWhy: true,
  effort: "server",
};

const STORAGE_KEY = "kit.preferences";

/** Saved preferences; anything missing or damaged falls back to its default, one by one. */
export function loadPreferences(storage: Storage = localStorage): Preferences {
  let saved: Record<string, unknown> = {};
  try {
    const parsed: unknown = JSON.parse(storage.getItem(STORAGE_KEY) ?? "{}");
    if (typeof parsed === "object" && parsed !== null) saved = parsed as Record<string, unknown>;
  } catch {
    // Damaged: the defaults.
  }
  const { hotkeyId, speakWhy, effort } = saved;
  return {
    hotkeyId:
      typeof hotkeyId === "string" && hotkeyById(hotkeyId)
        ? hotkeyId
        : DEFAULT_PREFERENCES.hotkeyId,
    speakWhy: typeof speakWhy === "boolean" ? speakWhy : DEFAULT_PREFERENCES.speakWhy,
    effort: EFFORTS.includes(effort as Effort) ? (effort as Effort) : DEFAULT_PREFERENCES.effort,
  };
}

export function savePreferences(preferences: Preferences, storage: Storage = localStorage): void {
  storage.setItem(STORAGE_KEY, JSON.stringify(preferences));
}
