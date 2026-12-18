import { describe, expect, it } from "vitest";
import { endsHotkey, isHotkeyDown } from "./hotkey";

describe("browser fallback hotkey", () => {
  it("is Ctrl+Shift+Space", () => {
    expect(isHotkeyDown({ code: "Space", ctrlKey: true, shiftKey: true })).toBe(true);
    expect(isHotkeyDown({ code: "Space", ctrlKey: true, shiftKey: false })).toBe(false);
    expect(isHotkeyDown({ code: "KeyK", ctrlKey: true, shiftKey: true })).toBe(false);
  });

  it("ends when any of its keys comes up", () => {
    for (const code of ["Space", "ControlLeft", "ShiftRight"]) {
      expect(endsHotkey({ code })).toBe(true);
    }
    expect(endsHotkey({ code: "KeyA" })).toBe(false);
  });
});
