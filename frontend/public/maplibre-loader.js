// Load the pinned MapLibre v6 ESM from UNPKG. The Android WebView is served
// from WebViewAssetLoader, so keep the top-level worker same-origin instead of
// relying on the cross-origin CDN-to-Blob worker bootstrap. The local bootstrap
// imports the matching pinned worker module (and its shared chunk) from UNPKG.
window.__maalenexMapLibrePromise = import("https://unpkg.com/maplibre-gl@6.11.2/dist/maplibre-gl.mjs")
  .then((maplibregl) => {
    const workerUrl = new URL("./maplibre-worker-bootstrap.js", import.meta.url).toString();
    maplibregl.setWorkerUrl(workerUrl);
    window.__maalenexMapLibre = maplibregl;
    return maplibregl;
  })
  .catch((error) => {
    window.__maalenexMapLibreError = error instanceof Error ? error.message : String(error);
    console.error("MaaleNex MapLibre CDN module failed: " + window.__maalenexMapLibreError);
    throw error;
  });
