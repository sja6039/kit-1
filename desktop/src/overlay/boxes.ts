/**
 * Kit's highlight boxes (PRD F-4). The server sends them in pixels of the frame the app sent
 * (docs/calling-kit.md, Actions); the video is shown with `object-fit: contain`, so it's scaled
 * and letterboxed inside its element. `placeBoxes` maps frame pixels onto the element.
 */
import type { Action } from "../api/client";

export interface Box {
  label: string;
  x: number;
  y: number;
  w: number;
  h: number;
  /** Set while /track can't see the part (M4-02): the box fades where it was last seen. */
  lost?: boolean;
}

/** Boxes pinned to the frame they were drawn on, until the next question or a dismiss. */
export interface PinnedBoxes {
  boxes: Box[];
  frame: { width: number; height: number };
}

/** The server sends at most 4; more would clutter the video. */
export const MAX_BOXES = 4;
const MAX_LABEL = 40;

/** The boxes from an answer's first highlight action, checked; empty when there are none. */
export function highlightBoxes(actions: readonly Action[]): Box[] {
  const action = actions.find((candidate) => candidate.type === "highlight");
  if (!action || !Array.isArray(action.boxes)) return [];
  const boxes: Box[] = [];
  for (const raw of action.boxes as unknown[]) {
    if (typeof raw !== "object" || raw === null) continue;
    const { label, x, y, w, h } = raw as Record<string, unknown>;
    if (typeof label !== "string" || ![x, y, w, h].every(isFiniteNumber)) continue;
    const box = {
      label: label.slice(0, MAX_LABEL),
      x: x as number,
      y: y as number,
      w: w as number,
      h: h as number,
    };
    if (box.w <= 0 || box.h <= 0 || box.x < 0 || box.y < 0) continue;
    boxes.push(box);
    if (boxes.length === MAX_BOXES) break;
  }
  return boxes;
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

export interface Placed {
  label: string;
  left: number;
  top: number;
  width: number;
  height: number;
  lost: boolean;
}

/**
 * Where each box goes on an element `element` px in size that shows the frame with
 * `object-fit: contain` (scaled to fit, centred, letterboxed).
 */
export function placeBoxes(
  pinned: PinnedBoxes,
  element: { width: number; height: number },
): Placed[] {
  const { width: frameWidth, height: frameHeight } = pinned.frame;
  if (frameWidth <= 0 || frameHeight <= 0 || element.width <= 0 || element.height <= 0) return [];
  const scale = Math.min(element.width / frameWidth, element.height / frameHeight);
  const offsetX = (element.width - frameWidth * scale) / 2;
  const offsetY = (element.height - frameHeight * scale) / 2;
  return pinned.boxes.map((box) => ({
    label: box.label,
    left: offsetX + box.x * scale,
    top: offsetY + box.y * scale,
    width: box.w * scale,
    height: box.h * scale,
    lost: box.lost ?? false,
  }));
}
