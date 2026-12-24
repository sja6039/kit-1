/**
 * Push-to-talk: hold the hotkey, speak, release (PRD F-1). In the Tauri app it's a global
 * hotkey, so it works while another app has focus; in a plain browser (development) it falls
 * back to key events on the page. Sam picks the hotkey in settings (M4-04) from a short list
 * of combinations that Windows and common apps don't already use.
 */
import { isTauri } from "@tauri-apps/api/core";
import { register, unregister, type ShortcutEvent } from "@tauri-apps/plugin-global-shortcut";
import { useEffect, useEffectEvent } from "react";

export interface Hotkey {
  id: string;
  /** For the global-shortcut plugin. */
  accelerator: string;
  /** As shown on screen. */
  label: string;
  /** For the browser fallback: the main key's KeyboardEvent.code and the modifiers held. */
  code: string;
  ctrl: boolean;
  shift: boolean;
  alt: boolean;
}

export const HOTKEYS: readonly Hotkey[] = [
  {
    id: "ctrl-shift-space",
    accelerator: "CommandOrControl+Shift+Space",
    label: "CTRL+SHIFT+SPACE",
    code: "Space",
    ctrl: true,
    shift: true,
    alt: false,
  },
  {
    id: "ctrl-alt-space",
    accelerator: "CommandOrControl+Alt+Space",
    label: "CTRL+ALT+SPACE",
    code: "Space",
    ctrl: true,
    shift: false,
    alt: true,
  },
  {
    id: "ctrl-shift-k",
    accelerator: "CommandOrControl+Shift+K",
    label: "CTRL+SHIFT+K",
    code: "KeyK",
    ctrl: true,
    shift: true,
    alt: false,
  },
  {
    id: "f9",
    accelerator: "F9",
    label: "F9",
    code: "F9",
    ctrl: false,
    shift: false,
    alt: false,
  },
];

export const DEFAULT_HOTKEY = HOTKEYS[0];

export function hotkeyById(id: string): Hotkey | undefined {
  return HOTKEYS.find((hotkey) => hotkey.id === id);
}

/** True when the keyboard event is the hotkey going down. */
export function isHotkeyDown(
  event: Pick<KeyboardEvent, "code" | "ctrlKey" | "shiftKey" | "altKey">,
  hotkey: Hotkey = DEFAULT_HOTKEY,
): boolean {
  return (
    event.code === hotkey.code &&
    event.ctrlKey === hotkey.ctrl &&
    event.shiftKey === hotkey.shift &&
    event.altKey === hotkey.alt
  );
}

/** True when releasing this key ends a held hotkey. */
export function endsHotkey(event: Pick<KeyboardEvent, "code">, hotkey: Hotkey = DEFAULT_HOTKEY) {
  const keys = [hotkey.code];
  if (hotkey.ctrl) keys.push("ControlLeft", "ControlRight");
  if (hotkey.shift) keys.push("ShiftLeft", "ShiftRight");
  if (hotkey.alt) keys.push("AltLeft", "AltRight");
  return keys.includes(event.code);
}

export function usePushToTalk(hotkey: Hotkey, onPress: () => void, onRelease: () => void): void {
  const press = useEffectEvent(onPress);
  const release = useEffectEvent(onRelease);

  useEffect(() => {
    if (isTauri()) {
      const handler = (event: ShortcutEvent) => {
        if (event.state === "Pressed") press();
        else release();
      };
      register(hotkey.accelerator, handler).catch((error: unknown) => {
        console.error(`Couldn't register ${hotkey.accelerator}; another app may use it.`, error);
      });
      return () => {
        void unregister(hotkey.accelerator);
      };
    }

    let held = false;
    const down = (event: KeyboardEvent) => {
      if (isHotkeyDown(event, hotkey)) {
        event.preventDefault();
        if (!held) {
          held = true;
          press();
        }
      }
    };
    const up = (event: KeyboardEvent) => {
      if (held && endsHotkey(event, hotkey)) {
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
  }, [hotkey]);
}
