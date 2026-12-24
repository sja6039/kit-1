// @vitest-environment jsdom
import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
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

describe("VideoWell boxes", () => {
  // jsdom has no layout or ResizeObserver: report a 960x540 well once observed.
  beforeEach(() => {
    globalThis.ResizeObserver = class {
      constructor(private readonly callback: ResizeObserverCallback) {}
      observe(target: Element) {
        Object.defineProperty(target, "clientWidth", { value: 960, configurable: true });
        Object.defineProperty(target, "clientHeight", { value: 540, configurable: true });
        this.callback([], this);
      }
      unobserve() {}
      disconnect() {}
    };
  });

  const pinned = {
    boxes: [
      { label: "10 kΩ", x: 960, y: 540, w: 192, h: 108 },
      { label: "pin 1", x: 0, y: 0, w: 100, h: 100 },
    ],
    frame: { width: 1920, height: 1080 },
  };

  it("puts boxes where the video really is, even when it overflows the well", async () => {
    // The bug Sam photographed: a wide well, and a video element taller than it, centred and
    // cropped. Boxes must follow the video's own box, not the well's.
    const rect = (left: number, top: number, width: number, height: number) =>
      ({ left, top, width, height }) as DOMRect;
    const rects = new Map<string, DOMRect>([
      ["MAIN", rect(100, 50, 1580, 805)],
      ["VIDEO", rect(100, 50 - 41, 1580, 1580 * (1080 / 1920))],
    ]);
    const spy = vi
      .spyOn(HTMLElement.prototype, "getBoundingClientRect")
      .mockImplementation(function (this: HTMLElement) {
        return rects.get(this.tagName) ?? rect(0, 0, 0, 0);
      });
    const centred = {
      boxes: [{ label: "U1", x: 960 - 50, y: 540 - 25, w: 100, h: 50 }],
      frame: { width: 1920, height: 1080 },
    };
    render(<VideoWell media={fakeMedia().media} pinned={centred} onClearBoxes={() => undefined} />);
    await screen.findByText("● CAMERA ON");

    const box = screen.getByText("U1").parentElement as HTMLElement;
    // The video is 1580 wide, so 1920 px of frame are 1580 px on screen; its top is 41 px
    // above the well's, which cuts it off.
    const scale = 1580 / 1920;
    expect(parseFloat(box.style.left)).toBeCloseTo(910 * scale);
    expect(parseFloat(box.style.top)).toBeCloseTo(-41 + 515 * scale);
    expect(parseFloat(box.style.width)).toBeCloseTo(100 * scale);
    spy.mockRestore();
  });

  it("draws labeled boxes over the video, scaled to the well", async () => {
    render(<VideoWell media={fakeMedia().media} pinned={pinned} onClearBoxes={() => undefined} />);
    await screen.findByText("● CAMERA ON");

    const label = screen.getByText("10 kΩ");
    const box = label.parentElement as HTMLElement;
    expect([box.style.left, box.style.top, box.style.width, box.style.height]).toEqual([
      "480px",
      "270px",
      "96px",
      "54px",
    ]);
    // A box at the top edge keeps its label inside, where it can be seen.
    expect(screen.getByText("pin 1").parentElement?.className).toContain("label-inside");
  });

  it("fades a box whose part can't be seen and says so", async () => {
    const lost = { ...pinned, boxes: [{ ...pinned.boxes[0], lost: true }] };
    render(<VideoWell media={fakeMedia().media} pinned={lost} onClearBoxes={() => undefined} />);
    await screen.findByText("● CAMERA ON");

    const label = screen.getByText("10 kΩ · LOST TRACK");
    expect(label.parentElement?.className).toContain("lost");
  });

  it("clears with the button, and shows nothing while the camera is off", async () => {
    let cleared = 0;
    render(
      <VideoWell
        media={fakeMedia().media}
        pinned={pinned}
        onClearBoxes={() => {
          cleared += 1;
        }}
      />,
    );
    await screen.findByText("● CAMERA ON");
    await userEvent.click(screen.getByRole("button", { name: "CLEAR BOXES" }));
    expect(cleared).toBe(1);

    await userEvent.click(screen.getByRole("button", { name: "CAMERA OFF" }));
    expect(screen.queryByText("10 kΩ")).toBeNull();
  });
});
