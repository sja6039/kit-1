/**
 * Kit's core (M4-10), drawn as Kit's firefly logo: its amber tail is the light that shows what
 * Kit is doing. Idle, the tail glows softly and breathes; listening, the wings fill and a cyan
 * glow pulses fast; thinking, a dashed ring turns round the tail; speaking, the tail burns
 * bright and beats. Motion stops under reduce-motion, and each state still reads from its
 * shape and colour alone. The shape matches docs/brand/kit-logo.svg.
 */
import { CORE_LABELS, type CoreState } from "./core";

export function KitCore({ state, size = 26 }: { state: CoreState; size?: number }) {
  return (
    <svg
      className={`kit-core ${state}`}
      width={size}
      height={size}
      viewBox="0 0 64 64"
      role="img"
      aria-label={CORE_LABELS[state]}
    >
      <circle className="fly-halo outer" cx="32" cy="44" r="20" />
      <circle className="fly-halo inner" cx="32" cy="44" r="14.5" />
      <circle className="fly-orbit" cx="32" cy="44" r="17" />
      <ellipse
        className="fly-wing"
        cx="20.5"
        cy="25"
        rx="11"
        ry="5.5"
        transform="rotate(-28 20.5 25)"
      />
      <ellipse
        className="fly-wing"
        cx="43.5"
        cy="25"
        rx="11"
        ry="5.5"
        transform="rotate(28 43.5 25)"
      />
      <path className="fly-antennae" d="M29.5 9Q27 4 22 3M34.5 9Q37 4 42 3" />
      <circle className="fly-body" cx="32" cy="12" r="5" />
      <ellipse className="fly-body" cx="32" cy="24" rx="5.5" ry="7" />
      <ellipse className="fly-tail" cx="32" cy="43" rx="8" ry="11" />
      <path className="fly-bands" d="M25.5 40H38.5M25.5 46H38.5" />
    </svg>
  );
}
