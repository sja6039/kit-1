import { describe, expect, it } from "vitest";
import { DEFAULT_HOTKEY, HOTKEYS, endsHotkey, hotkeyById, isHotkeyDown } from "./hotkey";

const keys = (code: string, ctrlKey = false, shiftKey = false, altKey = false) => ({
  code,
  ctrlKey,
  shiftKey,
  altKey,
});

describe("browser fallback hotkey", () => {
  it("is Ctrl+Shift+Space by default", () => {
    expect(DEFAULT_HOTKEY.label).toBe("CTRL+SHIFT+SPACE");
    expect(isHotkeyDown(keys("Space", true, true))).toBe(true);
    expect(isHotkeyDown(keys("Space", true, false))).toBe(false);
    expect(isHotkeyDown(keys("KeyK", true, true))).toBe(false);
    // An extra modifier is a different combination.
    expect(isHotkeyDown(keys("Space", true, true, true))).toBe(false);
  });

  it("ends when any of its keys comes up", () => {
    for (const code of ["Space", "ControlLeft", "ShiftRight"]) {
      expect(endsHotkey({ code })).toBe(true);
    }
    expect(endsHotkey({ code: "KeyA" })).toBe(false);
    expect(endsHotkey({ code: "AltLeft" })).toBe(false);
  });

  it("follows the hotkey Sam picked", () => {
    const altSpace = hotkeyById("ctrl-alt-space");
    const f9 = hotkeyById("f9");
    if (!altSpace || !f9) throw new Error("missing hotkey");

    expect(isHotkeyDown(keys("Space", true, false, true), altSpace)).toBe(true);
    expect(isHotkeyDown(keys("Space", true, true), altSpace)).toBe(false);
    expect(endsHotkey({ code: "AltRight" }, altSpace)).toBe(true);
    expect(endsHotkey({ code: "ShiftLeft" }, altSpace)).toBe(false);

    expect(isHotkeyDown(keys("F9"), f9)).toBe(true);
    expect(isHotkeyDown(keys("F9", true), f9)).toBe(false);
    expect(endsHotkey({ code: "ControlLeft" }, f9)).toBe(false);
  });

  it("has unique ids, and unknown ids find nothing", () => {
    expect(new Set(HOTKEYS.map((hotkey) => hotkey.id)).size).toBe(HOTKEYS.length);
    expect(hotkeyById("ctrl-q")).toBeUndefined();
  });
});
