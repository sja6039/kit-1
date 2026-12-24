/**
 * The live desk video (PRD F-2): fills Kit's main area, with a camera picker, an on/off
 * toggle, and a "CAMERA ON" indicator whenever the camera is running. Bench reaches it
 * through a ref (`VideoWellHandle`) to grab the frame at hotkey release.
 */
import { useEffect, useEffectEvent, useImperativeHandle, useRef, useState, type Ref } from "react";
import { placeBoxes, type PinnedBoxes } from "../overlay/boxes";
import {
  captureFrame,
  grabFrame,
  listCameras,
  openCamera,
  stopCamera,
  type CameraInfo,
  type CapturedFrame,
} from "./camera";
import {
  loadCameraPreferences,
  saveCameraPreferences,
  type CameraPreferences,
} from "./preferences";

export interface VideoWellHandle {
  /** The current frame as JPEG with its size, or null when the camera is off or not showing. */
  captureFrame(): Promise<CapturedFrame | null>;
  /** The current frame scaled to `size` for /track, or null when the camera is off. */
  grabFrame(size: { width: number; height: number }): Promise<Uint8Array | null>;
}

/** Pixels above a box needed to show its label there. */
const LABEL_ROOM = 22;

/** The video element's box in the well's pixels (from the well's padding edge). */
interface VideoBox {
  left: number;
  top: number;
  width: number;
  height: number;
}

/** Where `shown` sits inside `well`; the whole well when the video has no box yet. */
export function measureVideo(well: HTMLElement, shown: HTMLElement): VideoBox {
  const outer = well.getBoundingClientRect();
  const inner = shown.getBoundingClientRect();
  if (inner.width <= 0 || inner.height <= 0) {
    return { left: 0, top: 0, width: well.clientWidth, height: well.clientHeight };
  }
  return {
    left: inner.left - outer.left - well.clientLeft,
    top: inner.top - outer.top - well.clientTop,
    width: inner.width,
    height: inner.height,
  };
}

type Opened = { key: string; status: "on" } | { key: string; status: "failed"; problem: string };

