import { describe, expect, it, vi } from "vitest";
import type { PinnedBoxes } from "./boxes";
import {
  MIN_FRAME_GAP_MS,
  TrackSession,
  applyTracked,
  readReply,
  toTrackBoxes,
  trackSize,
  trackUrl,
  type SocketLike,
  type TrackedBox,
} from "./track";

describe("trackSize", () => {
  it("scales a full HD frame to 1280x720", () => {
    expect(trackSize({ width: 1920, height: 1080 })).toEqual({
      width: 1280,
      height: 720,
      scale: 2 / 3,
    });
  });

  it("keeps a frame that already fits, and the shape of a 4:3 one", () => {
    expect(trackSize({ width: 640, height: 480 })).toEqual({ width: 640, height: 480, scale: 1 });
    expect(trackSize({ width: 1600, height: 1200 })).toEqual({
      width: 960,
      height: 720,
      scale: 0.6,
    });
  });
});

describe("toTrackBoxes", () => {
  const size = trackSize({ width: 1920, height: 1080 });

  it("numbers the boxes and scales them to tracking pixels", () => {
    const boxes = [
      { label: "U1", x: 600, y: 300, w: 150, h: 90 },
      { label: "R1", x: 0, y: 0, w: 30, h: 30 },
    ];
    expect(toTrackBoxes(boxes, size)).toEqual([
      { id: "b0", x: 400, y: 200, w: 100, h: 60 },
      { id: "b1", x: 0, y: 0, w: 20, h: 20 },
    ]);
  });

  it("keeps boxes inside the frame and at least 8 pixels a side", () => {
    expect(toTrackBoxes([{ label: "edge", x: 1915, y: 1075, w: 3, h: 3 }], size)).toEqual([
      { id: "b0", x: 1272, y: 712, w: 8, h: 8 },
    ]);
  });
});

describe("readReply", () => {
  it("reads the boxes of a reply", () => {
    const reply = JSON.stringify({
      boxes: [{ id: "b0", x: 1, y: 2, w: 30, h: 40, state: "lost" }],
    });
    expect(readReply(reply)).toEqual([{ id: "b0", x: 1, y: 2, w: 30, h: 40, state: "lost" }]);
  });

  it("is null for errors, garbage and binary data", () => {
    expect(readReply(JSON.stringify({ error: "unauthorized", message: "…" }))).toBeNull();
    expect(readReply("not json")).toBeNull();
    expect(readReply(JSON.stringify({ boxes: [{ id: "b0", state: "flying" }] }))).toBeNull();
    expect(readReply(new ArrayBuffer(4))).toBeNull();
  });
});

describe("applyTracked", () => {
  const pinned: PinnedBoxes = {
    boxes: [
      { label: "U1", x: 600, y: 300, w: 150, h: 90 },
      { label: "R1", x: 30, y: 30, w: 30, h: 30 },
    ],
    frame: { width: 1920, height: 1080 },
  };
  const size = trackSize(pinned.frame);

  it("moves each box back into the pinned frame's pixels and marks lost ones", () => {
    const tracked: TrackedBox[] = [
      { id: "b0", x: 420, y: 210, w: 100, h: 60, state: "tracking" },
      { id: "b1", x: 20, y: 20, w: 20, h: 20, state: "lost" },
    ];

    const moved = applyTracked(pinned, tracked, size);

    expect(moved.frame).toEqual(pinned.frame);
    expect(moved.boxes[0]).toEqual({ label: "U1", x: 630, y: 315, w: 150, h: 90, lost: false });
    expect(moved.boxes[1]).toMatchObject({ label: "R1", x: 30, y: 30, lost: true });
  });

  it("leaves boxes the reply doesn't mention where they are", () => {
    expect(applyTracked(pinned, [], size)).toEqual(pinned);
  });
});

describe("trackUrl", () => {
  it("points at /track on the same server, as a WebSocket", () => {
    expect(trackUrl("http://192.168.5.70:8700")).toBe("ws://192.168.5.70:8700/track");
    expect(trackUrl("https://kit.home:8700")).toBe("wss://kit.home:8700/track");
  });
});

