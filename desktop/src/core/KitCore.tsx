/**
 * Kit's core ring (M4-10). Idle, it breathes; listening, the ring fills and pulses; thinking,
 * two rings turn; speaking, the centre beats in Kit's amber. Motion stops under reduce-motion,
 * and each state still reads from its shape and colour alone.
 */
import { CORE_LABELS, type CoreState } from "./core";

export function KitCore({ state, size = 26 }: { state: CoreState; size?: number }) {
  return (
    <svg
      className={`kit-core ${state}`}
      width={size}
      height={size}
      viewBox="0 0 40 40"
      role="img"
      aria-label={CORE_LABELS[state]}
    >
      <circle className="core-track" cx="20" cy="20" r="16" />
      <circle className="core-ring" cx="20" cy="20" r="16" />
      <circle className="core-inner" cx="20" cy="20" r="11" />
      <circle className="core-centre" cx="20" cy="20" r="6" />
    </svg>
  );
}
