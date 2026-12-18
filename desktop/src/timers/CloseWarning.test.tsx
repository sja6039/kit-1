// @vitest-environment jsdom
import { act, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { CloseWarning } from "./CloseWarning";
import { TimerStore } from "./store";

describe("CloseWarning (plain browser)", () => {
  const store = new TimerStore();
  afterEach(() => {
    store.dispose();
  });

  function closing(): boolean {
    const event = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(event);
    return event.defaultPrevented;
  }

  it("lets the page go with no timers, and holds it with one running", () => {
    render(<CloseWarning timers={store} />);
    expect(closing()).toBe(false);

    act(() => {
      store.apply([
        { type: "set_timer", id: "t1", label: "glue", fire_at: "2099-01-01T00:00:00Z" },
      ]);
    });
    expect(closing()).toBe(true);
  });
});
