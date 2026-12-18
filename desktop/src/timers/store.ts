/**
 * Kit's timers (PRD F-9). They live here in the app, not on the server: Kit sets and cancels
 * them through answer actions, and the app sends the running ones with each question so Kit can
 * list or cancel them (docs/calling-kit.md). Closing the app loses them; App warns first.
 *
 * A plain store rather than component state, so timers keep running while the setup screen is
 * open. Components read it with useSyncExternalStore.
 */
import type { Action } from "../api/client";

export interface Timer {
  id: string;
  label: string;
  /** When it fires, in ms since the epoch. */
  fireAt: number;
}

/** A timer that has fired, shown until Sam dismisses it. */
export interface Reminder {
  id: string;
  label: string;
  firedAt: number;
}

export interface TimersSnapshot {
  /** Soonest first. */
  running: readonly Timer[];
  reminders: readonly Reminder[];
}

/** The server accepts at most 50 running timers with a question. */
export const MAX_TIMERS = 50;
const MAX_LABEL = 200;
const MAX_REMINDERS = 10;
/** setTimeout's longest wait; a later timer is re-checked when this runs out. */
const LONGEST_WAIT_MS = 2 ** 31 - 1;

type Listener = () => void;

export class TimerStore {
  private snapshot: TimersSnapshot = { running: [], reminders: [] };
  private readonly listeners = new Set<Listener>();
  private readonly fireListeners = new Set<(reminder: Reminder) => void>();
  private wake: ReturnType<typeof setTimeout> | null = null;

  constructor(private readonly now: () => number = Date.now) {}

  readonly subscribe = (listener: Listener): (() => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  readonly getSnapshot = (): TimersSnapshot => this.snapshot;

  /** Called once per timer as it fires (to speak it). Returns the unsubscribe. */
  onFire(listener: (reminder: Reminder) => void): () => void {
    this.fireListeners.add(listener);
    return () => {
      this.fireListeners.delete(listener);
    };
  }

  /** Applies an answer's set_timer and cancel_timer actions; other actions are ignored. */
  apply(actions: readonly Action[]): void {
    let running = [...this.snapshot.running];
    for (const action of actions) {
      if (action.type === "cancel_timer" && typeof action.id === "string") {
        running = running.filter((timer) => timer.id !== action.id);
      } else if (action.type === "set_timer") {
        const timer = parseTimer(action);
        if (!timer) continue;
        running = running.filter((other) => other.id !== timer.id);
        if (running.length < MAX_TIMERS) running.push(timer);
      }
    }
    this.update({ ...this.snapshot, running: sortBySoonest(running) });
  }

  /** Stops a timer from the app's own cancel button. */
  cancel(id: string): void {
    this.update({
      ...this.snapshot,
      running: this.snapshot.running.filter((timer) => timer.id !== id),
    });
  }

  dismiss(id: string): void {
    this.update({
      ...this.snapshot,
      reminders: this.snapshot.reminders.filter((reminder) => reminder.id !== id),
    });
  }

  /** The `timers` form field for /ask: `[{id, label, fire_at}]` with UTC times. */
  askField(): string {
    return JSON.stringify(
      this.snapshot.running.map((timer) => ({
        id: timer.id,
        label: timer.label,
        fire_at: new Date(timer.fireAt).toISOString(),
      })),
    );
  }

  /** Stops the wake-up timer (tests, and when the app goes away). */
  dispose(): void {
    if (this.wake !== null) clearTimeout(this.wake);
    this.wake = null;
  }

  private update(next: TimersSnapshot): void {
    this.snapshot = next;
    this.schedule();
    for (const listener of this.listeners) listener();
  }

  private schedule(): void {
    this.dispose();
    if (this.snapshot.running.length === 0) return;
    const soonest = this.snapshot.running[0];
    const wait = Math.min(Math.max(soonest.fireAt - this.now(), 0), LONGEST_WAIT_MS);
    this.wake = setTimeout(() => {
      this.fireDue();
    }, wait);
  }

  private fireDue(): void {
    const now = this.now();
    const due = this.snapshot.running.filter((timer) => timer.fireAt <= now);
    const fired = due.map((timer) => ({ id: timer.id, label: timer.label, firedAt: now }));
    this.update({
      running: this.snapshot.running.filter((timer) => timer.fireAt > now),
      reminders: [...fired, ...this.snapshot.reminders].slice(0, MAX_REMINDERS),
    });
    for (const reminder of fired) {
      for (const listener of this.fireListeners) listener(reminder);
    }
  }
}

function parseTimer(action: Action): Timer | null {
  const { id, label, fire_at: fireAt } = action;
  if (typeof id !== "string" || !id || id.length > 100) return null;
  if (typeof label !== "string" || typeof fireAt !== "string") return null;
  const when = Date.parse(fireAt);
  if (Number.isNaN(when)) return null;
  return { id, label: label.trim().slice(0, MAX_LABEL) || "Timer", fireAt: when };
}

function sortBySoonest(timers: Timer[]): Timer[] {
  return timers.sort((a, b) => a.fireAt - b.fireAt);
}

/** "4:05" or "1:02:03" until it fires; "0:00" once due. */
export function remaining(ms: number): string {
  const total = Math.max(0, Math.ceil(ms / 1000));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = String(total % 60).padStart(2, "0");
  return hours > 0
    ? `${String(hours)}:${String(minutes).padStart(2, "0")}:${seconds}`
    : `${String(minutes)}:${seconds}`;
}
