import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { remaining, TimerStore } from "./store";

const T0 = Date.parse("2026-12-18T12:00:00Z");
const at = (seconds: number) => new Date(T0 + seconds * 1000).toISOString();

describe("TimerStore", () => {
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

  it("sets timers from an answer's actions, soonest first", () => {
    store.apply([
      { type: "set_timer", id: "t-b", label: "check the glue", fire_at: at(600) },
      { type: "open_tab", url: "https://example.com", title: "x" },
      { type: "set_timer", id: "t-a", label: "  flip the board  ", fire_at: at(60) },
    ]);
    expect(store.getSnapshot().running.map((timer) => [timer.id, timer.label])).toEqual([
      ["t-a", "flip the board"],
      ["t-b", "check the glue"],
    ]);
  });

  it("skips malformed set_timer actions", () => {
    store.apply([
      { type: "set_timer", id: "", label: "x", fire_at: at(60) },
      { type: "set_timer", id: "t1", label: "x", fire_at: "soon" },
      { type: "set_timer", id: "t2", label: 5, fire_at: at(60) },
      { type: "set_timer", label: "x", fire_at: at(60) },
    ]);
    expect(store.getSnapshot().running).toEqual([]);
  });

  it("cancels by id, from an action or the app", () => {
    store.apply([
      { type: "set_timer", id: "t1", label: "one", fire_at: at(60) },
      { type: "set_timer", id: "t2", label: "two", fire_at: at(120) },
    ]);
    store.apply([{ type: "cancel_timer", id: "t1" }]);
    expect(store.getSnapshot().running.map((timer) => timer.id)).toEqual(["t2"]);
    store.cancel("t2");
    expect(store.getSnapshot().running).toEqual([]);
  });

  it("fires on time, once, and keeps a reminder until dismissed", () => {
    const fired = vi.fn();
    store.onFire(fired);
    store.apply([{ type: "set_timer", id: "t1", label: "check the glue", fire_at: at(60) }]);

    vi.advanceTimersByTime(59_000);
    expect(fired).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1_000);
    expect(fired).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({ id: "t1", label: "check the glue" }),
    );
    expect(store.getSnapshot().running).toEqual([]);
    expect(store.getSnapshot().reminders.map((reminder) => reminder.id)).toEqual(["t1"]);

    vi.advanceTimersByTime(600_000);
    expect(fired).toHaveBeenCalledOnce();
    store.dismiss("t1");
    expect(store.getSnapshot().reminders).toEqual([]);
  });

  it("fires a timer that's already due straight away", () => {
    const fired = vi.fn();
    store.onFire(fired);
    store.apply([{ type: "set_timer", id: "t1", label: "late", fire_at: at(-5) }]);
    vi.advanceTimersByTime(0);
    expect(fired).toHaveBeenCalledOnce();
  });

  it("tells subscribers about changes", () => {
    const changed = vi.fn();
    const unsubscribe = store.subscribe(changed);
    store.apply([{ type: "set_timer", id: "t1", label: "x", fire_at: at(60) }]);
    expect(changed).toHaveBeenCalledOnce();
    unsubscribe();
    store.cancel("t1");
    expect(changed).toHaveBeenCalledOnce();
  });

  it("sends the running timers as the server expects", () => {
    store.apply([{ type: "set_timer", id: "t1", label: "check the glue", fire_at: at(600) }]);
    expect(JSON.parse(store.askField())).toEqual([
      { id: "t1", label: "check the glue", fire_at: "2026-12-18T12:10:00.000Z" },
    ]);
    store.cancel("t1");
    expect(store.askField()).toBe("[]");
  });
});

describe("remaining", () => {
  it("shows minutes and seconds, and hours when needed", () => {
    expect(remaining(65_000)).toBe("1:05");
    expect(remaining(59_100)).toBe("1:00");
    expect(remaining(3_723_000)).toBe("1:02:03");
    expect(remaining(-5)).toBe("0:00");
  });
});
