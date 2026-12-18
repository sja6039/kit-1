/**
 * Where the Kit server is and the shared token. Kept in the app's local storage on this PC.
 * The token isn't the Claude API key: that never leaves the server (CLAUDE.md rule 1).
 */

export interface Settings {
  serverUrl: string;
  token: string;
}

export const DEFAULT_PORT = 8700;
const STORAGE_KEY = "kit.settings";

/** "192.168.1.50" → "http://192.168.1.50:8700"; keeps an explicit scheme and port. */
export function normalizeServerUrl(input: string): string {
  const trimmed = input.trim().replace(/\/+$/, "");
  if (!trimmed) throw new Error("Enter the Kit server's address, like 192.168.1.50.");
  const withScheme = /^https?:\/\//i.test(trimmed) ? trimmed : `http://${trimmed}`;
  let url: URL;
  try {
    url = new URL(withScheme);
  } catch {
    throw new Error(`"${input.trim()}" isn't an address. Try something like 192.168.1.50.`);
  }
  if (url.pathname !== "/" || url.search || url.hash) {
    throw new Error("Enter just the server's address, without a path.");
  }
  if (!url.port) url.port = String(DEFAULT_PORT);
  return url.origin;
}

export function loadSettings(storage: Storage = localStorage): Settings | null {
  const raw = storage.getItem(STORAGE_KEY);
  if (!raw) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    if (
      typeof parsed === "object" &&
      parsed !== null &&
      "serverUrl" in parsed &&
      "token" in parsed &&
      typeof parsed.serverUrl === "string" &&
      typeof parsed.token === "string"
    ) {
      return { serverUrl: parsed.serverUrl, token: parsed.token };
    }
  } catch {
    // Damaged settings: ask again rather than crash.
  }
  return null;
}

export function saveSettings(settings: Settings, storage: Storage = localStorage): void {
  storage.setItem(STORAGE_KEY, JSON.stringify(settings));
}
