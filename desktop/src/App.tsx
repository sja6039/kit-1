/** Kit's screen: setup until the app knows its server, then the bench. */
import { useState } from "react";
import { Bench } from "./bench/Bench";
import { Setup } from "./settings/Setup";
import { loadSettings, saveSettings, type Settings } from "./settings/settings";

export default function App() {
  const [settings, setSettings] = useState<Settings | null>(() => loadSettings());
  const [editing, setEditing] = useState(false);

  if (!settings || editing) {
    return (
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
    );
  }
  return (
    <Bench
      key={`${settings.serverUrl} ${settings.token}`}
      settings={settings}
      onOpenSettings={() => {
        setEditing(true);
      }}
    />
  );
}
