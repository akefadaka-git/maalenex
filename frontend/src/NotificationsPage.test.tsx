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
    let inboxRequest = 0;
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/passenger/auth/sessions/current")) return Promise.resolve({ ok: true });
      if (url.endsWith("/passenger/notifications/notice-1/read")) return Promise.resolve({ ok: true });
      if (url.endsWith("/passenger/notifications/preferences")) return Promise.resolve({ ok: true, json: async () => prefs });
      if (url.endsWith("/passenger/notifications")) {
        inboxRequest += 1;
        const current = inboxRequest === 1 ? inbox : { ...inbox, unread_count: 0, items: [{ ...inbox.items[0], read: true }] };
        return Promise.resolve({ ok: true, json: async () => current });
      }
      return Promise.resolve({ ok: false });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<NotificationsPage />);
    await waitFor(() => expect(screen.getByText("New sign-in")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "አንብብ" }));
    await waitFor(() => expect(screen.getByText("ያልተነበቡ: 0")).toBeTruthy());
  });
});
