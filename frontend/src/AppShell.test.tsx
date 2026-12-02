import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import AppShell from "./AppShell";

describe("unified application shell", () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("renders shared navigation and hides the inbox for signed-out users", () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false }));
    render(<AppShell authenticated={false} active="journey"><p>Journey content</p></AppShell>);
    expect(screen.getByRole("navigation", { name: "ዋና አሰሳ" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "ጉዞ" }).getAttribute("aria-current")).toBe("page");
    expect(screen.queryByRole("link", { name: "ማሳወቂያዎች" })).toBeNull();
  });

  it("shows the passenger inbox link for an authenticated passenger", () => {
    vi.stubGlobal("fetch", vi.fn());
    render(<AppShell authenticated active="notifications"><p>Inbox content</p></AppShell>);
    expect(screen.getByRole("link", { name: "ማሳወቂያዎች" }).getAttribute("aria-current")).toBe("page");
  });
});
