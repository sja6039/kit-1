// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { loadCameraPreferences } from "../camera/preferences";
import { loadMuted } from "../speech/mute";
import { DEFAULT_PREFERENCES, type Preferences } from "./preferences";
import { Setup } from "./Setup";

function memoryStorage(): Storage {
  const items = new Map<string, string>();
  return {
    get length() {
      return items.size;
    },
    clear: () => {
      items.clear();
    },
    getItem: (key) => items.get(key) ?? null,
    key: (index) => [...items.keys()][index] ?? null,
    removeItem: (key) => {
      items.delete(key);
    },
    setItem: (key, value) => {
      items.set(key, value);
    },
  };
}

const cameras = {
  enumerateDevices: () =>
    Promise.resolve([
      { kind: "videoinput", deviceId: "a", label: "Desk cam", groupId: "g", toJSON: () => ({}) },
      { kind: "videoinput", deviceId: "b", label: "Overhead", groupId: "g", toJSON: () => ({}) },
    ] as MediaDeviceInfo[]),
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Setup", () => {
  it("checks the address and token with the server before saving", async () => {
    const fetch = vi.fn<typeof globalThis.fetch>(() =>
      Promise.resolve(new Response(JSON.stringify({ items: [], next_before: null }))),
    );
    vi.stubGlobal("fetch", fetch);
    const onSave = vi.fn();
    render(<Setup initial={null} onSave={onSave} />);

    await userEvent.type(screen.getByLabelText("SERVER ADDRESS"), "192.168.1.50");
    await userEvent.type(screen.getByLabelText(/^TOKEN/), "made-up-token");
    await userEvent.click(screen.getByRole("button", { name: "SAVE" }));

    expect(onSave).toHaveBeenCalledWith({
      serverUrl: "http://192.168.1.50:8700",
      token: "made-up-token",
    });
    expect(fetch.mock.calls[0]?.[0]).toBe("http://192.168.1.50:8700/history?limit=1");
  });

  it("shows the server's complaint and doesn't save", async () => {
    vi.stubGlobal("fetch", () => Promise.resolve(new Response("{}", { status: 401 })));
    const onSave = vi.fn();
    render(<Setup initial={null} onSave={onSave} />);

    await userEvent.type(screen.getByLabelText("SERVER ADDRESS"), "kit");
    await userEvent.type(screen.getByLabelText(/^TOKEN/), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "SAVE" }));

    expect((await screen.findByRole("alert")).textContent).toMatch(/KIT_CLIENT_TOKEN/);
    expect(onSave).not.toHaveBeenCalled();
  });

  it("asks twice before deleting all history", async () => {
    const fetch = vi.fn(() => Promise.resolve(new Response(null, { status: 204 })));
    vi.stubGlobal("fetch", fetch);
    render(
      <Setup initial={{ serverUrl: "http://kit:8700", token: "t" }} onSave={() => undefined} />,
    );

    await userEvent.click(screen.getByRole("button", { name: "DELETE ALL HISTORY" }));
    expect(fetch).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: /PRESS AGAIN/ }));
    expect(await screen.findByText("HISTORY DELETED")).toBeTruthy();
    expect(fetch).toHaveBeenCalledWith(
      "http://kit:8700/history",
      expect.objectContaining({ method: "DELETE" }),
    );
  });

  it("shows only the connection on first run", () => {
    render(<Setup initial={null} onSave={() => undefined} media={cameras} />);
    expect(screen.queryByRole("form", { name: "Preferences" })).toBeNull();
    expect(screen.queryByRole("button", { name: "DELETE ALL HISTORY" })).toBeNull();
  });

  it("changes each preference as Sam picks it, kept for the next run", async () => {
    const storage = memoryStorage();
    let preferences: Preferences = DEFAULT_PREFERENCES;
    const { rerender } = render(<div />);
    const show = () => {
      rerender(
        <Setup
          initial={{ serverUrl: "http://kit:8700", token: "t" }}
          onSave={() => undefined}
          preferences={preferences}
          onPreferences={(next) => {
            preferences = next;
            show();
          }}
          media={cameras}
          storage={storage}
        />,
      );
    };
    show();

    await userEvent.selectOptions(screen.getByLabelText("PUSH-TO-TALK HOTKEY"), "F9");
    await userEvent.click(screen.getByLabelText(/SPEAK THE "WHY"/));
    await userEvent.selectOptions(screen.getByLabelText("HOW HARD CLAUDE THINKS"), "medium");
    expect(preferences).toEqual({ hotkeyId: "f9", speakWhy: false, effort: "medium" });

    // The camera and the voice keep the keys the bench already reads.
    await userEvent.selectOptions(await screen.findByLabelText("CAMERA"), "Overhead");
    await userEvent.click(screen.getByLabelText("CAMERA ON"));
    await userEvent.click(screen.getByLabelText(/KIT SPEAKS ITS ANSWERS/));
    expect(loadCameraPreferences(storage)).toEqual({ on: false, deviceId: "b" });
    expect(loadMuted(storage)).toBe(true);
  });
});
