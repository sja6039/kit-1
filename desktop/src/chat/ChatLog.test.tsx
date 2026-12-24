// @vitest-environment jsdom
// Every question and answer here is made up (CLAUDE.md rule 2).
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ChatMessage } from "../bench/conversation";
import { ChatLog } from "./ChatLog";

const messages: ChatMessage[] = [
  { id: 1, from: "sam", text: "Which resistor for this LED?" },
  { id: 2, from: "safety", text: "Move the battery away from the iron." },
  {
    id: 3,
    from: "kit",
    text: "220 ohms.",
    why: "Why: 3 V over about 14 mA.",
    sources: [{ url: "https://example.com/led.pdf", title: "LED datasheet" }],
    costUsd: 0.021,
  },
];

function renderChat(overrides: Partial<Parameters<typeof ChatLog>[0]> = {}) {
  const onOpenSource = vi.fn();
  render(
    <ChatLog
      messages={messages}
      phase="ready"
      listeningSeconds={0}
      voiceDelay={0.84}
      onOpenSource={onOpenSource}
      {...overrides}
    />,
  );
  return { onOpenSource };
}

describe("ChatLog", () => {
  afterEach(cleanup);

  it("shows Sam's question, the safety note first, then Kit's answer and its why", () => {
    renderChat();
    const texts = screen.getAllByText(/./, { selector: ".bubble p" }).map((p) => p.textContent);
    expect(texts).toEqual([
      "Which resistor for this LED?",
      "Move the battery away from the iron.",
      "220 ohms.",
      "Why: 3 V over about 14 mA.",
    ]);
    expect(screen.getByRole("alert").textContent).toContain("SAFETY");
    expect(screen.getByText(/\$0\.021 · VOICE IN 0\.84s/)).toBeTruthy();
  });

  it("opens a source as a tab", () => {
    const { onOpenSource } = renderChat();
    fireEvent.click(screen.getByRole("button", { name: /LED datasheet/ }));
    expect(onOpenSource).toHaveBeenCalledWith({
      url: "https://example.com/led.pdf",
      title: "LED datasheet",
    });
  });

  it("shows a pending bubble while listening and Kit thinking after release", () => {
    renderChat({ phase: "listening", listeningSeconds: 3 });
    expect(screen.getByText("● LISTENING 3s")).toBeTruthy();
    cleanup();
    renderChat({ phase: "thinking" });
    expect(screen.getByLabelText("Kit is thinking")).toBeTruthy();
  });

  it("invites a question when the chat is empty", () => {
    renderChat({ messages: [] });
    expect(screen.getByText("ASK KIT ANYTHING ABOUT YOUR BENCH.")).toBeTruthy();
  });
});
