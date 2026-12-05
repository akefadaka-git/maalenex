import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import AccountPage from "./AccountPage";
import NotificationsPage from "./NotificationsPage";
import PublicGeoMap from "./features/maps/PublicGeoMap";
import InternalGeoMap from "./features/maps/InternalGeoMap";
import "./styles.css";

const packagedRoute = window.location.origin === "https://appassets.androidplatform.net" && window.location.hash.startsWith("#/")
  ? window.location.hash.slice(1)
  : "";
const path = packagedRoute || window.location.pathname;
const Root = path === "/map/internal" ? InternalGeoMap : path === "/map" ? PublicGeoMap : path === "/account" ? AccountPage : path === "/notifications" ? NotificationsPage : App;

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode><Root /></React.StrictMode>,
);