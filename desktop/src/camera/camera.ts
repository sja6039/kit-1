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

/** The video's current frame, at the camera's full resolution, as JPEG bytes. */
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
  const canvas = makeCanvas();
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  const context = canvas.getContext("2d");
  if (!context) return null;
  context.drawImage(video, 0, 0, canvas.width, canvas.height);
  const blob = await new Promise<Blob | null>((resolve) => {
    canvas.toBlob(resolve, "image/jpeg", JPEG_QUALITY);
  });
  if (!blob) return null;
  return {
    jpeg: new Uint8Array(await blob.arrayBuffer()),
    width: canvas.width,
    height: canvas.height,
  };
}