export function VideoWell({
  ref,
  pinned = null,
  onClearBoxes,
  media = navigator.mediaDevices,
  storage = localStorage,
}: {
  ref?: Ref<VideoWellHandle>;
  /** Kit's boxes for the last answer, drawn over the video (PRD F-4). */
  pinned?: PinnedBoxes | null;
  onClearBoxes?: () => void;
  media?: Pick<MediaDevices, "getUserMedia" | "enumerateDevices">;
  storage?: Storage;
}) {
  const [preferences, setPreferences] = useState<CameraPreferences>(() =>
    loadCameraPreferences(storage),
  );
  const [cameras, setCameras] = useState<CameraInfo[]>([]);
  // The result of the last attempt to open a camera, for the camera it was for.
  const [opened, setOpened] = useState<Opened | null>(null);
  const video = useRef<HTMLVideoElement>(null);
  const well = useRef<HTMLElement>(null);
  const [videoBox, setVideoBox] = useState<VideoBox>({ left: 0, top: 0, width: 0, height: 0 });

  // Boxes go where the video element actually is in the well, measured rather than assumed:
  // when the video's box and the well's differ (the window is resized to another shape, or a
  // layout quirk makes the video overflow and get cropped), boxes placed by the well's size
  // land beside their parts. Followed through window resizes, F11 and layout changes.
  useEffect(() => {
    const element = well.current;
    const shown = video.current;
    if (!element || !shown || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      setVideoBox(measureVideo(element, shown));
    });
    observer.observe(element);
    observer.observe(shown);
    return () => {
      observer.disconnect();
    };
  }, []);

  const key = preferences.deviceId ?? "default";
  const state = !preferences.on ? "off" : opened?.key !== key ? "starting" : opened.status;

  function update(next: CameraPreferences) {
    setPreferences(next);
    saveCameraPreferences(next, storage);
  }

  const forgetMissingCamera = useEffectEvent(() => {
    update({ ...preferences, deviceId: null });
  });

  useEffect(() => {
    if (!preferences.on) return;
    const element = video.current;
    const requested = preferences.deviceId;
    const requestedKey = requested ?? "default";
    let stream: MediaStream | null = null;
    let current = true;
    openCamera(requested, media)
      .then(async (started) => {
        if (!current) {
          stopCamera(started);
          return;
        }
        stream = started;
        if (element) element.srcObject = started;
        setOpened({ key: requestedKey, status: "on" });
        // Labels are only readable once the camera is allowed, so list after opening.
        setCameras(await listCameras(media));
      })
      .catch((error: unknown) => {
        if (!current) return;
        const name = error instanceof DOMException ? error.name : "";
        if (requested && (name === "NotFoundError" || name === "OverconstrainedError")) {
          // The saved camera is unplugged: fall back to the default one.
          forgetMissingCamera();
          return;
        }
        setOpened({ key: requestedKey, status: "failed", problem: cameraProblem(name) });
      });
    return () => {
      current = false;
      if (stream) stopCamera(stream);
      if (element) element.srcObject = null;
    };
  }, [preferences.on, preferences.deviceId, media]);

  useImperativeHandle(
    ref,
    () => ({
      captureFrame: () =>
        state === "on" && video.current ? captureFrame(video.current) : Promise.resolve(null),
      grabFrame: (size) =>
        state === "on" && video.current ? grabFrame(video.current, size) : Promise.resolve(null),
    }),
    [state],
  );

  const placed =
    state === "on" && pinned
      ? placeBoxes(pinned, videoBox).map((box) => ({
          ...box,
          left: box.left + videoBox.left,
          top: box.top + videoBox.top,
        }))
      : [];

  return (
    <main className="video-well" ref={well}>
      <video
        ref={video}
        className={`video ${state === "on" ? "" : "hidden"}`}
        autoPlay
        muted
        playsInline
        aria-label="Live desk video"
      />
      {state !== "on" && (
        <p className="mono muted video-message">
          {state === "off"
            ? "CAMERA OFF. KIT ANSWERS WITHOUT SEEING THE DESK."
            : state === "starting"
              ? "STARTING CAMERA…"
              : opened?.status === "failed"
                ? opened.problem
                : ""}
        </p>
      )}
      {placed.length > 0 && (
        <div className="box-overlay" aria-label="Kit's boxes">
          {placed.map((box, index) => (
            <div
              key={`${String(index)} ${box.label}`}
              // Near the top edge the label goes inside, or it would be cut off.
              className={`kit-box ${box.top < LABEL_ROOM ? "label-inside" : ""} ${
                box.lost ? "lost" : ""
              }`}
              style={{ left: box.left, top: box.top, width: box.width, height: box.height }}
            >
              <span className="kit-box-label mono">
                {box.lost ? `${box.label} · LOST TRACK` : box.label}
              </span>
            </div>
          ))}
        </div>
      )}
      <div className="video-controls mono">
        {state === "on" && <span className="camera-on">● CAMERA ON</span>}
        {placed.length > 0 && onClearBoxes && (
          <button className="button mono" type="button" onClick={onClearBoxes}>
            CLEAR BOXES
          </button>
        )}
        {cameras.length > 1 && (
          <select
            className="button mono"
            aria-label="Camera"
            value={preferences.deviceId ?? cameras[0].deviceId}
            onChange={(event) => {
              update({ ...preferences, deviceId: event.target.value });
            }}
          >
            {cameras.map((camera) => (
              <option key={camera.deviceId} value={camera.deviceId}>
                {camera.label}
              </option>
            ))}
          </select>
        )}
        <button
          className="button mono"
          type="button"
          onClick={() => {
            update({ ...preferences, on: !preferences.on });
          }}
        >
          {preferences.on ? "CAMERA OFF" : "CAMERA ON"}
        </button>
      </div>
    </main>
  );
}

function cameraProblem(name: string): string {
  if (name === "NotAllowedError") {
    return "KIT ISN'T ALLOWED TO USE THE CAMERA. ALLOW IT IN WINDOWS SETTINGS, PRIVACY, CAMERA.";
  }
  if (name === "NotFoundError" || name === "OverconstrainedError") {
    return "NO CAMERA FOUND. PLUG ONE IN, THEN TURN THE CAMERA OFF AND ON.";
  }
  if (name === "NotReadableError") {
    return "THE CAMERA IS BUSY. CLOSE OTHER APPS USING IT, THEN TURN IT OFF AND ON.";
  }
  return "THE CAMERA DIDN'T START. TURN IT OFF AND ON TO TRY AGAIN.";
}
