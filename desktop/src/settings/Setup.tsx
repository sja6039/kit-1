/**
 * Connecting the app to the Kit server: its address and the shared token. Shown on first run
 * and from the SETUP button. Saving checks both before keeping them.
 */
import { useState, type SyntheticEvent } from "react";
import { createClient, KitError } from "../api/client";
import { normalizeServerUrl, type Settings } from "./settings";

interface SetupProps {
  initial: Settings | null;
  onSave: (settings: Settings) => void;
  onCancel?: () => void;
}

export function Setup({ initial, onSave, onCancel }: SetupProps) {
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
      <p className="mono muted">CONNECT TO THE KIT SERVER</p>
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
