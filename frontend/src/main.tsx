import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import AccountPage from "./AccountPage";
import NotificationsPage from "./NotificationsPage";
import PublicGeoMap from "./features/maps/PublicGeoMap";
import InternalGeoMap from "./features/maps/InternalGeoMap";
import "./styles.css";

const PACKAGED_ORIGIN = "https://appassets.androidplatform.net";
const root = ReactDOM.createRoot(document.getElementById("root")!);

function renderRoute() {
  const packagedRoute = window.location.origin === PACKAGED_ORIGIN && window.location.hash.startsWith("#/")
    ? window.location.hash.slice(1)
    : "";
  const path = packagedRoute || window.location.pathname;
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
  window.addEventListener("hashchange", renderRoute);
}
