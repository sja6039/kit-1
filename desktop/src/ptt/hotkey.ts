/**
 * Push-to-talk: hold Ctrl+Shift+Space, speak, release (PRD F-1). In the Tauri app it's a
 * global hotkey, so it works while another app has focus; in a plain browser (development)
 * it falls back to key events on the page.
 */
import { isTauri } from "@tauri-apps/api/core";
import { register, unregister, type ShortcutEvent } from "@tauri-apps/plugin-global-shortcut";
import { useEffect, useEffectEvent } from "react";

export const HOTKEY = "CommandOrControl+Shift+Space";
export const HOTKEY_LABEL = "CTRL+SHIFT+SPACE";

/** True when the keyboard event is part of the hotkey: Ctrl+Shift+Space down. */
export function isHotkeyDown(event: Pick<KeyboardEvent, "code" | "ctrlKey" | "shiftKey">): boolean {
  return event.code === "Space" && event.ctrlKey && event.shiftKey;
}

/** True when releasing this key ends a held hotkey. */
export function endsHotkey(event: Pick<KeyboardEvent, "code">): boolean {
  return ["Space", "ControlLeft", "ControlRight", "ShiftLeft", "ShiftRight"].includes(event.code);
}

export function usePushToTalk(onPress: () => void, onRelease: () => void): void {
  const press = useEffectEvent(onPress);
  const release = useEffectEvent(onRelease);

  useEffect(() => {
    if (isTauri()) {
      const handler = (event: ShortcutEvent) => {
        if (event.state === "Pressed") press();
        else release();
      };
      register(HOTKEY, handler).catch((error: unknown) => {
        console.error(`Couldn't register ${HOTKEY}; another app may be using it.`, error);
      });
      return () => {
        void unregister(HOTKEY);
      };
    }

    let held = false;
    const down = (event: KeyboardEvent) => {
      if (isHotkeyDown(event)) {
        event.preventDefault();
        if (!held) {
          held = true;
          press();
        }
      }
    };
    const up = (event: KeyboardEvent) => {
      if (held && endsHotkey(event)) {
        held = false;
        release();
      }
    };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
    };
  }, []);
}
