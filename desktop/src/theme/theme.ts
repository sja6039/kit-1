/**
 * The one home for Kit's colors and type: Ice + Amber, the bench instrument look evolved
 * toward a minimal HUD (see "Decision: Ice + Amber" in docs/kit-1-design.md). Components read
 * these through CSS variables set by `themeToCssVariables`, never as hard-coded values.
 *
 * Two accents with separate jobs, so Sam can tell at a glance who is "speaking":
 * cyan is the app itself (windows, controls, the core, timers); amber is Kit (its words and
 * the boxes it draws). Red is only ever a safety risk.
 */
export const theme = {
  color: {
    background: "#080c11", // blue-black: cooler than graphite, so both accents pop
    surface: "#0f151c", // panels, windows and the video well, one step up from the background
    raised: "#1b242e", // cards, chips and Sam's own chat bubbles
    border: "#24313d",
    text: "#ece7dc", // warm off-white: less glare than pure white on a dark screen
    textMuted: "#9aa5ae",
    accent: "#4cc9f0", // ice cyan: the app's chrome, focus, controls and timers
    accentBright: "#8fdcf5", // cyan text on tinted cyan backgrounds
    kit: "#ffb000", // amber: Kit's highlight boxes and the frame of its bubbles
    kitText: "#ffd27a", // a lighter amber for Kit's words, easier to read in long answers
    danger: "#ff5a4a", // safety callouts and risk boxes only, so they always stand out
    ok: "#4fd1b5", // "server connected" only
  },
  font: {
    // Bundled with the app from @fontsource (the CSP blocks font CDNs); the fallbacks only
    // matter if a font file fails to load.
    body: "'IBM Plex Sans', 'Segoe UI', system-ui, sans-serif",
    mono: "'IBM Plex Mono', Consolas, ui-monospace, monospace",
    // Squared display face for the wordmark and big readouts only, never for reading.
    display: "'Chakra Petch', 'IBM Plex Mono', Consolas, monospace",
  },
} as const;

export type Theme = typeof theme;

/** Text colors and the backgrounds they sit on, checked for readability in theme.test.ts. */
export const textOnBackgroundPairs: ReadonlyArray<readonly [text: string, background: string]> = [
  [theme.color.text, theme.color.background],
  [theme.color.textMuted, theme.color.background],
  [theme.color.accent, theme.color.background],
  [theme.color.kitText, theme.color.background],
  [theme.color.danger, theme.color.background],
  [theme.color.text, theme.color.surface],
  [theme.color.textMuted, theme.color.surface],
  [theme.color.accent, theme.color.surface],
  [theme.color.accentBright, theme.color.surface],
  [theme.color.kit, theme.color.surface],
  [theme.color.kitText, theme.color.surface],
  [theme.color.danger, theme.color.surface],
  [theme.color.ok, theme.color.surface],
  [theme.color.text, theme.color.raised],
  [theme.color.textMuted, theme.color.raised],
  // Box labels: dark text on the amber, cyan and red fills.
  [theme.color.background, theme.color.kit],
  [theme.color.background, theme.color.accent],
  [theme.color.background, theme.color.danger],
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
