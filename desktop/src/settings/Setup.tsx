/**
 * Kit's settings screen. On first run it only connects the app to the Kit server (its address
 * and the shared token; saving checks both). From the SETTINGS button it also holds Sam's
 * preferences (M4-04): hotkey, camera, voice, effort, and deleting history. Preferences save
 * as they change and survive restarts.
 */
import { useEffect, useState, type SyntheticEvent } from "react";
import { createClient, KitError } from "../api/client";
import { listCameras, type CameraInfo } from "../camera/camera";
import { loadCameraPreferences, saveCameraPreferences } from "../camera/preferences";
import { HOTKEYS } from "../ptt/hotkey";
import { loadMuted, saveMuted } from "../speech/mute";
import { EFFORTS, type Effort, type Preferences } from "./preferences";
import { normalizeServerUrl, type Settings } from "./settings";

interface SetupProps {
  initial: Settings | null;
  onSave: (settings: Settings) => void;
  onCancel?: () => void;
  preferences?: Preferences;
  onPreferences?: (preferences: Preferences) => void;
  media?: Pick<MediaDevices, "enumerateDevices">;
  storage?: Storage;
}

const EFFORT_LABELS: Record<Effort, string> = {
  server: "SERVER DEFAULT (KIT_CLAUDE_EFFORT)",
  low: "LOW: FASTEST, CHEAPEST",
  medium: "MEDIUM: MORE CAREFUL",
  high: "HIGH: MOST CAREFUL, SLOWER, COSTS MORE",
};

