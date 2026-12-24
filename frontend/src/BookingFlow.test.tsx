import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const locations = [
  { id: "origin", name: "Jinka", type: "city" },
  { id: "destination", name: "Wolaita Sodo", type: "city" },
];
const tripA = {
  id: "trip-a", departure_at: "2026-12-24T06:00:00Z", arrival_estimate_at: null,
  boarding_model: "Jinka Bus Terminal", available_seats: 2, availability_as_of: "2026-12-23T00:00:00Z",
  fare: { amount_minor_units: 250000, currency_code: "ETB" as const },
  reservation_only: true, ticketing_enabled: false as const, payment_enabled: false as const,
};
const tripB = { ...tripA, id: "trip-b", boarding_model: "Jinka Central Station" };
const bookingDetails = {
  booking_id: "booking-1", booking_reference: "MN-BOOK-0001", status: "held",
  passengers: [{ name: "Synthetic Rider", seat: "A1" }],
  fare: { amount_minor_units: 250000, currency_code: "ETB" as const },
  payment_enabled: false as const, ticketing_enabled: false as const, boarding_authorized: false as const,
  reservation: null,
};
const reply = (body: unknown, ok = true) => ({ ok, json: async () => body });

function createFetch(options: {
  trips?: typeof tripA[];
  seats?: Array<{ trip_seat_id: string; seat_code: string; available: boolean }>;
  seatFailure?: boolean;
  hold?: (init?: RequestInit) => Promise<unknown>;
  challenge?: (init?: RequestInit) => Promise<unknown>;
  verify?: (init?: RequestInit) => Promise<unknown>;
  reservation?: (init?: RequestInit) => Promise<unknown>;
} = {}) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.includes("/catalog/locations")) return reply(locations);
    if (url.includes("/passenger/auth/sessions/current")) return reply({}, false);
    if (url.includes("/trips/search")) return reply(options.trips ?? [tripA]);
    if (url.includes("/trips/trip-a/seats")) return options.seatFailure ? reply({}, false) : reply(options.seats ?? [
      { trip_seat_id: "seat-a1", seat_code: "A1", available: true },
      { trip_seat_id: "seat-a2", seat_code: "A2", available: true },
    ]);
    if (url.includes("/trips/trip-b/seats")) return reply([
      { trip_seat_id: "seat-b1", seat_code: "B1", available: true },
    ]);
    if (url.includes("/bookings/holds")) return options.hold ? await options.hold(init) : reply({
      booking_id: "booking-1", booking_reference: "MN-BOOK-0001", status: "held",
      hold_expires_at: "2026-12-23T08:10:00Z",
    });
    if (url.includes("/passenger-access/challenges/") && url.endsWith("/verify")) {
      return options.verify ? await options.verify(init) : reply({ booking_id: "booking-1" });
    }
    if (url.endsWith("/passenger-access/challenges")) {
      return options.challenge ? await options.challenge(init) : reply({ challenge_id: "challenge-1", synthetic_test_code: "123456" });
    }
    if (url === "/api/v1/bookings/booking-1" || url.endsWith("/bookings/booking-1")) return reply(bookingDetails);
    if (url.includes("/bookings/booking-1/support-cases")) return reply([]);
    if (url.includes("/bookings/booking-1/reservation")) {
      return options.reservation ? await options.reservation(init) : reply({
        reservation_reference: "RES-0001", qr_payload_version: 1,
        qr_payload_reference: "QR-0001", status: "reserved",
        payment_collected: false, travel_ticket_issued: false, boarding_authorized: false,
      });
    }
    return reply({}, false);
  });
  return fetchMock;
}

async function openJourney(fetchMock: ReturnType<typeof createFetch>, tripCount = 1) {
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  await waitFor(() => expect(screen.getAllByRole("option", { name: "Wolaita Sodo" }).length).toBeGreaterThan(0));
  fireEvent.click(screen.getByRole("button", { name: "Switch language to English" }));
  fireEvent.click(screen.getByRole("button", { name: "Search trips" }));
  await waitFor(() => expect(screen.getAllByRole("button", { name: "Choose seats" })).toHaveLength(tripCount));
}

async function chooseFirstTrip() {
  fireEvent.click(screen.getAllByRole("button", { name: "Choose seats" })[0]);
  await waitFor(() => expect(screen.getByRole("button", { name: "A1" })).toBeTruthy());
}

async function createOneSeatHold() {
  await chooseFirstTrip();
  fireEvent.click(screen.getByRole("button", { name: "A1" }));
  fireEvent.change(screen.getByLabelText("Full name"), { target: { value: "Synthetic Contact" } });
  fireEvent.change(screen.getByLabelText("Phone"), { target: { value: "+251911000001" } });
  fireEvent.change(screen.getByLabelText("Passenger name 1"), { target: { value: "Synthetic Rider" } });
  fireEvent.click(screen.getByRole("button", { name: "Hold seats" }));
}

