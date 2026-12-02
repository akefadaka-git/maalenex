/** @vitest-environment jsdom */
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import PublicGeoMap from "./PublicGeoMap";

const mocks = vi.hoisted(() => ({ flyTo: vi.fn(), getCurrentPosition: vi.fn() }));

vi.mock("../../AppShell", () => ({
  default: ({ children }: { children: ReactNode }) => <div>{children}</div>,
}));

vi.mock("maplibre-gl", () => ({
  default: {
    Map: class {
      flyTo = mocks.flyTo;
      addControl() { return this; }
      once(event: string, callback: () => void) {
        if (event === "load") callback();
        return this;
      }
      on() { return this; }
      remove() { return this; }
    },
    NavigationControl: class {},
    ScaleControl: class {},
  },
}));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.unstubAllGlobals();
});

describe("PublicGeoMap location consent", () => {
  it("does not request location until the user explicitly selects the control", () => {
    const geolocation = { getCurrentPosition: mocks.getCurrentPosition };
    vi.stubGlobal("navigator", { geolocation });

    render(<PublicGeoMap />);
    expect(mocks.getCurrentPosition).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Use my location" }));
    expect(mocks.getCurrentPosition).toHaveBeenCalledTimes(1);
    expect(mocks.getCurrentPosition).toHaveBeenCalledWith(
      expect.any(Function),
      expect.any(Function),
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 30000 },
    );
  });

  it("uses the one-time location only to center the local map", () => {
    mocks.getCurrentPosition.mockImplementation((success: (position: unknown) => void) => {
      success({ coords: { longitude: 36.798589, latitude: 5.767863 } });
    });
    vi.stubGlobal("navigator", {
      geolocation: { getCurrentPosition: mocks.getCurrentPosition },
    });

    render(<PublicGeoMap />);
    fireEvent.click(screen.getByRole("button", { name: "Use my location" }));

    expect(mocks.flyTo).toHaveBeenCalledWith({
      center: [36.798589, 5.767863],
      zoom: 13,
    });
    expect(screen.getByText(/was not sent to MaaleNex/)).toBeTruthy();
  });

  it("retains manual map use when location permission is denied", () => {
    mocks.getCurrentPosition.mockImplementation((_success: unknown, error: (value: unknown) => void) => {
      error({ code: 1 });
    });
    vi.stubGlobal("navigator", {
      geolocation: { getCurrentPosition: mocks.getCurrentPosition },
    });

    render(<PublicGeoMap />);
    fireEvent.click(screen.getByRole("button", { name: "Use my location" }));

    expect(screen.getByText(/permission was not granted/)).toBeTruthy();
    expect(screen.getByRole("region", {
      name: "Map of approved and published MaaleNex geographic features",
    })).toBeTruthy();
  });
});
