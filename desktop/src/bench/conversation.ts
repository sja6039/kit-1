/**
 * What the screen shows about the current question, as a pure reducer so every transition
 * is tested: ready → listening (key held) → thinking (key released) → answered or a notice.
 */
import type { AskReply, Source } from "../api/client";
import { safeHttpsUrl } from "../tabs/tabs";
import { safetyNote } from "./actions";

export type Phase = "ready" | "listening" | "thinking";

export interface ConversationState {
  phase: Phase;
  /** What Kit heard, for the last question. */
  transcript: string | null;
  /** Kit's answer to the last question. */
  answer: { text: string; costUsd: number; sources: Source[]; safety: string | null } | null;
  /** A message instead of an answer: not answered, or something went wrong. */
  notice: { message: string; tone: "info" | "error" } | null;
}

export type ConversationEvent =
  | { type: "pressed" }
  | { type: "released" }
  | { type: "replied"; reply: AskReply }
  | { type: "failed"; message: string }
  | { type: "cancelled" };

export const initialConversation: ConversationState = {
  phase: "ready",
  transcript: null,
  answer: null,
  notice: null,
};

export function conversationReducer(
  state: ConversationState,
  event: ConversationEvent,
): ConversationState {
  switch (event.type) {
    case "pressed":
      // A held key repeats; and a new question can't start while one is in flight.
      if (state.phase !== "ready") return state;
      return { ...state, phase: "listening", notice: null };
    case "released":
      if (state.phase !== "listening") return state;
      return { ...state, phase: "thinking" };
    case "replied":
      if (state.phase !== "thinking") return state;
      if (event.reply.answered) {
        return {
          phase: "ready",
          transcript: event.reply.transcript,
          answer: {
            text: event.reply.text,
            costUsd: event.reply.cost_usd,
            sources: (event.reply.sources ?? []).filter((source) => safeHttpsUrl(source.url)),
            safety: safetyNote(event.reply.actions),
          },
          notice: null,
        };
      }
      // Keep the last answer on screen; the notice says why this one wasn't answered.
      return { ...state, phase: "ready", notice: { message: event.reply.message, tone: "info" } };
    case "failed":
      return { ...state, phase: "ready", notice: { message: event.message, tone: "error" } };
    case "cancelled":
      return { ...state, phase: "ready" };
  }
}
