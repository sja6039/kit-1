// @vitest-environment jsdom
import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef } from "react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { VideoWell, type VideoWellHandle } from "./VideoWell";

afterEach(cleanup);
beforeEach(() => {
  localStorage.clear();
});

function fakeMedia(options: { fail?: (deviceId: string | null) => string | null } = {}) {
  const opened: (string | null)[] = [];
  let stopped = 0;
  const media = {
    getUserMedia: (constraints?: MediaStreamConstraints) => {
      const video = constraints?.video as { deviceId?: { exact: string } };
      const deviceId = video.deviceId?.exact ?? null;
      opened.push(deviceId);
      const failure = options.fail?.(deviceId);
      if (failure) return Promise.reject(new DOMException("no", failure));
      const track = {
        stop: () => {
          stopped += 1;
        },
      };
      return Promise.resolve({ getTracks: () => [track] } as unknown as MediaStream);
    },
    enumerateDevices: () =>
      Promise.resolve([
        { kind: "videoinput", deviceId: "a", label: "Desk cam" },
        { kind: "videoinput", deviceId: "b", label: "Laptop cam" },
      ] as MediaDeviceInfo[]),
  };
  return { media, opened, stopped: () => stopped };
}

describe("VideoWell", () => {
  it("starts the camera, shows the indicator, and lets Sam pick a camera", async () => {
    const { media, opened } = fakeMedia();
    render(<VideoWell media={media} />);

    expect(await screen.findByText("● CAMERA ON")).toBeTruthy();
    await userEvent.selectOptions(screen.getByLabelText("Camera"), "b");

    expect(opened).toEqual([null, "b"]);
    expect(JSON.parse(localStorage.getItem("kit.camera") ?? "")).toEqual({
      on: true,
      deviceId: "b",
    });
  });

  it("turns off: stops the camera, hides the indicator, and offers no frame", async () => {
    const { media, stopped } = fakeMedia();
    const handle = createRef<VideoWellHandle>();
    render(<VideoWell ref={handle} media={media} />);
    await screen.findByText("● CAMERA ON");

    await userEvent.click(screen.getByRole("button", { name: "CAMERA OFF" }));

    expect(stopped()).toBe(1);
    expect(screen.queryByText("● CAMERA ON")).toBeNull();
    expect(screen.getByText(/CAMERA OFF\. KIT ANSWERS WITHOUT SEEING THE DESK/)).toBeTruthy();
    expect(await handle.current?.captureFrame()).toBeNull();
    expect(localStorage.getItem("kit.camera")).toBe(JSON.stringify({ on: false, deviceId: null }));
  });

  it("stays off after a restart when Sam turned it off", () => {
    localStorage.setItem("kit.camera", JSON.stringify({ on: false, deviceId: null }));
    const { media, opened } = fakeMedia();
    render(<VideoWell media={media} />);
    expect(opened).toEqual([]);
    expect(screen.getByRole("button", { name: "CAMERA ON" })).toBeTruthy();
  });

  it("says what to do when Windows blocks the camera", async () => {
    const { media } = fakeMedia({ fail: () => "NotAllowedError" });
    render(<VideoWell media={media} />);
    expect(await screen.findByText(/ALLOW IT IN WINDOWS SETTINGS/)).toBeTruthy();
  });

  it("falls back to the default camera when the saved one is unplugged", async () => {
    localStorage.setItem("kit.camera", JSON.stringify({ on: true, deviceId: "gone" }));
    const { media, opened } = fakeMedia({
      fail: (id) => (id === "gone" ? "OverconstrainedError" : null),
    });
    render(<VideoWell media={media} />);

    expect(await screen.findByText("● CAMERA ON")).toBeTruthy();
    await act(() => Promise.resolve());
    expect(opened).toEqual(["gone", null]);
  });
});
