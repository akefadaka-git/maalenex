import { useEffect, useRef, useState } from "react";
import maplibregl, { type Map as MapLibreMap } from "maplibre-gl";
import AppShell from "../../AppShell";
import { apiFetch } from "../../api";
import { loadPublicMapStyle } from "./publicMapStyle";
import "maplibre-gl/dist/maplibre-gl.css";
import "./public-map.css";

type SourceAttribution = {
  provider: string;
  source_name: string;
  source_uri: string | null;
  source_version: string | null;
  license_identifier: string;
  license_name: string;
  license_uri: string | null;
  attribution_text: string;
  source_srid: number;
  collected_at: string;
  verified_at: string;
  license_reviewed_at: string;
  published_feature_count: number;
};

export default function PublicGeoMap() {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const [status, setStatus] = useState("Loading approved public geography…");
  const [attributions, setAttributions] = useState<SourceAttribution[]>([]);
  const [attributionStatus, setAttributionStatus] = useState("Loading source credits…");

  useEffect(() => {
    const controller = new AbortController();
    apiFetch("/api/v1/geo/public/attributions", {
      credentials: "omit",
      cache: "no-store",
      signal: controller.signal,
    }).then(async (response) => {
      if (!response.ok) throw new Error("attributions");
      return await response.json() as { sources: SourceAttribution[] };
    }).then((payload) => {
      if (controller.signal.aborted) return;
      setAttributions(payload.sources);
      setAttributionStatus(payload.sources.length
        ? "Credits and license details for currently published map data."
        : "No public geography sources are currently published.");
    }).catch(() => {
      if (!controller.signal.aborted) {
        setAttributionStatus("Source credits are temporarily unavailable. Map attribution could not be verified.");
      }
    });
    return () => controller.abort();
  }, []);

  function centerOnMyLocation() {
    if (!navigator.geolocation) {
      setStatus("Location is unavailable in this browser. You can still pan and zoom the map manually.");
      return;
    }

    setStatus("Waiting for your one-time browser location permission…");
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        mapRef.current?.flyTo({
          center: [coords.longitude, coords.latitude],
          zoom: 13,
        });
        setStatus("Map centered on your location. This one-time location was used only in this browser and was not sent to MaaleNex.");
      },
      (error) => {
        setStatus(error.code === 1
          ? "Location permission was not granted. You can still pan and zoom the map manually."
          : "Your location could not be determined. You can still pan and zoom the map manually.");
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 30000 },
    );
  }

  useEffect(() => {
    const controller = new AbortController();
    let map: MapLibreMap | null = null;

    loadPublicMapStyle(controller.signal).then((style) => {
      if (controller.signal.aborted || !containerRef.current) return;
      map = new maplibregl.Map({
        container: containerRef.current,
        style,
        center: [38, 9],
        zoom: 5,
        minZoom: 3,
        maxZoom: 18,
      });
      mapRef.current = map;
      map.addControl(new maplibregl.NavigationControl(), "top-right");
      map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");

      map.once("load", () => {
        setStatus("Map renderer ready. Only approved, published geography is requested.");
      });
      map.on("error", () => {
        setStatus("Public map data is unavailable. Check the configured API origin, Martin service and published geo_public views.");
      });
    }).catch(() => {
      if (!controller.signal.aborted) {
        setStatus("Public map style or API origin is unavailable. Configure VITE_API_BASE_URL and check the Martin service.");
      }
    });

    return () => {
      controller.abort();
      map?.remove();
      mapRef.current = null;
    };
  }, []);

  return (
    <AppShell status="Development environment · Published map data" active="map"
      footerText="Only approved public geography is displayed. Internal operational data remains private.">
      <div className="public-map-page">
      <section className="public-map-intro" aria-labelledby="public-map-title">
        <p className="public-map-eyebrow">PUBLIC GEOGRAPHY</p>
        <h1 id="public-map-title">MaaleNex Map</h1>
        <p>Published locations, terminals, routes, boundaries and roads. Unverified and unpublished records are not displayed.</p>
        <button className="search-button" type="button" onClick={centerOnMyLocation}>
          Use my location
        </button>
        <p className="public-map-status" role="status" aria-live="polite">{status}</p>
      </section>
      <div
        ref={containerRef}
        className="public-map-canvas"
        role="region"
        aria-label="Map of approved and published MaaleNex geographic features"
      />
      <section className="public-map-attributions" aria-labelledby="public-map-attributions-title">
        <h2 id="public-map-attributions-title">Data sources and licensing</h2>
        <p className="public-map-status" role="status" aria-live="polite">{attributionStatus}</p>
        {attributions.length > 0 && (
          <ul>
            {attributions.map((source) => (
              <li key={`${source.provider}:${source.source_name}:${source.license_identifier}`}>
                <p><strong>{source.source_name}</strong> · {source.provider}</p>
                <p>{source.attribution_text}</p>
                <p>
                  License: {source.license_name} ({source.license_identifier})
                  {source.license_uri?.startsWith("https://") && (
                    <> · <a href={source.license_uri} target="_blank" rel="noreferrer">License terms</a></>
                  )}
                </p>
                {source.source_uri?.startsWith("https://") && (
                  <p><a href={source.source_uri} target="_blank" rel="noreferrer">Source dataset</a></p>
                )}
                <p>{source.published_feature_count.toLocaleString()} published features · EPSG:{source.source_srid}</p>
              </li>
            ))}
          </ul>
        )}
      </section>
      </div>
    </AppShell>
  );
}