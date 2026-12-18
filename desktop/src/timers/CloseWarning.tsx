/**
 * Timers live only in the app (PRD F-9), so closing it with timers running loses them. This
 * stops the close and asks first. Only when timers are running; otherwise Kit closes at once.
 */
import { isTauri } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { useEffect, useEffectEvent, useState, useSyncExternalStore } from "react";
import type { TimerStore } from "./store";

export function CloseWarning({ timers }: { timers: TimerStore }) {
  const { running } = useSyncExternalStore(timers.subscribe, timers.getSnapshot);
  const [asking, setAsking] = useState(false);

  /** True when the close should wait for Sam's answer. */
  const holdClose = useEffectEvent(() => {
    if (timers.getSnapshot().running.length === 0) return false;
    setAsking(true);
    return true;
  });

  useEffect(() => {
    if (isTauri()) {
      // While this listener exists, Tauri leaves closing to it (it destroys the window unless
      // the close is prevented), which needs core:window:allow-destroy.
      const unlisten = getCurrentWindow().onCloseRequested((event) => {
        if (holdClose()) event.preventDefault();
      });
      return () => {
        void unlisten.then((stop) => {
          stop();
        });
      };
    }
    // In a plain browser (npm run dev) the browser's own "leave site?" prompt does the job.
    const beforeUnload = (event: BeforeUnloadEvent) => {
      if (timers.getSnapshot().running.length > 0) event.preventDefault();
    };
    window.addEventListener("beforeunload", beforeUnload);
    return () => {
      window.removeEventListener("beforeunload", beforeUnload);
    };
  }, [timers]);

  if (!asking) return null;
  const count = running.length;
  return (
    <div className="close-warning" role="alertdialog" aria-labelledby="close-warning-title">
      <p id="close-warning-title">
        {count === 0
          ? "The timers have finished. Kit can close."
          : `${String(count)} ${count === 1 ? "timer is" : "timers are"} running. Closing Kit loses ${count === 1 ? "it" : "them"}.`}
      </p>
      <div className="close-warning-buttons">
        <button
          type="button"
          className="button mono"
          onClick={() => {
            setAsking(false);
          }}
        >
          KEEP KIT OPEN
        </button>
        <button
          type="button"
          className="button mono danger"
          onClick={() => {
            void getCurrentWindow().destroy();
          }}
        >
          CLOSE ANYWAY
        </button>
      </div>
    </div>
  );
}
