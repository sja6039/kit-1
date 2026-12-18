/** Kit's screen: setup until the app knows its server, then the bench. */
import { useState } from "react";
import { Bench } from "./bench/Bench";
import { Setup } from "./settings/Setup";
import { loadSettings, saveSettings, type Settings } from "./settings/settings";
import { CloseWarning } from "./timers/CloseWarning";
import { TimerStore } from "./timers/store";

/** One per app run: timers keep running while the setup screen is open. */
const timers = new TimerStore();

export default function App() {
  const [settings, setSettings] = useState<Settings | null>(() => loadSettings());
  const [editing, setEditing] = useState(false);

  return (
    <>
      <CloseWarning timers={timers} />
      {!settings || editing ? (
        <Setup
          initial={settings}
          onSave={(saved) => {
            saveSettings(saved);
            setSettings(saved);
            setEditing(false);
          }}
          onCancel={
            settings
              ? () => {
                  setEditing(false);
                }
              : undefined
          }
        />
      ) : (
        <Bench
          key={`${settings.serverUrl} ${settings.token}`}
          settings={settings}
          timers={timers}
          onOpenSettings={() => {
            setEditing(true);
          }}
        />
      )}
    </>
  );
}
