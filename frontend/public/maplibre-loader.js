// MapLibre is loaded as a native browser ESM module, not through Vite's
// module graph. In this mode MapLibre v6 auto-detects its worker from
// import.meta.url and creates the required same-origin Blob worker wrapper.
// Do not call setWorkerUrl here: that API is for bundler-managed worker URLs.
window.__maalenexMapLibrePromise = import("https://unpkg.com/maplibre-gl@6.11.2/dist/maplibre-gl.mjs")
  .then((maplibregl) => {
    window.__maalenexMapLibre = maplibregl;
    return maplibregl;
  })
  .catch((error) => {
    window.__maalenexMapLibreError = error instanceof Error ? error.message : String(error);
    console.error("MaaleNex MapLibre CDN module failed: " + window.__maalenexMapLibreError);
    throw error;
  });
