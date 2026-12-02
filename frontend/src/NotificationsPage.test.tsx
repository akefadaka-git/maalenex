import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import NotificationsPage from "./NotificationsPage";

describe("passenger notification inbox", () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("loads an owner-scoped inbox and marks an item read", async () => {
    const inbox = { unread_count: 1, items: [{
      id: "notice-1", notification_type: "account_security",
      title: "New sign-in", body: "A sign-in occurred.",
      resource_type: "passenger_session", resource_reference: "session-1",
      read: false, created_at: "2026-12-02T09:00:00Z",
    }] };
    const prefs = { in_app_enabled: true, email_enabled: false, sms_enabled: false };
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce({ ok: true, json: async () => inbox })
      .mockResolvedValueOnce({ ok: true, json: async () => prefs })
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ ...inbox, unread_count: 0, items: [{ ...inbox.items[0], read: true }] }) })
      .mockResolvedValueOnce({ ok: true, json: async () => prefs });
    vi.stubGlobal("fetch", fetchMock);
    render(<NotificationsPage />);
    await waitFor(() => expect(screen.getByText("New sign-in")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "አንብብ" }));
    await waitFor(() => expect(screen.getByText("ያልተነበቡ: 0")).toBeTruthy());
  });
});