/** A WebSocket stand-in: records what the app sends; the test plays the server. */
class FakeSocket implements SocketLike {
  binaryType: BinaryType = "blob";
  onopen: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  sent: (string | Blob)[] = [];
  closed = false;

  send(data: string | Blob) {
    this.sent.push(data);
  }
  close() {
    this.closed = true;
  }
  open() {
    this.onopen?.(new Event("open"));
  }
  reply(data: unknown) {
    this.onmessage?.(new MessageEvent("message", { data: JSON.stringify(data) }));
  }
}

const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

function session(frames: (Uint8Array | null)[] = [new Uint8Array([2]), new Uint8Array([3])]) {
  const socket = new FakeSocket();
  const seen: TrackedBox[][] = [];
  const waits: number[] = [];
  let clock = 1000;
  const live = [...frames];
  const tracker = new TrackSession({
    url: "ws://kit:8700/track",
    token: "made-up-token",
    boxes: [{ id: "b0", x: 400, y: 200, w: 100, h: 60 }],
    size: { width: 1280, height: 720, scale: 2 / 3 },
    firstFrame: () => Promise.resolve(new Uint8Array([1])),
    nextFrame: () => Promise.resolve(live.shift() ?? null),
    onBoxes: (boxes) => seen.push(boxes),
    connect: () => socket,
    now: () => clock,
    wait: (ms) => {
      waits.push(ms);
      clock += ms;
      return Promise.resolve();
    },
  });
  return { socket, seen, waits, tracker };
}

async function bytes(data: string | Blob | undefined): Promise<number[]> {
  if (!(data instanceof Blob)) throw new Error("expected a frame");
  return [...new Uint8Array(await data.arrayBuffer())];
}

const REPLY = { boxes: [{ id: "b0", x: 410, y: 205, w: 100, h: 60, state: "tracking" }] };

describe("TrackSession", () => {
  it("sends the token, boxes and frame size, then the frame the boxes were drawn on", async () => {
    const { socket } = session();

    socket.open();
    await tick();

    expect(socket.binaryType).toBe("arraybuffer");
    expect(JSON.parse(socket.sent[0] as string)).toEqual({
      token: "made-up-token",
      boxes: [{ id: "b0", x: 400, y: 200, w: 100, h: 60 }],
      frame_size: [1280, 720],
    });
    expect(await bytes(socket.sent[1])).toEqual([1]);
  });

  it("sends the next live frame only after each reply, at most 15 a second", async () => {
    const { socket, seen, waits } = session();
    socket.open();
    await tick();

    socket.reply(REPLY);
    await tick();

    expect(seen).toEqual([REPLY.boxes]);
    expect(socket.sent).toHaveLength(3);
    expect(await bytes(socket.sent[2])).toEqual([2]);
    // The reply came instantly, so the frame waited out the gap.
    expect(waits).toEqual([MIN_FRAME_GAP_MS]);
  });

  it("ends when the camera has no frame, closing the connection", async () => {
    const { socket, tracker } = session([null]);
    socket.open();
    await tick();

    socket.reply(REPLY);
    await tick();

    expect(tracker.running).toBe(false);
    expect(socket.closed).toBe(true);
  });

  it("ends on an error from the server, saying why in the console", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const { socket, seen, tracker } = session();
    socket.open();
    await tick();

    socket.reply({ error: "unauthorized", message: "Missing or wrong token." });
    await tick();

    expect(seen).toEqual([]);
    expect(tracker.running).toBe(false);
    expect(socket.sent).toHaveLength(2); // nothing more after the error
    expect(warn).toHaveBeenCalledWith("Box tracking stopped:", "Missing or wrong token.");
    warn.mockRestore();
  });

  it("sends nothing more once stopped, even if a reply arrives", async () => {
    const { socket, seen, tracker } = session();
    socket.open();
    await tick();

    tracker.stop();
    socket.reply(REPLY);
    await tick();

    expect(socket.closed).toBe(true);
    expect(seen).toEqual([]);
    expect(socket.sent).toHaveLength(2);
  });
});
