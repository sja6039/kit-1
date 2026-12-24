/**
 * Kit's core (M4-10): the one animated thing on screen, showing what Kit is doing so Sam can
 * tell from across the desk. Everything else stays still, which keeps the screen calm.
 */
import type { Phase } from "../bench/conversation";

export type CoreState = "idle" | "listening" | "thinking" | "speaking";

/** Speaking wins over idle; a held key or a question in flight wins over speaking. */
export function coreState(phase: Phase, speaking: boolean): CoreState {
  if (phase === "listening") return "listening";
  if (phase === "thinking") return "thinking";
  return speaking ? "speaking" : "idle";
}

export const CORE_LABELS: Record<CoreState, string> = {
  idle: "Kit is ready",
  listening: "Kit is listening",
  thinking: "Kit is thinking",
  speaking: "Kit is speaking",
};
