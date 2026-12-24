// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Rect } from "./layout";
import { Window } from "./Window";

function renderWindow(overrides: Partial<Parameters<typeof Window>[0]> = {}) {
  const onPlace = vi.fn<(rect: Rect) => void>();
  const props = {
    title: "CHAT",
    rect: { x: 0.25, y: 0.25, w: 0.5, h: 0.5 },
    z: 1,
    focused: true,
    desk: { width: 1600, height: 800 },
    maximized: false,
    onFocus: vi.fn(),
    onPlace,
    onDrop: vi.fn(),
    onHide: vi.fn(),
    onToggleMaximized: vi.fn(),
    onGesture: vi.fn(),
  };
  const merged = { ...props, ...overrides };
  render(
    <Window {...merged}>
      <p>inside</p>
    </Window>,
  );
  return props;
}

describe("Window", () => {
  afterEach(cleanup);

  it("shows its title, contents and buttons", () => {
    const props = renderWindow();
    expect(screen.getByRole("region", { name: "CHAT" })).toBeTruthy();
    expect(screen.getByText("inside")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Hide CHAT" }));
    expect(props.onHide).toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Maximize CHAT" }));
    expect(props.onToggleMaximized).toHaveBeenCalled();
  });

  it("has no hide button when it can't be hidden", () => {
    renderWindow({ onHide: undefined, title: "DESK" });
    expect(screen.queryByRole("button", { name: "Hide DESK" })).toBeNull();
  });

  it("turns a title bar drag into a new rect and ends the gesture", () => {
    const props = renderWindow();
    const bar = screen.getByRole("heading", { name: "CHAT" }).parentElement;
    if (!bar) throw new Error("no title bar");
    bar.setPointerCapture = vi.fn();
    fireEvent.pointerDown(bar, { button: 0, clientX: 100, clientY: 100, pointerId: 1 });
    fireEvent.pointerMove(bar, { clientX: 260, clientY: 180, pointerId: 1 });
    expect(props.onGesture).toHaveBeenCalledWith(true);
    const calls = props.onPlace.mock.calls;
    const [rect] = calls[calls.length - 1];
    expect(rect.x * 1600).toBeCloseTo(400 + 160);
    expect(rect.y * 800).toBeCloseTo(200 + 80);
    fireEvent.pointerUp(bar, { clientX: 260, clientY: 180, pointerId: 1 });
    expect(props.onGesture).toHaveBeenLastCalledWith(false);
  });

  it("treats a click without movement as a click", () => {
    const props = renderWindow();
    const bar = screen.getByRole("heading", { name: "CHAT" }).parentElement;
    if (!bar) throw new Error("no title bar");
    bar.setPointerCapture = vi.fn();
    fireEvent.pointerDown(bar, { button: 0, clientX: 100, clientY: 100, pointerId: 1 });
    fireEvent.pointerUp(bar, { clientX: 101, clientY: 100, pointerId: 1 });
    expect(props.onPlace).not.toHaveBeenCalled();
    expect(props.onDrop).not.toHaveBeenCalled();
  });
});
