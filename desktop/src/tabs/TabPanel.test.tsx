// @vitest-environment jsdom
import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useReducer } from "react";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import type { TabHost } from "./host";
import { TabPanel } from "./TabPanel";
import { initialTabs, tabsReducer, type TabsEvent } from "./tabs";

afterEach(cleanup);
beforeAll(() => {
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
});

function fakeHost() {
  const calls: string[] = [];
  const host: TabHost = {
    open: (id, url) => {
      calls.push(`open ${id} ${url}`);
      return Promise.resolve();
    },
    showOnly: (id: string | null) => {
      calls.push(`show ${String(id)}`);
      return Promise.resolve();
    },
    close: (id) => {
      calls.push(`close ${id}`);
      return Promise.resolve();
    },
  };
  return { host, calls };
}

function Harness({
  events,
  host,
  covered = false,
}: {
  events: TabsEvent[];
  host: TabHost | null;
  covered?: boolean;
}) {
  const [state, dispatch] = useReducer(tabsReducer, events.reduce(tabsReducer, initialTabs));
  return <TabPanel state={state} dispatch={dispatch} host={host} covered={covered} />;
}

const two: TabsEvent[] = [
  { type: "open", url: "https://www.ti.com/ne555.pdf", title: "NE555 datasheet" },
  { type: "open", url: "https://www.digikey.com/x", title: "LM7805 parts search" },
];

const settle = () => act(() => new Promise((resolve) => setTimeout(resolve, 0)));

describe("TabPanel", () => {
  it("opens each page natively and shows only the active one", async () => {
    const { host, calls } = fakeHost();
    render(<Harness events={two} host={host} />);
    await settle();

    expect(calls).toEqual([
      "open tab-1 https://www.ti.com/ne555.pdf",
      "open tab-2 https://www.digikey.com/x",
      "show tab-2",
    ]);
  });

  it("switches and closes tabs from the strip", async () => {
    const { host, calls } = fakeHost();
    render(<Harness events={two} host={host} />);
    await settle();
    calls.length = 0;

    await userEvent.click(screen.getByRole("tab", { name: "NE555 datasheet" }));
    await settle();
    expect(calls).toEqual(["show tab-1"]);

    calls.length = 0;
    await userEvent.click(screen.getByRole("button", { name: "Close NE555 datasheet" }));
    await settle();
    expect(calls).toEqual(["close tab-1", "show tab-2"]);
    expect(screen.queryByRole("tab", { name: "NE555 datasheet" })).toBeNull();
  });

  it("hides native pages while something covers the panel", async () => {
    const { host, calls } = fakeHost();
    render(<Harness events={two} host={host} covered />);
    await settle();
    expect(calls[calls.length - 1]).toBe("show null");
  });

  it("closes every page when the bench goes away", async () => {
    const { host, calls } = fakeHost();
    const { unmount } = render(<Harness events={two} host={host} />);
    await settle();
    calls.length = 0;
    unmount();
    expect(calls).toEqual(["close tab-1", "close tab-2"]);
  });

  it("uses sandboxed iframes without a native host", () => {
    render(<Harness events={two} host={null} />);
    const frame = screen.getByTitle("LM7805 parts search");
    expect(frame.getAttribute("src")).toBe("https://www.digikey.com/x");
    expect(frame.getAttribute("sandbox")).toContain("allow-scripts");
    expect(screen.getByTitle("NE555 datasheet").hidden).toBe(true);
  });
});
