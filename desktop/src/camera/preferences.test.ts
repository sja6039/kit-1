// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from "vitest";
import {
  DEFAULT_CAMERA_PREFERENCES,
  loadCameraPreferences,
  saveCameraPreferences,
} from "./preferences";

beforeEach(() => {
  localStorage.clear();
});

describe("camera preferences", () => {
  it("default to the camera on, using the default camera", () => {
    expect(loadCameraPreferences()).toEqual({ on: true, deviceId: null });
  });

  it("round-trip through local storage", () => {
    saveCameraPreferences({ on: false, deviceId: "cam-2" });
    expect(loadCameraPreferences()).toEqual({ on: false, deviceId: "cam-2" });
  });

  it.each(["not json", '{"on":"yes","deviceId":null}', '{"deviceId":5,"on":true}', "[]"])(
    "fall back to the defaults when damaged: %s",
    (raw) => {
      localStorage.setItem("kit.camera", raw);
      expect(loadCameraPreferences()).toEqual(DEFAULT_CAMERA_PREFERENCES);
    },
  );
});
