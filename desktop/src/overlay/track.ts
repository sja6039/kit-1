/**
 * Keeps Kit's boxes on their parts as the board moves (M4-02), through the server's /track
 * WebSocket (docs/calling-kit.md, "Tracking boxes on live video"). The app sends the frame the
 * boxes were drawn on, then a live frame each time the server answers, and moves the boxes to
 * where it says they are. Frames are only sent, never kept (CLAUDE.md rule 2).
 */
import type { Box, PinnedBoxes } from "./boxes";

/** The largest frame /track accepts. */
export const MAX_TRACK_WIDTH = 1280;
export const MAX_TRACK_HEIGHT = 720;
/** At most about 15 frames a second: the next frame waits for the reply and this gap. */
export const MIN_FRAME_GAP_MS = 66;
/** /track refuses boxes with a side under this. */
const MIN_SIDE = 8;

export interface TrackSize {
  width: number;
  height: number;
  /** Tracking pixels per frame pixel (1 when the frame already fits). */
  scale: number;
}

/** The size frames are tracked at: the captured frame scaled down to fit 1280x720. */
export function trackSize(frame: { width: number; height: number }): TrackSize {
  const scale = Math.min(1, MAX_TRACK_WIDTH / frame.width, MAX_TRACK_HEIGHT / frame.height);
  return {
    width: Math.max(1, Math.floor(frame.width * scale)),
    height: Math.max(1, Math.floor(frame.height * scale)),
    scale,
  };
}

export interface TrackBox {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
}

/** The boxes in tracking pixels, kept inside the frame; ids are their index ("b0", "b1"…). */
export function toTrackBoxes(boxes: readonly Box[], size: TrackSize): TrackBox[] {
  return boxes.map((box, index) => {
    const w = Math.max(MIN_SIDE, Math.min(size.width, Math.round(box.w * size.scale)));
    const h = Math.max(MIN_SIDE, Math.min(size.height, Math.round(box.h * size.scale)));
    const x = Math.max(0, Math.min(size.width - w, Math.round(box.x * size.scale)));
    const y = Math.max(0, Math.min(size.height - h, Math.round(box.y * size.scale)));
    return { id: `b${String(index)}`, x, y, w, h };
  });
}

export interface TrackedBox extends TrackBox {
  state: "tracking" | "lost";
}

/** The boxes in a /track reply, checked; null if it isn't one (an error, or garbage). */
export function readReply(data: unknown): TrackedBox[] | null {
  if (typeof data !== "string") return null;
  let parsed: unknown;
  try {
    parsed = JSON.parse(data);
  } catch {
    return null;
  }
  if (typeof parsed !== "object" || parsed === null || !("boxes" in parsed)) return null;
  if (!Array.isArray(parsed.boxes)) return null;
  const boxes: TrackedBox[] = [];
  for (const raw of parsed.boxes as unknown[]) {
    if (typeof raw !== "object" || raw === null) return null;
    const { id, x, y, w, h, state } = raw as Record<string, unknown>;
    if (typeof id !== "string" || (state !== "tracking" && state !== "lost")) return null;
    if (![x, y, w, h].every((n) => typeof n === "number" && Number.isFinite(n))) return null;
    boxes.push({ id, x: x as number, y: y as number, w: w as number, h: h as number, state });
  }
  return boxes;
}

/** `pinned` with each box moved to where the server tracked it, in the pinned frame's pixels. */
export function applyTracked(
  pinned: PinnedBoxes,
  tracked: readonly TrackedBox[],
  size: TrackSize,
): PinnedBoxes {
  const byId = new Map(tracked.map((box) => [box.id, box]));
  return {
    ...pinned,
    boxes: pinned.boxes.map((box, index) => {
      const moved = byId.get(`b${String(index)}`);
      if (!moved) return box;
      return {
        ...box,
        x: moved.x / size.scale,
        y: moved.y / size.scale,
        w: moved.w / size.scale,
        h: moved.h / size.scale,
        lost: moved.state === "lost",
      };
    }),
  };
}

/** "http://192.168.1.50:8700" → "ws://192.168.1.50:8700/track" (https → wss). */
export function trackUrl(serverUrl: string): string {
  const url = new URL("/track", serverUrl);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
}

