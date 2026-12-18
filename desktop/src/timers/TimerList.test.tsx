// @vitest-environment jsdom
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TimerStore } from "./store";
import { TimerList } from "./TimerList";

const T0 = Date.parse("2026-12-18T12:00:00Z");

describe("TimerList", () => {
  let store: TimerStore;

  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(T0);
    store = new TimerStore();
  });

  afterEach(() => {
    store.dispose();
    vi.useRealTimers();
  });

  it("shows nothing without timers", () => {
    const { container } = render(<TimerList timers={store} />);
    expect(container.innerHTML).toBe("");
  });

  it("counts down, fires into a reminder, and dismisses it", () => {
    render(<TimerList timers={store} />);
    act(() => {
      store.apply([
        { type: "set_timer", id: "t1", label: "check the glue", fire_at: "2026-12-18T12:01:05Z" },
      ]);
    });
    expect(screen.getByText("1:05")).toBeTruthy();

    act(() => {
      vi.advanceTimersByTime(5_000);
    });
    expect(screen.getByText("1:00")).toBeTruthy();

    act(() => {
      vi.advanceTimersByTime(60_000);
    });
    expect(screen.getByRole("alert").textContent).toContain("check the glue");
    fireEvent.click(screen.getByRole("button", { name: "DISMISS" }));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("cancels a timer from its button", () => {
    render(<TimerList timers={store} />);
    act(() => {
      store.apply([
        { type: "set_timer", id: "t1", label: "glue", fire_at: "2026-12-18T12:10:00Z" },
      ]);
    });
    fireEvent.click(screen.getByRole("button", { name: "Cancel glue" }));
    expect(store.getSnapshot().running).toEqual([]);
  });
});
