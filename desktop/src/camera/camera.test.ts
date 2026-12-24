import { describe, expect, it } from "vitest";
import {
  cameraConstraints,
  captureFrame,
  grabFrame,
  listCameras,
  rescaleJpeg,
  stopCamera,
} from "./camera";

const device = (kind: MediaDeviceKind, deviceId: string, label = ""): MediaDeviceInfo => ({
  kind,
  deviceId,
  label,
  groupId: "g",
  toJSON: () => ({}),
});

describe("listCameras", () => {
  it("keeps video inputs and names unlabelled ones", async () => {
    const media = {
      enumerateDevices: () =>
        Promise.resolve([
          device("audioinput", "mic"),
          device("videoinput", "a", "Desk cam"),
          device("videoinput", "b"),
        ]),
    };
    expect(await listCameras(media)).toEqual([
      { deviceId: "a", label: "Desk cam" },
      { deviceId: "b", label: "Camera 2" },
    ]);
  });
});

describe("cameraConstraints", () => {
  it("asks for full HD video and no audio, from the chosen camera", () => {
    expect(cameraConstraints("cam-1")).toEqual({
      audio: false,
      video: {
        deviceId: { exact: "cam-1" },
        width: { ideal: 1920 },
        height: { ideal: 1080 },
        frameRate: { ideal: 30 },
      },
    });
    expect(cameraConstraints(null).video).not.toHaveProperty("deviceId");
  });
});

describe("stopCamera", () => {
  it("stops every track, which turns the camera light off", () => {
    const stopped: string[] = [];
    const track = (id: string) => ({ stop: () => stopped.push(id) }) as unknown as MediaStreamTrack;
    stopCamera({ getTracks: () => [track("v1"), track("v2")] } as unknown as MediaStream);
    expect(stopped).toEqual(["v1", "v2"]);
  });
});

describe("captureFrame", () => {
  function fakeVideo(width: number, height: number, readyState = 4) {
    return { videoWidth: width, videoHeight: height, readyState } as HTMLVideoElement;
  }

  function fakeCanvas(jpeg: Uint8Array | null) {
    const drawn: unknown[][] = [];
    const canvas = {
      width: 0,
      height: 0,
      getContext: () => ({ drawImage: (...args: unknown[]) => drawn.push(args) }),
      toBlob: (done: (blob: Blob | null) => void, type: string) => {
        done(jpeg ? new Blob([jpeg as BlobPart], { type }) : null);
      },
    };
    return { canvas: canvas as unknown as HTMLCanvasElement, drawn, raw: canvas };
  }

  it("draws the frame at the camera's full size and returns JPEG bytes with the size", async () => {
    const { canvas, drawn, raw } = fakeCanvas(new Uint8Array([0xff, 0xd8, 0xff, 0xd9]));
    const video = fakeVideo(1920, 1080);

    const frame = await captureFrame(video, () => canvas);

    expect(frame).toEqual({
      jpeg: new Uint8Array([0xff, 0xd8, 0xff, 0xd9]),
      width: 1920,
      height: 1080,
    });
    expect([raw.width, raw.height]).toEqual([1920, 1080]);
    expect(drawn).toEqual([[video, 0, 0, 1920, 1080]]);
  });

  it("returns null before the video has a frame", async () => {
    const { canvas } = fakeCanvas(new Uint8Array([1]));
    expect(await captureFrame(fakeVideo(0, 0, 0), () => canvas)).toBeNull();
    expect(await captureFrame(fakeVideo(1920, 1080, 1), () => canvas)).toBeNull();
  });

  it("returns null when encoding fails", async () => {
    const { canvas } = fakeCanvas(null);
    expect(await captureFrame(fakeVideo(640, 480), () => canvas)).toBeNull();
  });

  it("grabs tracking frames scaled to the size asked for", async () => {
    const { canvas, drawn, raw } = fakeCanvas(new Uint8Array([0xff, 0xd8]));
    const video = fakeVideo(1920, 1080);

    const jpeg = await grabFrame(video, { width: 1280, height: 720 }, () => canvas);

    expect(jpeg).toEqual(new Uint8Array([0xff, 0xd8]));
    expect([raw.width, raw.height]).toEqual([1280, 720]);
    expect(drawn).toEqual([[video, 0, 0, 1280, 720]]);
    expect(await grabFrame(fakeVideo(0, 0, 0), { width: 1, height: 1 }, () => canvas)).toBeNull();
  });

  it("redraws a captured JPEG at the tracking size and frees the decoded image", async () => {
    const { canvas, drawn, raw } = fakeCanvas(new Uint8Array([7]));
    let closed = false;
    const bitmap = {
      close: () => {
        closed = true;
      },
    } as unknown as ImageBitmap;

    const jpeg = await rescaleJpeg(
      new Uint8Array([0xff, 0xd8, 0xff, 0xd9]),
      { width: 640, height: 360 },
      () => canvas,
      () => Promise.resolve(bitmap),
    );

    expect(jpeg).toEqual(new Uint8Array([7]));
    expect([raw.width, raw.height]).toEqual([640, 360]);
    expect(drawn).toEqual([[bitmap, 0, 0, 640, 360]]);
    expect(closed).toBe(true);
  });
});
