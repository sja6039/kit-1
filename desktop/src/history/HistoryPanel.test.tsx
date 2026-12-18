// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import type { HistoryPage, KitClient } from "../api/client";
import { HistoryPanel } from "./HistoryPanel";

afterEach(cleanup);

function fakeClient(pages: Record<string, HistoryPage>) {
  const asked: { q?: string; before?: number | null }[] = [];
  const client: KitClient = {
    health: () => Promise.resolve({ status: "ok", version: "0" }),
    ask: () => Promise.reject(new Error("not used")),
    deleteHistory: () => Promise.resolve(),
    speak: () => Promise.reject(new Error("not used")),
    history: (options = {}) => {
      asked.push(options);
      const key = `${options.q ?? ""}|${String(options.before ?? "")}`;
      return Promise.resolve(pages[key] ?? { items: [], next_before: null });
    },
  };
  return { client, asked };
}

const item = (id: number, transcript: string) => ({
  id,
  asked_at: "2026-12-16T18:10:00Z",
  transcript,
  text: `answer to ${transcript}`,
});

describe("HistoryPanel", () => {
  it("lists newest first, searches, and loads more", async () => {
    const { client } = fakeClient({
      "|": { items: [item(3, "third"), item(2, "second")], next_before: 2 },
      "|2": { items: [item(1, "first")], next_before: null },
      "resistor|": { items: [item(7, "which one is the resistor?")], next_before: null },
    });
    render(<HistoryPanel client={client} onClose={() => undefined} />);

    expect(await screen.findByText("third")).toBeTruthy();
    expect(screen.getByText("second")).toBeTruthy();

    await userEvent.click(screen.getByRole("button", { name: "MORE" }));
    expect(await screen.findByText("first")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "MORE" })).toBeNull();

    await userEvent.type(screen.getByLabelText("Search history"), "resistor");
    expect(await screen.findByText("which one is the resistor?")).toBeTruthy();
    expect(screen.queryByText("third")).toBeNull();
  });

  it("says when there's nothing yet", async () => {
    const { client } = fakeClient({});
    render(<HistoryPanel client={client} onClose={() => undefined} />);

    expect(await screen.findByText("NO QUESTIONS YET")).toBeTruthy();
  });
});
