// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { StartupCheck } from "./StartupCheck";

describe("StartupCheck", () => {
  afterEach(cleanup);

  it("says Kit is online and lists each check", () => {
    render(<StartupCheck lines={["SERVER CONNECTED", "2 TIMERS RUNNING"]} />);
    const status = screen.getByRole("status");
    expect(status.textContent).toContain("KIT ONLINE");
    expect(screen.getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "✓ SERVER CONNECTED",
      "✓ 2 TIMERS RUNNING",
    ]);
  });
});
