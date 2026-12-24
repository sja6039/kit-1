/**
 * One window on Kit's desktop (M4-07): a title bar to drag it by, buttons to hide and
 * maximize it, and a corner to resize it from. Where it sits is the layout's business;
 * this component only turns pointer moves into new rects.
 */
import { useRef, type PointerEvent as ReactPointerEvent, type ReactNode } from "react";
import { moved, resized, type Rect, type Size } from "./layout";

interface Gesture {
  mode: "move" | "resize";
  pointerX: number;
  pointerY: number;
  start: Rect;
  moved: boolean;
}

export function Window({
  title,
  rect,
  z,
  focused,
  desk,
  maximized,
  onFocus,
  onPlace,
  onDrop,
  onHide,
  onToggleMaximized,
  onGesture,
  children,
}: {
  title: string;
  rect: Rect;
  z: number;
  focused: boolean;
  desk: Size;
  maximized: boolean;
  onFocus: () => void;
  /** Called while dragging or resizing, with the window's new rect. */
  onPlace: (rect: Rect) => void;
  /** Called when a drag ends, with the pointer in desk pixels, so the desk can snap it. */
  onDrop: (point: { x: number; y: number }) => void;
  /** Absent for a window that can't be hidden (the video). */
  onHide?: () => void;
  onToggleMaximized: () => void;
  /** True while a drag or resize is under way: native pages hide until it ends. */
  onGesture: (active: boolean) => void;
  children: ReactNode;
}) {
  const gesture = useRef<Gesture | null>(null);
  const element = useRef<HTMLElement>(null);

  function begin(mode: Gesture["mode"], event: ReactPointerEvent<HTMLElement>) {
    if (event.button !== 0) return;
    // A press on the title bar's own buttons is a click, not a drag.
    if (mode === "move" && (event.target as HTMLElement).closest("button")) return;
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    gesture.current = {
      mode,
      pointerX: event.clientX,
      pointerY: event.clientY,
      start: rect,
      moved: false,
    };
    onFocus();
  }

  function move(event: ReactPointerEvent<HTMLElement>) {
    const current = gesture.current;
    if (!current) return;
    const dx = event.clientX - current.pointerX;
    const dy = event.clientY - current.pointerY;
    if (!current.moved) {
      // A few pixels of wobble on a click isn't a drag.
      if (Math.abs(dx) < 3 && Math.abs(dy) < 3) return;
      current.moved = true;
      onGesture(true);
    }
    const next =
      current.mode === "move"
        ? moved(current.start, dx, dy, desk)
        : resized(current.start, dx, dy, desk);
    onPlace(next);
  }

  function end(event: ReactPointerEvent<HTMLElement>) {
    const current = gesture.current;
    gesture.current = null;
    if (!current?.moved) return;
    onGesture(false);
    if (current.mode !== "move") return;
    const deskBox = element.current?.offsetParent?.getBoundingClientRect();
    if (deskBox) onDrop({ x: event.clientX - deskBox.left, y: event.clientY - deskBox.top });
  }

  return (
    <section
      ref={element}
      className={`window ${focused ? "focused" : ""} ${maximized ? "maximized" : ""}`}
      aria-label={title}
      style={{
        left: `calc(${pct(rect.x)} + var(--window-gap))`,
        top: `calc(${pct(rect.y)} + var(--window-gap))`,
        width: `calc(${pct(rect.w)} - 2 * var(--window-gap))`,
        height: `calc(${pct(rect.h)} - 2 * var(--window-gap))`,
        zIndex: z,
      }}
      onPointerDownCapture={onFocus}
    >
      <header
        className="window-bar"
        onPointerDown={(event) => {
          begin("move", event);
        }}
        onPointerMove={move}
        onPointerUp={end}
        onPointerCancel={end}
        onDoubleClick={(event) => {
          if (!(event.target as HTMLElement).closest("button")) onToggleMaximized();
        }}
      >
        <h2 className="window-title mono">{title}</h2>
        {onHide && (
          <button
            type="button"
            className="window-button"
            aria-label={`Hide ${title}`}
            title="Hide"
            onClick={onHide}
          >
            <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
              <path d="M2 9h8" stroke="currentColor" strokeWidth="1.5" />
            </svg>
          </button>
        )}
        <button
          type="button"
          className="window-button"
          aria-label={maximized ? `Restore ${title}` : `Maximize ${title}`}
          title={maximized ? "Restore" : "Maximize"}
          onClick={onToggleMaximized}
        >
          <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
            <rect
              x="2"
              y="2"
              width="8"
              height="8"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
            />
          </svg>
        </button>
      </header>
      <div className="window-body">{children}</div>
      <div
        className="window-resize"
        aria-hidden="true"
        onPointerDown={(event) => {
          begin("resize", event);
        }}
        onPointerMove={move}
        onPointerUp={end}
        onPointerCancel={end}
      />
    </section>
  );
}

function pct(fraction: number): string {
  return `${String(fraction * 100)}%`;
}
