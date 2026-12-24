// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { CoreState } from "./core";
import { KitCore } from "./KitCore";

describe("KitCore", () => {
  afterEach(cleanup);

  it.each<[CoreState, string]>([
    ["idle", "Kit is ready"],
    ["listening", "Kit is listening"],
    ["thinking", "Kit is thinking"],
    ["speaking", "Kit is speaking"],
  ])("names the %s state for screen readers", (state, label) => {
    render(<KitCore state={state} />);
    expect(screen.getByRole("img", { name: label }).getAttribute("class")).toContain(state);
  });

  it("is Kit's firefly, with the tail as the light and a ring for thinking", () => {
    const { container } = render(<KitCore state="thinking" />);
    expect(container.querySelectorAll(".fly-wing")).toHaveLength(2);
    expect(container.querySelector(".fly-tail")).not.toBeNull();
    expect(container.querySelector(".fly-orbit")).not.toBeNull();
  });
});