describe("integrated passenger booking flow", () => {
  afterEach(() => {
    cleanup();
    sessionStorage.clear();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    document.cookie = "mnm_booking_csrf=; Max-Age=0; path=/";
  });

  it("distinguishes empty seat inventory from a loading state", async () => {
    const fetchMock = createFetch({ seats: [] });
    await openJourney(fetchMock);
    fireEvent.click(screen.getByRole("button", { name: "Choose seats" }));
    await waitFor(() => expect(screen.getByText("No seats are available for this trip.")).toBeTruthy());
  });

  it("shows an inventory error instead of treating failure as an empty result", async () => {
    const fetchMock = createFetch({ seatFailure: true });
    await openJourney(fetchMock);
    fireEvent.click(screen.getByRole("button", { name: "Choose seats" }));
    await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
  });

  it("resizes passenger inputs and enforces the requested seat count", async () => {
    const fetchMock = createFetch();
    await openJourney(fetchMock);
    await chooseFirstTrip();
    fireEvent.change(screen.getByLabelText("Passengers"), { target: { value: "2" } });
    expect(screen.getByLabelText("Passenger name 1")).toBeTruthy();
    expect(screen.getByLabelText("Passenger name 2")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "A1" }));
    expect((screen.getByRole("button", { name: "Hold seats" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "A2" }));
    expect(screen.getByText("Selected: 2 / 2")).toBeTruthy();
  });

  it("clears stale seat selections and booking state when the trip changes", async () => {
    const fetchMock = createFetch({ trips: [tripA, tripB] });
    await openJourney(fetchMock, 2);
    await chooseFirstTrip();
    fireEvent.click(screen.getByRole("button", { name: "A1" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Choose seats" })[1]);
    await waitFor(() => expect(screen.getByRole("button", { name: "B1" })).toBeTruthy());
    expect(screen.getByText("Selected: 0 / 1")).toBeTruthy();
    expect(screen.getByRole("button", { name: "B1" }).getAttribute("aria-pressed")).toBe("false");
    expect(screen.queryByText("MN-BOOK-0001")).toBeNull();
  });

  it("reuses the same idempotency key after a retriable hold failure", async () => {
    const keys: string[] = [];
    let attempts = 0;
    const fetchMock = createFetch({ hold: async (init) => {
      keys.push(new Headers(init?.headers).get("Idempotency-Key") ?? "");
      attempts += 1;
      return attempts === 1 ? reply({}, false) : reply({
        booking_id: "booking-1", booking_reference: "MN-BOOK-0001", status: "held",
        hold_expires_at: "2026-12-23T08:10:00Z",
      });
    }});
    await openJourney(fetchMock);
    await createOneSeatHold();
    await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Hold seats" }));
    await waitFor(() => expect(screen.getByText("MN-BOOK-0001")).toBeTruthy());
    expect(keys).toHaveLength(2);
    expect(keys[0]).toBeTruthy();
    expect(keys[1]).toBe(keys[0]);
  });

  it("allows contact challenge retry after a failed challenge request", async () => {
    let attempts = 0;
    const fetchMock = createFetch({ challenge: async () => {
      attempts += 1;
      return attempts === 1 ? reply({}, false) : reply({ challenge_id: "challenge-1" });
    }});
    await openJourney(fetchMock);
    await createOneSeatHold();
    await waitFor(() => expect(screen.getByText("MN-BOOK-0001")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Request contact verification code" }));
    await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Request contact verification code" }));
    await waitFor(() => expect(screen.getByLabelText("Verification code")).toBeTruthy());
    expect(attempts).toBe(2);
  });

  it("does not open booking details when challenge verification is invalid", async () => {
    const fetchMock = createFetch({ verify: async () => reply({}, false) });
    await openJourney(fetchMock);
    await createOneSeatHold();
    await waitFor(() => expect(screen.getByText("MN-BOOK-0001")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Request contact verification code" }));
    await waitFor(() => expect(screen.getByLabelText("Verification code")).toBeTruthy());
    fireEvent.change(screen.getByLabelText("Verification code"), { target: { value: "000000" } });
    fireEvent.click(screen.getByRole("button", { name: "Verify" }));
    await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
    expect(fetchMock.mock.calls.some(([input]) => String(input) === "/api/v1/bookings/booking-1")).toBe(false);
  });

  it("shows reservation only after the server confirms it", async () => {
    const fetchMock = createFetch();
    await openJourney(fetchMock);
    await createOneSeatHold();
    await waitFor(() => expect(screen.getByText("MN-BOOK-0001")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Request contact verification code" }));
    await waitFor(() => expect(screen.getByLabelText("Verification code")).toBeTruthy());
    fireEvent.change(screen.getByLabelText("Verification code"), { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: "Verify" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Confirm reservation" })).toBeTruthy());
    document.cookie = "mnm_booking_csrf=csrf-test; path=/";
    fireEvent.click(screen.getByRole("button", { name: "Confirm reservation" }));
    await waitFor(() => expect(screen.getByText("RES-0001")).toBeTruthy());
    expect(fetchMock.mock.calls.some(([input, init]) => String(input).includes("/reservation") && init?.method === "POST")).toBe(true);
  });

  it("never displays synthetic verification codes in production", async () => {
    vi.stubEnv("PROD", true);
    const fetchMock = createFetch();
    await openJourney(fetchMock);
    await createOneSeatHold();
    await waitFor(() => expect(screen.getByText("MN-BOOK-0001")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Request contact verification code" }));
    await waitFor(() => expect(screen.getByLabelText("Verification code")).toBeTruthy());
    expect(screen.queryByText("123456")).toBeNull();
  });
});
