/** @vitest-environment jsdom */
import { afterEach, describe, expect, it, vi } from "vitest";
import { loadPublicMapStyle } from "./publicMapStyle";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("public map style origin resolution", () => {
  it("rewrites allowlisted Martin tile sources to the configured API origin", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://api.example.invalid");
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        version: 8,
        sources: {
          roads: { type: "vector", url: "/martin/roads" },
          locations: { type: "vector", url: "/martin/locations" },
        },
        layers: [],
      }),
    } as Response);
    vi.stubGlobal("fetch", fetchMock);

    const style = await loadPublicMapStyle();

    expect(style.sources.roads).toMatchObject({ url: "https://api.example.invalid/martin/roads" });
    expect(style.sources.locations).toMatchObject({ url: "https://api.example.invalid/martin/locations" });
    expect(fetchMock).toHaveBeenCalledWith(
      "/maps/maalenex-public-style.json",
      expect.objectContaining({ credentials: "omit", cache: "no-store" }),
    );
  });

  it("rejects map style sources outside the Martin allowlist", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        version: 8,
        sources: { external: { type: "vector", url: "https://tiles.example.invalid/{z}/{x}/{y}" } },
        layers: [],
      }),
    } as Response);
    vi.stubGlobal("fetch", fetchMock);

    await expect(loadPublicMapStyle()).rejects.toThrow(/Martin service allowlist/);
  });
});
