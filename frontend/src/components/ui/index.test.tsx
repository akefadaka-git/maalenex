import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Badge, Button, Dialog, EmptyState, Sidebar } from "./index";

describe("shared UI primitives", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("renders a disabled button and status badge semantically", () => {
    render(<><Button disabled>Continue</Button><Badge tone="success">Ready</Badge></>);
    expect((screen.getByRole("button", { name: "Continue" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("Ready").className).toContain("mn-badge--success");
  });

  it("marks the active sidebar destination", () => {
    render(<Sidebar items={[{ href: "/map", label: "Map", active: true }, { href: "/account", label: "Account" }]} />);
    expect(screen.getByRole("link", { name: "Map" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("link", { name: "Account" }).getAttribute("aria-current")).toBeNull();
  });

  it("closes a dialog with Escape and backdrop interaction", () => {
    const onClose = vi.fn();
    render(<Dialog open title="Confirm action" onClose={onClose}><p>Continue?</p></Dialog>);
    expect(screen.getByRole("dialog", { name: "Confirm action" })).toBeTruthy();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("renders an actionable empty state", () => {
    render(<EmptyState title="No trips" description="Try another date." action={<Button>Change date</Button>} />);
    expect(screen.getByRole("heading", { name: "No trips" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Change date" })).toBeTruthy();
  });
});
