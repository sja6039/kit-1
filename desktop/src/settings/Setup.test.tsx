// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Setup } from "./Setup";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Setup", () => {
  it("checks the address and token with the server before saving", async () => {
    const fetch = vi.fn<typeof globalThis.fetch>(() =>
      Promise.resolve(new Response(JSON.stringify({ items: [], next_before: null }))),
    );
    vi.stubGlobal("fetch", fetch);
    const onSave = vi.fn();
    render(<Setup initial={null} onSave={onSave} />);

    await userEvent.type(screen.getByLabelText("SERVER ADDRESS"), "192.168.1.50");
    await userEvent.type(screen.getByLabelText(/^TOKEN/), "made-up-token");
    await userEvent.click(screen.getByRole("button", { name: "SAVE" }));

    expect(onSave).toHaveBeenCalledWith({
      serverUrl: "http://192.168.1.50:8700",
      token: "made-up-token",
    });
    expect(fetch.mock.calls[0]?.[0]).toBe("http://192.168.1.50:8700/history?limit=1");
  });

  it("shows the server's complaint and doesn't save", async () => {
    vi.stubGlobal("fetch", () => Promise.resolve(new Response("{}", { status: 401 })));
    const onSave = vi.fn();
    render(<Setup initial={null} onSave={onSave} />);

    await userEvent.type(screen.getByLabelText("SERVER ADDRESS"), "kit");
    await userEvent.type(screen.getByLabelText(/^TOKEN/), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "SAVE" }));

    expect((await screen.findByRole("alert")).textContent).toMatch(/KIT_CLIENT_TOKEN/);
    expect(onSave).not.toHaveBeenCalled();
  });

  it("asks twice before deleting all history", async () => {
    const fetch = vi.fn(() => Promise.resolve(new Response(null, { status: 204 })));
    vi.stubGlobal("fetch", fetch);
    render(
      <Setup initial={{ serverUrl: "http://kit:8700", token: "t" }} onSave={() => undefined} />,
    );

    await userEvent.click(screen.getByRole("button", { name: "DELETE ALL HISTORY" }));
    expect(fetch).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: /PRESS AGAIN/ }));
    expect(await screen.findByText("HISTORY DELETED")).toBeTruthy();
    expect(fetch).toHaveBeenCalledWith(
      "http://kit:8700/history",
      expect.objectContaining({ method: "DELETE" }),
    );
  });
});
