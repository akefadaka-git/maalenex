import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import AccountPage from "./AccountPage";
import NotificationsPage from "./NotificationsPage";
import PublicGeoMap from "./features/maps/PublicGeoMap";
import InternalGeoMap from "./features/maps/InternalGeoMap";
import "./styles.css";
import { resolveAppRoute } from "./api";

const PACKAGED_ORIGIN = "https://appassets.androidplatform.net";
const root = ReactDOM.createRoot(document.getElementById("root")!);
let packagedRoute = "/";

function renderRoute() {
  packagedRoute = resolveAppRoute(
    window.location.origin,
    window.location.pathname,
    window.location.hash,
    packagedRoute,
  );
  const path = packagedRoute;
  const Root = path === "/map/internal"
    ? InternalGeoMap
    : path === "/map"
      ? PublicGeoMap
      : path === "/account"
        ? AccountPage
        : path === "/notifications"
          ? NotificationsPage
          : App;
  root.render(<React.StrictMode><Root /></React.StrictMode>);
}

renderRoute();
if (window.location.origin === PACKAGED_ORIGIN) {
  window.addEventListener("hashchange", () => {
    if (window.location.hash.startsWith("#/")) renderRoute();
  });
}