export function Setup({
  initial,
  onSave,
  onCancel,
  preferences,
  onPreferences,
  media = navigator.mediaDevices,
  storage = localStorage,
}: SetupProps) {
  const [address, setAddress] = useState(initial?.serverUrl ?? "");
  const [token, setToken] = useState(initial?.token ?? "");
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [deleteStep, setDeleteStep] = useState<"idle" | "confirm" | "done">("idle");

  async function save(event: SyntheticEvent) {
    event.preventDefault();
    setError(null);
    let serverUrl: string;
    try {
      serverUrl = normalizeServerUrl(address);
    } catch (problem) {
      setError((problem as Error).message);
      return;
    }
    if (!token.trim()) {
      setError("Enter the token: the value of KIT_CLIENT_TOKEN in the server's .env.");
      return;
    }
    const settings = { serverUrl, token: token.trim() };
    setChecking(true);
    try {
      // /history needs the token, so this checks the address and the token together.
      await createClient(settings).history({ limit: 1 });
      onSave(settings);
    } catch (problem) {
      setError(problem instanceof KitError ? problem.message : String(problem));
    } finally {
      setChecking(false);
    }
  }

  async function deleteHistory() {
    if (!initial) return;
    if (deleteStep !== "confirm") {
      setDeleteStep("confirm");
      return;
    }
    try {
      await createClient(initial).deleteHistory();
      setDeleteStep("done");
    } catch (problem) {
      setDeleteStep("idle");
      setError(problem instanceof KitError ? problem.message : String(problem));
    }
  }

  return (
    <div className="setup">
      <h1 className="wordmark">KIT-1</h1>
      <p className="mono muted">{initial ? "SETTINGS" : "CONNECT TO THE KIT SERVER"}</p>
      <form className="setup-form" onSubmit={(event) => void save(event)}>
        <label className="mono muted" htmlFor="server">
          SERVER ADDRESS
        </label>
        <input
          id="server"
          className="field mono"
          placeholder="192.168.1.50"
          value={address}
          onChange={(event) => {
            setAddress(event.target.value);
          }}
          autoFocus
        />
        <label className="mono muted" htmlFor="token">
          TOKEN (KIT_CLIENT_TOKEN FROM THE SERVER'S .ENV)
        </label>
        <input
          id="token"
          className="field mono"
          type="password"
          value={token}
          onChange={(event) => {
            setToken(event.target.value);
          }}
        />
        {error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
        <div className="row">
          <button className="button primary mono" type="submit" disabled={checking}>
            {checking ? "CHECKING…" : "SAVE"}
          </button>
          {onCancel && (
            <button className="button mono" type="button" onClick={onCancel}>
              BACK
            </button>
          )}
        </div>
      </form>
      {initial && preferences && onPreferences && (
        <PreferencesForm
          preferences={preferences}
          onChange={onPreferences}
          media={media}
          storage={storage}
        />
      )}
      {initial && (
        <div className="row danger-zone">
          <button className="button danger mono" type="button" onClick={() => void deleteHistory()}>
            {deleteStep === "confirm" ? "PRESS AGAIN TO DELETE ALL HISTORY" : "DELETE ALL HISTORY"}
          </button>
          {deleteStep === "done" && <span className="mono muted">HISTORY DELETED</span>}
        </div>
      )}
    </div>
  );
}

function PreferencesForm({
  preferences,
  onChange,
  media,
  storage,
}: {
  preferences: Preferences;
  onChange: (preferences: Preferences) => void;
  media: Pick<MediaDevices, "enumerateDevices">;
  storage: Storage;
}) {
  const [camera, setCamera] = useState(() => loadCameraPreferences(storage));
  const [cameras, setCameras] = useState<CameraInfo[]>([]);
  const [muted, setMuted] = useState(() => loadMuted(storage));

  useEffect(() => {
    let current = true;
    listCameras(media)
      .then((found) => {
        if (current) setCameras(found);
      })
      .catch(() => {
        // No camera list: the picker is left out.
      });
    return () => {
      current = false;
    };
  }, [media]);

  function changeCamera(next: typeof camera) {
    setCamera(next);
    saveCameraPreferences(next, storage);
  }

  return (
    <form
      className="setup-form preferences"
      aria-label="Preferences"
      onSubmit={(event) => {
        event.preventDefault();
      }}
    >
      <label className="mono muted" htmlFor="hotkey">
        PUSH-TO-TALK HOTKEY
      </label>
      <select
        id="hotkey"
        className="field mono"
        value={preferences.hotkeyId}
        onChange={(event) => {
          onChange({ ...preferences, hotkeyId: event.target.value });
        }}
      >
        {HOTKEYS.map((hotkey) => (
          <option key={hotkey.id} value={hotkey.id}>
            {hotkey.label}
          </option>
        ))}
      </select>

      {cameras.length > 0 && (
        <>
          <label className="mono muted" htmlFor="camera">
            CAMERA
          </label>
          <select
            id="camera"
            className="field mono"
            value={camera.deviceId ?? cameras[0].deviceId}
            onChange={(event) => {
              changeCamera({ ...camera, deviceId: event.target.value });
            }}
          >
            {cameras.map((info) => (
              <option key={info.deviceId} value={info.deviceId}>
                {info.label}
              </option>
            ))}
          </select>
        </>
      )}
      <label className="mono check">
        <input
          id="camera-on"
          type="checkbox"
          checked={camera.on}
          onChange={(event) => {
            changeCamera({ ...camera, on: event.target.checked });
          }}
        />
        CAMERA ON
      </label>

      <label className="mono check">
        <input
          id="voice-on"
          type="checkbox"
          checked={!muted}
          onChange={(event) => {
            setMuted(!event.target.checked);
            saveMuted(!event.target.checked, storage);
          }}
        />
        KIT SPEAKS ITS ANSWERS (M MUTES)
      </label>
      <label className="mono check">
        <input
          id="speak-why"
          type="checkbox"
          checked={preferences.speakWhy}
          onChange={(event) => {
            onChange({ ...preferences, speakWhy: event.target.checked });
          }}
        />
        SPEAK THE &quot;WHY&quot; TOO (OFF: ONLY SHOWN)
      </label>

      <label className="mono muted" htmlFor="effort">
        HOW HARD CLAUDE THINKS
      </label>
      <select
        id="effort"
        className="field mono"
        value={preferences.effort}
        onChange={(event) => {
          onChange({ ...preferences, effort: event.target.value as Effort });
        }}
      >
        {EFFORTS.map((effort) => (
          <option key={effort} value={effort}>
            {EFFORT_LABELS[effort]}
          </option>
        ))}
      </select>
    </form>
  );
}
