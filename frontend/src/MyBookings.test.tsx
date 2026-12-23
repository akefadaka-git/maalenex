import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MyBookings } from "./MyBookings";
import * as api from "./passenger-api";
import type { PassengerBooking } from "./passenger-api";

vi.mock("./passenger-api", () => ({
  listMyBookings: vi.fn(),
  cancelMyBooking: vi.fn(),
  requestBookingChallenge: vi.fn(),
  claimPassengerBooking: vi.fn(),
}));

const booking: PassengerBooking = {
  booking_id: "booking-1", booking_reference: "MN-BOOK-0001", status: "held",
  created_at: "2026-12-23T08:00:00Z", confirmed_at: null,
  hold_expires_at: "2026-12-23T08:10:00Z", can_cancel: true,
  departure_at: "2026-12-24T06:00:00Z", arrival_estimate_at: null,
  passengers: [{ name: "Synthetic Rider", seat: "A1" }],
  fare: { amount_minor_units: 10000, currency_code: "ETB" },
  reservation_reference: null, payment_collected: false, ticket_issued: false, boarding_authorized: false,
};

describe("MyBookings", () => {
  beforeEach(() => {
    vi.mocked(api.listMyBookings).mockResolvedValue({ items: [booking], limit: 100 });
    vi.mocked(api.cancelMyBooking).mockResolvedValue({
      booking_id: booking.booking_id, booking_reference: booking.booking_reference,
      status: "cancelled", payment_collected: false, refund_required: false,
    });
    vi.mocked(api.requestBookingChallenge).mockResolvedValue({
      challenge_id: "challenge-1", accepted: true, expires_in_seconds: 600,
    });
    vi.mocked(api.claimPassengerBooking).mockResolvedValue({
      booking_id: booking.booking_id, linked: true, status: "held",
    });
  });
  afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.clearAllMocks(); vi.unstubAllEnvs(); });

  it("shows loading then the signed-in account's booking results", async () => {
    render(<MyBookings language="en" onClose={() => {}} />);
    expect(screen.getByText("Loading your bookings…")).toBeTruthy();
    await waitFor(() => expect(screen.getByText("MN-BOOK-0001")).toBeTruthy());
  });
  it("shows an explicit empty state", async () => {
    vi.mocked(api.listMyBookings).mockResolvedValue({ items: [], limit: 100 });
    render(<MyBookings language="en" onClose={() => {}} />);
    await waitFor(() => expect(screen.getByText("No bookings found")).toBeTruthy());
  });
  it("shows errors and supports manual retry", async () => {
    vi.mocked(api.listMyBookings).mockRejectedValueOnce(new Error("network unavailable"));
    render(<MyBookings language="en" onClose={() => {}} />);
    await waitFor(() => expect(screen.getByText("network unavailable")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
    await waitFor(() => expect(screen.getByText("MN-BOOK-0001")).toBeTruthy());
  });
  it("displays the server-provided hold expiry", async () => {
    render(<MyBookings language="en" onClose={() => {}} />);
    await waitFor(() => expect(screen.getByText("MN-BOOK-0001")).toBeTruthy());
    expect(screen.getByText(/Hold expires:/)).toBeTruthy();
  });
  it("does not update component state after unmount during a pending refresh", async () => {
    let resolveList!: (value: { items: typeof booking[]; limit: number }) => void;
    const pending = new Promise<{ items: typeof booking[]; limit: number }>((resolve) => { resolveList = resolve; });
    vi.mocked(api.listMyBookings).mockReturnValue(pending);
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
    const view = render(<MyBookings language="en" onClose={() => {}} />);
    view.unmount();
    await act(async () => { resolveList({ items: [booking], limit: 100 }); });
    expect(consoleError).not.toHaveBeenCalled();
  });
  it("filters bookings by status", async () => {
    render(<MyBookings language="en" onClose={() => {}} />);
    await waitFor(() => expect(screen.getByText("MN-BOOK-0001")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "reserved" }));
    expect(screen.queryByText("MN-BOOK-0001")).toBeNull();
  });
  it("cancels only a server-authorized hold and refreshes authoritative state", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<MyBookings language="en" onClose={() => {}} />);
    await waitFor(() => expect(screen.getByText("MN-BOOK-0001")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Cancel hold" }));
    await waitFor(() => expect(api.cancelMyBooking).toHaveBeenCalledWith("booking-1"));
    expect(api.listMyBookings).toHaveBeenCalledTimes(2);
  });
  it("does not expose cancellation when the server disallows it", async () => {
    vi.mocked(api.listMyBookings).mockResolvedValue({ items: [{ ...booking, can_cancel: false }], limit: 100 });
    render(<MyBookings language="en" onClose={() => {}} />);
    await waitFor(() => expect(screen.getByText("MN-BOOK-0001")).toBeTruthy());
    expect(screen.queryByRole("button", { name: "Cancel hold" })).toBeNull();
  });
  it("claims a guest booking only after verification and refreshes", async () => {
    render(<MyBookings language="en" onClose={() => {}} />);
    await waitFor(() => expect(screen.getByText("MN-BOOK-0001")).toBeTruthy());
    fireEvent.change(screen.getByLabelText("Booking reference"), { target: { value: "MN-BOOK-0001" } });
    fireEvent.change(screen.getByLabelText("Registered booking phone"), { target: { value: "+251911000001" } });
    fireEvent.click(screen.getByRole("button", { name: "Request verification" }));
    await waitFor(() => expect(api.requestBookingChallenge).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText("Six-digit verification code"), { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: "Verify and link" }));
    await waitFor(() => expect(api.claimPassengerBooking).toHaveBeenCalledWith("challenge-1", "123456"));
    expect(api.listMyBookings).toHaveBeenCalledTimes(2);
  });
  it("keeps existing booking state when a claim fails", async () => {
    vi.mocked(api.claimPassengerBooking).mockRejectedValue(new Error("verification rejected"));
    render(<MyBookings language="en" onClose={() => {}} />);
    await waitFor(() => expect(screen.getByText("MN-BOOK-0001")).toBeTruthy());
    fireEvent.change(screen.getByLabelText("Booking reference"), { target: { value: "MN-BOOK-0001" } });
    fireEvent.change(screen.getByLabelText("Registered booking phone"), { target: { value: "+251911000001" } });
    fireEvent.click(screen.getByRole("button", { name: "Request verification" }));
    await waitFor(() => expect(api.requestBookingChallenge).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText("Six-digit verification code"), { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: "Verify and link" }));
    await waitFor(() => expect(screen.getByText("verification rejected")).toBeTruthy());
    expect(screen.getByText("MN-BOOK-0001")).toBeTruthy();
    expect(api.listMyBookings).toHaveBeenCalledTimes(1);
  });
  it("never displays a synthetic verification code in production", async () => {
    vi.stubEnv("PROD", true);
    vi.mocked(api.requestBookingChallenge).mockResolvedValue({
      challenge_id: "challenge-1", accepted: true, expires_in_seconds: 600, synthetic_test_code: "123456",
    });
    render(<MyBookings language="en" onClose={() => {}} />);
    await waitFor(() => expect(screen.getByText("MN-BOOK-0001")).toBeTruthy());
    fireEvent.change(screen.getByLabelText("Booking reference"), { target: { value: "MN-BOOK-0001" } });
    fireEvent.change(screen.getByLabelText("Registered booking phone"), { target: { value: "+251911000001" } });
    fireEvent.click(screen.getByRole("button", { name: "Request verification" }));
    await waitFor(() => expect(api.requestBookingChallenge).toHaveBeenCalled());
    expect(screen.queryByText("123456")).toBeNull();
  });
});
