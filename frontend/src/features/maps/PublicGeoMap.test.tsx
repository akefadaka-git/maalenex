/** @vitest-environment jsdom */
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import PublicGeoMap from "./PublicGeoMap";

const mocks = vi.hoisted(() => ({ flyTo: vi.fn(), getCurrentPosition: vi.fn() }));

function stubAttributionFetch(sources: unknown[] = []) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    if (String(input).includes("maalenex-public-style.json")) {
      return {
        ok: true,
        json: async () => ({
          version: 8,
          sources: { roads: { type: "vector", url: "/martin/roads" } },
          layers: [],
        }),
      } as Response;
    }
    return { ok: true, json: async () => ({ sources }) } as Response;
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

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
    stubAttributionFetch();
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

  it("uses the one-time location only to center the local map", async () => {
    stubAttributionFetch();
    mocks.getCurrentPosition.mockImplementation((success: (position: unknown) => void) => {
      success({ coords: { longitude: 36.798589, latitude: 5.767863 } });
    });
    vi.stubGlobal("navigator", {
      geolocation: { getCurrentPosition: mocks.getCurrentPosition },
    });

    render(<PublicGeoMap />);
    await screen.findByText(/Map renderer ready/);
    fireEvent.click(screen.getByRole("button", { name: "Use my location" }));

    expect(mocks.flyTo).toHaveBeenCalledWith({
      center: [36.798589, 5.767863],
      zoom: 13,
    });
    expect(screen.getByText(/was not sent to MaaleNex/)).toBeTruthy();
  });

  it("retains manual map use when location permission is denied", () => {
    stubAttributionFetch();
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

  it("shows attribution for published sources without sending staff cookies", async () => {
    const fetchMock = stubAttributionFetch([{
      provider: "Synthetic GIS authority",
      source_name: "Public sample dataset",
      source_uri: "https://example.invalid/dataset",
      source_version: "2026-test",
      license_identifier: "CC-BY-4.0",
      license_name: "Creative Commons Attribution 4.0",
      license_uri: "https://creativecommons.org/licenses/by/4.0/",
      attribution_text: "Credit the synthetic GIS authority.",
      source_srid: 4326,
      collected_at: "2026-12-01T00:00:00+00:00",
      verified_at: "2026-12-02T00:00:00+00:00",
      license_reviewed_at: "2026-12-02T00:00:00+00:00",
      published_feature_count: 5,
    }]);
    render(<PublicGeoMap />);

    expect(await screen.findByText("Public sample dataset")).toBeTruthy();
    expect(screen.getByText("Credit the synthetic GIS authority.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "License terms" }).getAttribute("href"))
      .toBe("https://creativecommons.org/licenses/by/4.0/");
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/geo/public/attributions",
      expect.objectContaining({ credentials: "omit", cache: "no-store" }),
    );
  });

});