/** The parts of a browser WebSocket a session uses, so tests can stand in a fake. */
export interface SocketLike {
  binaryType: BinaryType;
  onopen: ((event: Event) => void) | null;
  onmessage: ((event: MessageEvent) => void) | null;
  onclose: ((event: CloseEvent) => void) | null;
  onerror: ((event: Event) => void) | null;
  send(data: string | Blob): void;
  close(): void;
}

export interface TrackSessionOptions {
  url: string;
  token: string;
  boxes: TrackBox[];
  size: TrackSize;
  /** The frame the boxes were drawn on, at `size`. */
  firstFrame: () => Promise<Uint8Array | null>;
  /** A live frame at `size`, or null when there's none (camera off): the session then ends. */
  nextFrame: () => Promise<Uint8Array | null>;
  onBoxes: (boxes: TrackedBox[]) => void;
  connect?: (url: string) => SocketLike;
  now?: () => number;
  wait?: (ms: number) => Promise<void>;
}

/**
 * One /track connection for one set of boxes. Sends a frame, waits for the reply, sends the
 * next, so it never gets ahead of the server. Ends quietly on any error: the boxes then stay
 * where they last were, as before tracking existed.
 */
export class TrackSession {
  private readonly socket: SocketLike;
  private stopped = false;
  private lastSent = 0;
  private readonly now: () => number;
  private readonly wait: (ms: number) => Promise<void>;

  constructor(options: TrackSessionOptions) {
    this.now = options.now ?? (() => performance.now());
    this.wait =
      options.wait ??
      ((ms) =>
        new Promise((resolve) => {
          setTimeout(resolve, ms);
        }));
    const connect = options.connect ?? ((url) => new WebSocket(url));
    this.socket = connect(options.url);
    this.socket.binaryType = "arraybuffer";
    this.socket.onopen = () => {
      // The browser can't send an Authorization header on a WebSocket: the token goes here.
      this.socket.send(
        JSON.stringify({
          token: options.token,
          boxes: options.boxes,
          frame_size: [options.size.width, options.size.height],
        }),
      );
      void this.send(options.firstFrame);
    };
    this.socket.onmessage = (event) => {
      if (this.stopped) return;
      const boxes = readReply(event.data);
      if (!boxes) {
        // An error message from the server, which then closes. The boxes stay pinned; say why
        // in the console so it can be diagnosed.
        console.warn("Box tracking stopped:", describe(event.data));
        this.stop();
        return;
      }
      options.onBoxes(boxes);
      void this.send(options.nextFrame);
    };
    this.socket.onclose = () => {
      this.stopped = true;
    };
    this.socket.onerror = () => {
      if (!this.stopped) console.warn(`Box tracking couldn't connect to ${options.url}.`);
      this.stop();
    };
  }

  get running(): boolean {
    return !this.stopped;
  }

  stop(): void {
    if (this.stopped) return;
    this.stopped = true;
    this.socket.close();
  }

  /** A method rather than a field read, so the checks after an await aren't narrowed away. */
  private ended(): boolean {
    return this.stopped;
  }

  private async send(frame: () => Promise<Uint8Array | null>): Promise<void> {
    const gap = MIN_FRAME_GAP_MS - (this.now() - this.lastSent);
    if (gap > 0) await this.wait(gap);
    // stop() may run during the wait or the grab, so check after each.
    if (this.ended()) return;
    let jpeg: Uint8Array | null;
    try {
      jpeg = await frame();
    } catch {
      jpeg = null;
    }
    if (this.ended()) return;
    if (!jpeg) {
      this.stop();
      return;
    }
    this.lastSent = this.now();
    this.socket.send(new Blob([jpeg as BlobPart], { type: "image/jpeg" }));
  }
}

/** A server reply worth logging: its message when it's an error, else what it was. */
function describe(data: unknown): string {
  if (typeof data !== "string") return "a binary reply";
  try {
    const parsed: unknown = JSON.parse(data);
    if (typeof parsed === "object" && parsed !== null && "message" in parsed) {
      return String(parsed.message);
    }
  } catch {
    // Not JSON.
  }
  return "a reply it couldn't read";
}
