import { describe, expect, it } from "vitest";
import { loadSettings, normalizeServerUrl, saveSettings } from "./settings";

class MemoryStorage implements Storage {
  private values = new Map<string, string>();
  get length() {
    return this.values.size;
  }
  clear() {
    this.values.clear();
  }
  getItem(key: string) {
    return this.values.get(key) ?? null;
  }
  key(index: number) {
    return [...this.values.keys()][index] ?? null;
  }
  removeItem(key: string) {
    this.values.delete(key);
  }
  setItem(key: string, value: string) {
    this.values.set(key, value);
  }
}

describe("normalizeServerUrl", () => {
  it.each([
    ["192.168.1.50", "http://192.168.1.50:8700"],
    ["kit-server", "http://kit-server:8700"],
    ["  http://kit:9000/ ", "http://kit:9000"],
    ["https://kit.home", "https://kit.home:8700"],
  ])("%s → %s", (input, expected) => {
    expect(normalizeServerUrl(input)).toBe(expected);
  });

  it.each([
    ["", /Enter the Kit server's address/],
    ["http://kit/ask", /without a path/],
    ["http://[bad", /isn't an address/],
  ])("refuses %j", (input, message) => {
    expect(() => normalizeServerUrl(input)).toThrow(message);
  });
});

describe("loadSettings and saveSettings", () => {
  it("round-trips", () => {
    const storage = new MemoryStorage();
    saveSettings({ serverUrl: "http://kit:8700", token: "made-up" }, storage);

    expect(loadSettings(storage)).toEqual({ serverUrl: "http://kit:8700", token: "made-up" });
  });

  it("returns null when nothing is saved or it's damaged", () => {
    const storage = new MemoryStorage();
    expect(loadSettings(storage)).toBeNull();

    storage.setItem("kit.settings", "{not json");
    expect(loadSettings(storage)).toBeNull();

    storage.setItem("kit.settings", JSON.stringify({ serverUrl: 1 }));
    expect(loadSettings(storage)).toBeNull();
  });
});
