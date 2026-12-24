/**
 * What the screen shows about the current question, as a pure reducer so every transition
 * is tested: ready → listening (key held) → thinking (key released) → answered or a notice.
 * It also keeps this session's chat (M4-08), in memory only: it's gone when the app closes,
 * and the server's history is where past questions are kept.
 */
import type { AskReply, Source } from "../api/client";
import { safeHttpsUrl } from "../tabs/tabs";
import { safetyNote } from "./actions";

export type Phase = "ready" | "listening" | "thinking";

/** One bubble in the chat, in the order they happened. */
export type ChatMessage =
  | { id: number; from: "sam"; text: string }
  | { id: number; from: "safety"; text: string }
  | {
      id: number;
      from: "kit";
      /** The answer up to its "Why:" line; the reason, if any, is shown quieter below. */
      text: string;
      why: string | null;
      sources: Source[];
      costUsd: number;
    }
  | { id: number; from: "notice"; text: string; tone: "info" | "error" };

/** Enough for a long session at the bench; older bubbles drop off the top. */
export const MAX_MESSAGES = 80;

export interface ConversationState {
  phase: Phase;
  /** What Kit heard, for the last question. */
  transcript: string | null;
  /** Kit's answer to the last question. */
  answer: { text: string; costUsd: number; sources: Source[]; safety: string | null } | null;
  /** A message instead of an answer: not answered, or something went wrong. */
  notice: { message: string; tone: "info" | "error" } | null;
  /** This session's chat, oldest first. */
  messages: ChatMessage[];
  nextId: number;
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
  messages: [],
  nextId: 1,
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
        const answer = {
          text: event.reply.text,
          costUsd: event.reply.cost_usd,
          sources: (event.reply.sources ?? []).filter((source) => safeHttpsUrl(source.url)),
          safety: safetyNote(event.reply.actions),
        };
        const { said, why } = splitWhy(answer.text);
        return withMessages(
          {
            ...state,
            phase: "ready",
            transcript: event.reply.transcript,
            answer,
            notice: null,
          },
          [
            { from: "sam", text: event.reply.transcript },
            // The safety note comes first, in its own bubble, as it's heard first (PRD F-8).
            ...(answer.safety ? [{ from: "safety" as const, text: answer.safety }] : []),
            { from: "kit", text: said, why, sources: answer.sources, costUsd: answer.costUsd },
          ],
        );
      }
      // Keep the last answer on screen; the notice says why this one wasn't answered.
      return withMessages(
        { ...state, phase: "ready", notice: { message: event.reply.message, tone: "info" } },
        [{ from: "notice", text: event.reply.message, tone: "info" }],
      );
    case "failed":
      return withMessages(
        { ...state, phase: "ready", notice: { message: event.message, tone: "error" } },
        [{ from: "notice", text: event.message, tone: "error" }],
      );
    case "cancelled":
      return { ...state, phase: "ready" };
  }
}

/** A message before it's numbered: Omit applied to each kind of message in turn. */
type Unnumbered<M> = M extends unknown ? Omit<M, "id"> : never;
type NewMessage = Unnumbered<ChatMessage>;

function withMessages(state: ConversationState, added: NewMessage[]): ConversationState {
  let nextId = state.nextId;
  const numbered = added.map((message) => ({ ...message, id: nextId++ }));
  return {
    ...state,
    messages: [...state.messages, ...numbered].slice(-MAX_MESSAGES),
    nextId,
  };
}

/** The answer and its "Why:" line, apart (the same split as speaking without the why). */
export function splitWhy(text: string): { said: string; why: string | null } {
  const at = text.search(/(^|\s)Why:/);
  if (at === -1) return { said: text, why: null };
  const said = text.slice(0, at).trim();
  // An answer that is nothing but a "Why:" stays one piece.
  return said ? { said, why: text.slice(at).trim() } : { said: text, why: null };
}
