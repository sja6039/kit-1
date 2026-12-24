/**
 * The desk camera (PRD F-2): list cameras, open one for live video, and grab the frame that
 * goes with a question. Frames live only in memory, as canvas pixels and a JPEG byte array;
 * nothing is written to disk (CLAUDE.md rule 2).
 */

export interface CameraInfo {
  deviceId: string;
  label: string;
}

/** The highest resolution most desk webcams offer; the server fits it for Claude (M2-01). */
const IDEAL_WIDTH = 1920;
const IDEAL_HEIGHT = 1080;
const JPEG_QUALITY = 0.9;
/** Tracking frames go 15 times a second and only need to be good enough to follow a part. */
const TRACK_JPEG_QUALITY = 0.8;

export async function listCameras(
  media: Pick<MediaDevices, "enumerateDevices"> = navigator.mediaDevices,
): Promise<CameraInfo[]> {
  const devices = await media.enumerateDevices();
  return devices
    .filter((device) => device.kind === "videoinput")
    .map((device, index) => ({
      deviceId: device.deviceId,
      // Labels are empty until the user has allowed the camera once.
      label: device.label || `Camera ${String(index + 1)}`,
    }));
}

export function cameraConstraints(deviceId: string | null): MediaStreamConstraints {
  return {
    audio: false,
    video: {
      ...(deviceId ? { deviceId: { exact: deviceId } } : {}),
      width: { ideal: IDEAL_WIDTH },
      height: { ideal: IDEAL_HEIGHT },
      frameRate: { ideal: 30 },
    },
  };
}

export function openCamera(
  deviceId: string | null,
  media: Pick<MediaDevices, "getUserMedia"> = navigator.mediaDevices,
): Promise<MediaStream> {
  return media.getUserMedia(cameraConstraints(deviceId));
}

export function stopCamera(stream: MediaStream): void {
  for (const track of stream.getTracks()) track.stop();
}

/** A frame as sent with a question, with its size: Kit's boxes come back in these pixels. */
export interface CapturedFrame {
  jpeg: Uint8Array;
  width: number;
  height: number;
}

export async function captureFrame(
  video: HTMLVideoElement,
  makeCanvas: () => HTMLCanvasElement = () => document.createElement("canvas"),
): Promise<CapturedFrame | null> {
  // HAVE_CURRENT_DATA: there's a frame to draw.
  if (video.readyState < 2 || video.videoWidth === 0 || video.videoHeight === 0) return null;
  const size = { width: video.videoWidth, height: video.videoHeight };
  const jpeg = await drawJpeg(video, size, JPEG_QUALITY, makeCanvas);
  return jpeg ? { jpeg, ...size } : null;
}

/** The video's current frame scaled to `size`, as JPEG, for /track (M4-02). */
export async function grabFrame(
  video: HTMLVideoElement,
  size: { width: number; height: number },
  makeCanvas: () => HTMLCanvasElement = () => document.createElement("canvas"),
): Promise<Uint8Array | null> {
  if (video.readyState < 2 || video.videoWidth === 0 || video.videoHeight === 0) return null;
  return drawJpeg(video, size, TRACK_JPEG_QUALITY, makeCanvas);
}

/** A captured JPEG redrawn at `size`: the first /track frame is the one the boxes were on. */
export async function rescaleJpeg(
  jpeg: Uint8Array,
  size: { width: number; height: number },
  makeCanvas: () => HTMLCanvasElement = () => document.createElement("canvas"),
  decode: (blob: Blob) => Promise<ImageBitmap> = (blob) => createImageBitmap(blob),
): Promise<Uint8Array | null> {
  const image = await decode(new Blob([jpeg as BlobPart], { type: "image/jpeg" }));
  try {
    return await drawJpeg(image, size, TRACK_JPEG_QUALITY, makeCanvas);
  } finally {
    image.close();
  }
}

async function drawJpeg(
  source: CanvasImageSource,
  size: { width: number; height: number },
  quality: number,
  makeCanvas: () => HTMLCanvasElement,
): Promise<Uint8Array | null> {
  const canvas = makeCanvas();
  canvas.width = size.width;
  canvas.height = size.height;
  const context = canvas.getContext("2d");
  if (!context) return null;
  context.drawImage(source, 0, 0, size.width, size.height);
  const blob = await new Promise<Blob | null>((resolve) => {
    canvas.toBlob(resolve, "image/jpeg", quality);
  });
  return blob ? new Uint8Array(await blob.arrayBuffer()) : null;
}
