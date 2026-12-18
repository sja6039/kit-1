// @vitest-environment jsdom
// Every note here is made up (CLAUDE.md rule 2).
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { KitError, type KitClient, type Note } from "../api/client";
import { unusedClient } from "../testing/unusedClient";
import { NotesPanel } from "./NotesPanel";

afterEach(cleanup);

const note = (id: number, project: string, text: string): Note => ({
  id,
  project,
  text,
  noted_at: "2026-12-15T23:10:00Z",
});

function fakeNotebook(current: string | null = "LED cube") {
  let notes = [note(2, "LED cube", "pin 4 is TX"), note(1, "Clock", "regulator is an LDO")];
  const asked: { project?: string | null; q?: string }[] = [];
  const client: KitClient = {
    ...unusedClient,
    projects: () => Promise.resolve({ names: ["Clock", "LED cube"], current }),
    notes: (options = {}) => {
      asked.push(options);
      return Promise.resolve(
        notes.filter(
          (n) =>
            (!options.project || n.project === options.project) &&
            (!options.q || n.text.includes(options.q)),
        ),
      );
    },
    updateNote: (id, text) => {
      notes = notes.map((n) => (n.id === id ? { ...n, text } : n));
      const saved = notes.find((n) => n.id === id);
      return saved ? Promise.resolve(saved) : Promise.reject(new KitError("There's no note.", 404));
    },
    deleteNote: (id) => {
      notes = notes.filter((n) => n.id !== id);
      return Promise.resolve();
    },
  };
  return { client, asked, notes: () => notes };
}

describe("NotesPanel", () => {
  it("opens on the current project, and can show every project", async () => {
    const { client } = fakeNotebook();
    render(<NotesPanel client={client} onClose={() => undefined} />);

    expect(await screen.findByText("pin 4 is TX")).toBeTruthy();
    expect(screen.queryByText("regulator is an LDO")).toBeNull();

    await userEvent.selectOptions(screen.getByLabelText("Project"), "");
    expect(await screen.findByText("regulator is an LDO")).toBeTruthy();
  });

  it("starts on all projects when none is current, and searches", async () => {
    const { client, asked } = fakeNotebook(null);
    render(<NotesPanel client={client} onClose={() => undefined} />);
    expect(await screen.findByText("regulator is an LDO")).toBeTruthy();

    await userEvent.type(screen.getByLabelText("Search notes"), "pin");
    await waitFor(() => {
      expect(screen.queryByText("regulator is an LDO")).toBeNull();
    });
    expect(asked[asked.length - 1]).toEqual({ project: null, q: "pin" });
  });

  it("edits a note in place", async () => {
    const { client, notes } = fakeNotebook();
    render(<NotesPanel client={client} onClose={() => undefined} />);
    await userEvent.click(await screen.findByRole("button", { name: "Edit note: pin 4 is TX" }));

    const box = screen.getByLabelText("Note text");
    await userEvent.clear(box);
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "SAVE" }).disabled).toBe(true);
    await userEvent.type(box, "pin 4 is RX");
    await userEvent.click(screen.getByRole("button", { name: "SAVE" }));

    expect(await screen.findByText("pin 4 is RX")).toBeTruthy();
    expect(notes().find((n) => n.id === 2)?.text).toBe("pin 4 is RX");
  });

  it("deletes only after a second, explicit click", async () => {
    const { client, notes } = fakeNotebook();
    render(<NotesPanel client={client} onClose={() => undefined} />);
    await userEvent.click(await screen.findByRole("button", { name: "Delete note: pin 4 is TX" }));
    expect(notes()).toHaveLength(2);

    await userEvent.click(screen.getByRole("button", { name: "KEEP" }));
    expect(screen.getByText("pin 4 is TX")).toBeTruthy();

    await userEvent.click(screen.getByRole("button", { name: "Delete note: pin 4 is TX" }));
    await userEvent.click(screen.getByRole("button", { name: "YES, DELETE" }));
    await waitFor(() => {
      expect(screen.queryByText("pin 4 is TX")).toBeNull();
    });
    expect(notes()).toHaveLength(1);
  });

  it("explains how to start when there are no notes at all", async () => {
    const client: KitClient = {
      ...unusedClient,
      projects: () => Promise.resolve({ names: [], current: null }),
      notes: () => Promise.resolve([]),
    };
    render(<NotesPanel client={client} onClose={() => undefined} />);
    expect(await screen.findByText(/NO NOTES YET/)).toBeTruthy();
  });

  it("shows the server's problem", async () => {
    const client: KitClient = {
      ...unusedClient,
      projects: () => Promise.reject(new KitError("Can't reach the Kit server.", 0)),
      notes: () => Promise.reject(new KitError("Can't reach the Kit server.", 0)),
    };
    render(<NotesPanel client={client} onClose={() => undefined} />);
    expect(await screen.findByText("Can't reach the Kit server.")).toBeTruthy();
  });
});
