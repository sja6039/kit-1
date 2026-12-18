/** Whether Kit speaks its answers (PRD F-5 mute toggle), kept across restarts. */
const STORAGE_KEY = "kit.muted";

export function loadMuted(storage: Storage = localStorage): boolean {
  return storage.getItem(STORAGE_KEY) === "true";
}

export function saveMuted(muted: boolean, storage: Storage = localStorage): void {
  storage.setItem(STORAGE_KEY, String(muted));
}
