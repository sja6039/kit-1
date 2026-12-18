/** Running timers with a countdown, and reminders that have fired (PRD F-9). */
import { useEffect, useState, useSyncExternalStore } from "react";
import { remaining, type TimerStore } from "./store";

export function TimerList({ timers }: { timers: TimerStore }) {
  const { running, reminders } = useSyncExternalStore(timers.subscribe, timers.getSnapshot);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (running.length === 0) return;
    const tick = setInterval(() => {
      setNow(Date.now());
    }, 1000);
    return () => {
      clearInterval(tick);
    };
  }, [running.length]);

  if (running.length === 0 && reminders.length === 0) return null;
  return (
    <section className="timers" aria-label="Timers">
      {reminders.map((reminder) => (
        <div key={`${reminder.id} ${String(reminder.firedAt)}`} className="reminder" role="alert">
          <span className="mono label">⏰ REMINDER</span>
          <span className="reminder-label">{reminder.label}</span>
          <button
            type="button"
            className="button mono"
            onClick={() => {
              timers.dismiss(reminder.id);
            }}
          >
            DISMISS
          </button>
        </div>
      ))}
      {running.length > 0 && (
        <ul className="timer-list">
          {running.map((timer) => (
            <li key={timer.id}>
              <span className="mono countdown">{remaining(timer.fireAt - now)}</span>
              <span className="timer-label">{timer.label}</span>
              <button
                type="button"
                className="tab-close"
                aria-label={`Cancel ${timer.label}`}
                onClick={() => {
                  timers.cancel(timer.id);
                }}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
