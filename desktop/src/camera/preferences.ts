/** Which camera Kit uses and whether it's on, kept in local storage across restarts. */

export interface CameraPreferences {
  on: boolean;
  deviceId: string | null;
}

const STORAGE_KEY = "kit.camera";
export const DEFAULT_CAMERA_PREFERENCES: CameraPreferences = { on: true, deviceId: null };

export function loadCameraPreferences(storage: Storage = localStorage): CameraPreferences {
  try {
    const parsed: unknown = JSON.parse(storage.getItem(STORAGE_KEY) ?? "null");
    if (typeof parsed === "object" && parsed !== null && "on" in parsed && "deviceId" in parsed) {
      const { on, deviceId } = parsed;
      if (typeof on === "boolean" && (deviceId === null || typeof deviceId === "string")) {
        return { on, deviceId };
      }
    }
  } catch {
    // Damaged: fall back to the defaults.
  }
  return DEFAULT_CAMERA_PREFERENCES;
}

export function saveCameraPreferences(
  preferences: CameraPreferences,
  storage: Storage = localStorage,
): void {
  storage.setItem(STORAGE_KEY, JSON.stringify(preferences));
}
