/// <reference types="vite/client" />

const APP_ASSET_ORIGIN = "https://appassets.androidplatform.net";
const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "::1"]);

function configuredApiOrigin(): string {
  const value = (import.meta.env.VITE_API_BASE_URL ?? "").trim();
  if (!value) return "";
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    throw new Error("VITE_API_BASE_URL must be an HTTPS API origin.");
  }
  const localDevelopment = url.protocol === "http:" && LOCAL_HOSTS.has(url.hostname);
  if (url.protocol !== "https:" && !localDevelopment) {
    throw new Error("VITE_API_BASE_URL must use HTTPS; HTTP is allowed only for localhost development.");
  }
  if (url.username || url.password || url.pathname !== "/" || url.search || url.hash) {
    throw new Error("VITE_API_BASE_URL must be an origin only, without credentials, path, query or fragment.");
  }
  return url.origin;
}

export function apiUrl(path: string, appOrigin = window.location.origin): string {
  if (path !== "/api/v1" && !path.startsWith("/api/v1/")) {
    throw new Error("Passenger API paths must be rooted at /api/v1.");
  }
  const origin = configuredApiOrigin();
  if (origin) return `${origin}${path}`;
  if (appOrigin === APP_ASSET_ORIGIN) {
    throw new Error("Passenger API origin is not configured for this packaged Android build.");
  }
  return path;
}

export function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  return fetch(apiUrl(path), {
    ...init,
    credentials: init.credentials ?? "include",
  });
}


export function apiServiceUrl(path: string, appOrigin = window.location.origin): string {
  if (!path.startsWith("/") || path.startsWith("//")) {
    throw new Error("Service paths must be local absolute paths.");
  }
  const origin = configuredApiOrigin();
  if (origin) return `${origin}${path}`;
  if (appOrigin === APP_ASSET_ORIGIN) {
    throw new Error("Passenger API origin is not configured for this packaged Android build.");
  }
  return path;
}


const TRUSTED_APP_PATHS = new Set(["/", "/map", "/map/internal", "/account", "/notifications"]);

export function appHref(path: string, appOrigin = window.location.origin): string {
  if (!TRUSTED_APP_PATHS.has(path)) {
    throw new Error("Application navigation path is not in the trusted route allowlist.");
  }
  if (appOrigin === APP_ASSET_ORIGIN) {
    return `/assets/www/index.html#${path}`;
  }
  return path;
}


export function resolveAppRoute(
  appOrigin: string,
  pathname: string,
  hash: string,
  currentPackagedRoute = "/",
): string {
  if (appOrigin !== APP_ASSET_ORIGIN) return pathname;
  if (!hash.startsWith("#/")) return currentPackagedRoute;
  const candidate = hash.slice(1);
  return TRUSTED_APP_PATHS.has(candidate) ? candidate : currentPackagedRoute;
}


export function appAssetUrl(path: string, appOrigin = window.location.origin): string {
  if (!path.startsWith("/") || path.startsWith("//")) {
    throw new Error("Packaged asset paths must be local absolute paths.");
  }
  return appOrigin === APP_ASSET_ORIGIN ? `/assets/www${path}` : path;
}
