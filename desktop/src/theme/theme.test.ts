import { describe, expect, it } from "vitest";
import { MIN_TEXT_CONTRAST, contrastRatio } from "./contrast";
import { textOnBackgroundPairs, theme, themeToCssVariables } from "./theme";

describe("theme", () => {
  it.each(textOnBackgroundPairs)("text %s on %s is readable", (text, background) => {
    expect(contrastRatio(text, background)).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
  });

  it("exposes every color and font as a CSS variable", () => {
    const vars = themeToCssVariables(theme);

    expect(vars["--color-accent"]).toBe(theme.color.accent);
    expect(vars["--color-text-muted"]).toBe(theme.color.textMuted);
    expect(vars["--font-mono"]).toBe(theme.font.mono);
    expect(Object.keys(vars)).toHaveLength(
      Object.keys(theme.color).length + Object.keys(theme.font).length,
    );
  });
});
