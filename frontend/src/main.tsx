import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import AccountPage from "./AccountPage";
import NotificationsPage from "./NotificationsPage";
import PublicGeoMap from "./features/maps/PublicGeoMap";
import InternalGeoMap from "./features/maps/InternalGeoMap";
import "./styles.css";

const path = window.location.pathname;
const Root = path === "/map/internal" ? InternalGeoMap : path === "/map" ? PublicGeoMap : path === "/account" ? AccountPage : path === "/notifications" ? NotificationsPage : App;

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode><Root /></React.StrictMode>,
);