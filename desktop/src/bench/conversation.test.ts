import { describe, expect, it } from "vitest";
import {
  conversationReducer as reduce,
  initialConversation,
  type ConversationEvent,
  type ConversationState,
} from "./conversation";

function run(...events: ConversationEvent[]): ConversationState {
  return events.reduce(reduce, initialConversation);
}

const answered: ConversationEvent = {
  type: "replied",
  reply: {
    answered: true,
    transcript: "what's ohm's law?",
    text: "V = IR.",
    actions: [],
    cost_usd: 0.012,
  },
};

describe("conversation", () => {
  it("goes ready → listening → thinking → ready with the answer", () => {
    expect(run({ type: "pressed" }).phase).toBe("listening");
    expect(run({ type: "pressed" }, { type: "released" }).phase).toBe("thinking");

    const done = run({ type: "pressed" }, { type: "released" }, answered);

    expect(done).toEqual({
      phase: "ready",
      transcript: "what's ohm's law?",
      answer: { text: "V = IR.", costUsd: 0.012, sources: [], safety: null },
      notice: null,
    });
  });

  it("keeps the safety note with the answer", () => {
    const risky: ConversationEvent = {
      type: "replied",
      reply: {
        answered: true,
        transcript: "can I open the PSU?",
        text: "Yes, once it's discharged.",
        actions: [{ type: "safety", message: "Unplug it first." }],
        cost_usd: 0.01,
      },
    };
    const done = run({ type: "pressed" }, { type: "released" }, risky);
    expect(done.answer?.safety).toBe("Unplug it first.");
  });

  it("ignores key repeats while listening and presses while thinking", () => {
    const listening = run({ type: "pressed" });
    expect(reduce(listening, { type: "pressed" })).toBe(listening);

    const thinking = run({ type: "pressed" }, { type: "released" });
    expect(reduce(thinking, { type: "pressed" })).toBe(thinking);
  });

  it("ignores a release without a press", () => {
    expect(run({ type: "released" })).toBe(initialConversation);
  });

  it("keeps the last answer and shows the reason when not answered", () => {
    const state = run(
      { type: "pressed" },
      { type: "released" },
      answered,
      { type: "pressed" },
      { type: "released" },
      {
        type: "replied",
        reply: { answered: false, reason: "no_speech", message: "I didn't hear anything." },
      },
    );

    expect(state.answer?.text).toBe("V = IR.");
    expect(state.notice).toEqual({ message: "I didn't hear anything.", tone: "info" });
    expect(state.phase).toBe("ready");
  });

  it("shows failures as errors and returns to ready", () => {
    const state = run(
      { type: "pressed" },
      { type: "failed", message: "Can't use the microphone." },
    );

    expect(state.phase).toBe("ready");
    expect(state.notice?.tone).toBe("error");
  });

  it("clears the notice when a new question starts", () => {
    const state = run({ type: "pressed" }, { type: "failed", message: "x" }, { type: "pressed" });

    expect(state.notice).toBeNull();
  });

  it("keeps only https sources with the answer", () => {
    const state = run(
      { type: "pressed" },
      { type: "released" },
      {
        type: "replied",
        reply: {
          answered: true,
          transcript: "q",
          text: "a",
          actions: [],
          sources: [
            { url: "https://www.ti.com/product/NE555", title: "NE555" },
            { url: "http://insecure.example", title: "no" },
          ],
          cost_usd: 0.02,
        },
      },
    );
    expect(state.answer?.sources).toEqual([
      { url: "https://www.ti.com/product/NE555", title: "NE555" },
    ]);
  });
});
