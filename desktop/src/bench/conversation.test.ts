import { describe, expect, it } from "vitest";
import {
  MAX_MESSAGES,
  splitWhy,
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
      messages: [
        { id: 1, from: "sam", text: "what's ohm's law?" },
        { id: 2, from: "kit", text: "V = IR.", why: null, sources: [], costUsd: 0.012 },
      ],
      nextId: 3,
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

describe("chat", () => {
  const ask = (text: string, actions: { type: string; [field: string]: unknown }[] = []) =>
    [
      { type: "pressed" },
      { type: "released" },
      {
        type: "replied",
        reply: { answered: true, transcript: `q ${text}`, text, actions, cost_usd: 0.01 },
      },
    ] as ConversationEvent[];

  it("keeps every exchange of the session, back and forth", () => {
    const state = run(...ask("one"), ...ask("two"));
    expect(state.messages.map((m) => `${m.from}:${m.text}`)).toEqual([
      "sam:q one",
      "kit:one",
      "sam:q two",
      "kit:two",
    ]);
  });

  it("puts a safety note in its own bubble before the answer", () => {
    const state = run(...ask("Fine.", [{ type: "safety", message: "Unplug it first." }]));
    expect(state.messages.map((m) => m.from)).toEqual(["sam", "safety", "kit"]);
    expect(state.messages[1].text).toBe("Unplug it first.");
  });

  it("adds a notice bubble when a question isn't answered or fails", () => {
    const state = run(
      { type: "pressed" },
      { type: "released" },
      {
        type: "replied",
        reply: { answered: false, reason: "no_speech", message: "I didn't hear anything." },
      },
      { type: "pressed" },
      { type: "released" },
      { type: "failed", message: "Can't reach the Kit server." },
    );
    expect(state.messages).toEqual([
      { id: 1, from: "notice", text: "I didn't hear anything.", tone: "info" },
      { id: 2, from: "notice", text: "Can't reach the Kit server.", tone: "error" },
    ]);
  });

  it("drops the oldest bubbles past the limit", () => {
    const events = Array.from({ length: MAX_MESSAGES }, (_, i) => ask(String(i))).flat();
    const state = run(...events);
    expect(state.messages).toHaveLength(MAX_MESSAGES);
    expect(state.messages[state.messages.length - 1].text).toBe(String(MAX_MESSAGES - 1));
  });

  it("splits the why from the answer", () => {
    expect(splitWhy("220 ohms. Why: 3 V over 14 mA.")).toEqual({
      said: "220 ohms.",
      why: "Why: 3 V over 14 mA.",
    });
    expect(splitWhy("Just this.")).toEqual({ said: "Just this.", why: null });
    expect(splitWhy("Why: only a reason.")).toEqual({ said: "Why: only a reason.", why: null });
  });
});
