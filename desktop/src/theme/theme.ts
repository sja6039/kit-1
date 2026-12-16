/**
 * The one home for Kit's colors and type: style C, the bench instrument look, kept minimal
 * (see "Decision: style C" in docs/kit-1-design.md). Components read these through CSS
 * variables set by `themeToCssVariables`, never as hard-coded values.
 */
export const theme = {
  color: {
    background: "#141618", // dark graphite, easy on the eyes under bench lighting
    surface: "#0c0d0e", // video well and panels, one step darker than the background
    border: "#2a2e33",
    text: "#e8e4da", // warm off-white: less glare than pure white on a dark screen
    textMuted: "#9a958a",
    accent: "#ffb000", // amber readout color, used for Kit's answers and highlight boxes
    danger: "#ff6b4a", // safety callouts and risk boxes only, so they always stand out
  },
  font: {
    // IBM Plex is bundled locally in M1-05 (the CSP blocks font CDNs); until then these
    // fall back to the system's own condensed and monospace faces.
    body: "'IBM Plex Sans Condensed', 'Segoe UI', system-ui, sans-serif",
    mono: "'IBM Plex Mono', Consolas, ui-monospace, monospace",
  },
} as const;

export type Theme = typeof theme;

/** Text colors and the backgrounds they sit on, checked for readability in theme.test.ts. */
export const textOnBackgroundPairs: ReadonlyArray<readonly [text: string, background: string]> = [
  [theme.color.text, theme.color.background],
  [theme.color.textMuted, theme.color.background],
  [theme.color.accent, theme.color.background],
  [theme.color.danger, theme.color.background],
  [theme.color.text, theme.color.surface],
  [theme.color.textMuted, theme.color.surface],
  [theme.color.accent, theme.color.surface],
];

/** CSS custom properties for the document root, e.g. `--color-accent`. */
export function themeToCssVariables(t: Theme): Record<string, string> {
  const vars: Record<string, string> = {};
  for (const [name, value] of Object.entries(t.color)) {
    vars[`--color-${kebab(name)}`] = value;
  }
  for (const [name, value] of Object.entries(t.font)) {
    vars[`--font-${kebab(name)}`] = value;
  }
  return vars;
}

function kebab(camel: string): string {
  return camel.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`);
}
