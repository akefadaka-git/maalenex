import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import AccountPage from "./AccountPage";

describe("passenger account experience", () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    document.cookie = "mnm_passenger_csrf=; Max-Age=0; path=/";
  });

  it("supports registration and displays the authenticated account", async () => {
    const session = {
      id: "passenger-1", display_name: "Test Passenger",
      login_identifier: "test@example.test", contact_verified: false,
      expires_at: "2026-12-02T12:00:00Z",
    };
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: false })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ id: "passenger-1" }) })
      .mockResolvedValueOnce({ ok: true, json: async () => session });
    vi.stubGlobal("fetch", fetchMock);
    render(<AccountPage />);
    await waitFor(() => expect(screen.getByRole("button", { name: "አዲስ መለያ ፍጠር" })).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "አዲስ መለያ ፍጠር" }));
    fireEvent.change(screen.getByLabelText("ሙሉ ስም"), { target: { value: "Test Passenger" } });
    fireEvent.change(screen.getByLabelText("ኢሜይል ወይም ዓለም አቀፍ ስልክ"), { target: { value: "test@example.test" } });
    fireEvent.change(screen.getByLabelText("የይለፍ ቃል"), { target: { value: "passenger-test-1" } });
    fireEvent.click(screen.getByRole("button", { name: "መለያ ፍጠር" }));
    await waitFor(() => expect(screen.getByText("Test Passenger")).toBeTruthy());
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/passenger/auth/register", expect.objectContaining({ method: "POST" }));
  });
  
  it("opens My Bookings from the authenticated passenger account", async () => {
    const session = {
      id: "passenger-1", display_name: "Test Passenger",
      login_identifier: "test@example.test", contact_verified: false,
      expires_at: "2026-12-02T12:00:00Z",
    };
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/passenger/auth/sessions/current")) {
        return Promise.resolve({ ok: true, json: async () => session });
      }
      if (url.includes("/passenger/bookings")) {
        return Promise.resolve({ ok: true, json: async () => ({ items: [], limit: 100 }) });
      }
      return Promise.resolve({ ok: true, json: async () => ({}) });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<AccountPage />);
    await waitFor(() => expect(screen.getByText("Test Passenger")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Switch language to English" }));
    fireEvent.click(screen.getByRole("button", { name: "My bookings" }));
    await waitFor(() => expect(screen.getByRole("heading", { name: "My Bookings" })).toBeTruthy());
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/passenger/bookings", expect.any(Object));
  });
});
