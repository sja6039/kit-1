import { describe, expect, it } from "vitest";
import { DEFAULT_PREFERENCES, loadPreferences, savePreferences } from "./preferences";

function memoryStorage(): Storage {
  const items = new Map<string, string>();
  return {
    get length() {
      return items.size;
    },
    clear: () => {
      items.clear();
    },
    getItem: (key) => items.get(key) ?? null,
    key: (index) => [...items.keys()][index] ?? null,
    removeItem: (key) => {
      items.delete(key);
    },
    setItem: (key, value) => {
      items.set(key, value);
    },
  };
}

describe("preferences", () => {
  it("defaults on first run: the usual hotkey, the why spoken, the server's effort", () => {
    expect(loadPreferences(memoryStorage())).toEqual({
      hotkeyId: "ctrl-shift-space",
      speakWhy: true,
      effort: "server",
    });
  });

  it("survives a restart", () => {
    const storage = memoryStorage();
    savePreferences({ hotkeyId: "f9", speakWhy: false, effort: "high" }, storage);
    expect(loadPreferences(storage)).toEqual({ hotkeyId: "f9", speakWhy: false, effort: "high" });
  });

  it("falls back one setting at a time when saved values are damaged or unknown", () => {
    const storage = memoryStorage();
    storage.setItem(
      "kit.preferences",
      JSON.stringify({ hotkeyId: "ctrl-q", speakWhy: false, effort: "max" }),
    );
    expect(loadPreferences(storage)).toEqual({ ...DEFAULT_PREFERENCES, speakWhy: false });

    storage.setItem("kit.preferences", "{not json");
    expect(loadPreferences(storage)).toEqual(DEFAULT_PREFERENCES);
  });
});
