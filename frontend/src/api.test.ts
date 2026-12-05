import { afterEach, describe, expect, it, vi } from "vitest";
import { appAssetUrl, apiFetch, apiServiceUrl, apiUrl, appHref, resolveAppRoute } from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

describe("passenger API origin resolution", () => {
  it("uses same-origin API paths for the web application when no origin is configured", () => {
    vi.stubEnv("VITE_API_BASE_URL", "");
    expect(apiUrl("/api/v1/passenger/auth/sessions")).toBe("/api/v1/passenger/auth/sessions");
  });

  it("uses the configured HTTPS API origin for packaged application requests", () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://api.example.invalid");
    expect(apiUrl("/api/v1/passenger/auth/sessions", "https://appassets.androidplatform.net"))
      .toBe("https://api.example.invalid/api/v1/passenger/auth/sessions");
  });

  it("fails closed when a packaged application has no API origin", () => {
    vi.stubEnv("VITE_API_BASE_URL", "");
    expect(() => apiUrl("/api/v1/passenger/auth/sessions", "https://appassets.androidplatform.net"))
      .toThrow(/API origin is not configured/);
  });


  it("rejects insecure remote API origins", () => {
    vi.stubEnv("VITE_API_BASE_URL", "http://api.example.invalid");
    expect(() => apiUrl("/api/v1/passenger/auth/sessions"))
      .toThrow(/must use HTTPS/);
  });

  it("rejects API base values that contain a path", () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://api.example.invalid/internal");
    expect(() => apiUrl("/api/v1/passenger/auth/sessions"))
      .toThrow(/origin only/);
  });

  it("rejects API paths outside the versioned API namespace", () => {
    expect(() => apiUrl("https://attacker.example/collect")).toThrow(/rooted at \/api\/v1/);
  });


  it("keeps packaged Android navigation inside the trusted asset document", () => {
    expect(appHref("/account", "https://appassets.androidplatform.net"))
      .toBe("/assets/www/index.html#/account");
  });

  it("rejects application routes outside the allowlist", () => {
    expect(() => appHref("/admin", "https://appassets.androidplatform.net"))
      .toThrow(/trusted route allowlist/);
  });


  it("resolves only allowlisted packaged SPA route fragments", () => {
    expect(resolveAppRoute("https://appassets.androidplatform.net", "/assets/www/index.html", "#/account"))
      .toBe("/account");
    expect(resolveAppRoute("https://appassets.androidplatform.net", "/assets/www/index.html", "#/map", "/account"))
      .toBe("/map");
  });

  it("preserves the current packaged route for accessibility anchors and unknown fragments", () => {
    expect(resolveAppRoute("https://appassets.androidplatform.net", "/assets/www/index.html", "#main-content", "/account"))
      .toBe("/account");
    expect(resolveAppRoute("https://appassets.androidplatform.net", "/assets/www/index.html", "#/admin", "/account"))
      .toBe("/account");
  });

  it("uses the browser pathname outside the packaged Android origin", () => {
    expect(resolveAppRoute("https://maalenex.example", "/account", "#/map"))
      .toBe("/account");
  });


  it("resolves public map styles from the packaged WebView asset root", () => {
    expect(appAssetUrl("/maps/maalenex-public-style.json", "https://appassets.androidplatform.net"))
      .toBe("/assets/www/maps/maalenex-public-style.json");
    expect(appAssetUrl("/maps/maalenex-public-style.json", "https://maalenex.example"))
      .toBe("/maps/maalenex-public-style.json");
  });


  it("resolves public Martin service paths through the configured HTTPS API origin", () => {
    vi.stubEnv("VITE_API_BASE_URL", "https://api.example.invalid");
    expect(apiServiceUrl("/martin/roads", "https://appassets.androidplatform.net"))
      .toBe("https://api.example.invalid/martin/roads");
  });

  it("fails closed for packaged Martin requests when the API origin is missing", () => {
    vi.stubEnv("VITE_API_BASE_URL", "");
    expect(() => apiServiceUrl("/martin/roads", "https://appassets.androidplatform.net"))
      .toThrow(/API origin is not configured/);
  });

  it("keeps web Martin requests same-origin when no API origin is configured", () => {
    vi.stubEnv("VITE_API_BASE_URL", "");
    expect(apiServiceUrl("/martin/roads", "https://maalenex.example"))
      .toBe("/martin/roads");
  });

  it("includes credentials on API requests by default", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "");
    const fetchMock = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await apiFetch("/api/v1/passenger/auth/sessions/current");
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/passenger/auth/sessions/current",
      expect.objectContaining({ credentials: "include" }),
    );
  });
});
