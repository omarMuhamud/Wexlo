import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./index.css";
import { isNative } from "./lib/platform";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);

// offline: keep the app opening without a network (production builds only; dev reloads would fight a cache)
// The phone apps already carry the pages, so they skip it.
if (import.meta.env.PROD && !isNative() && "serviceWorker" in navigator) {
  window.addEventListener("load", () => void navigator.serviceWorker.register("/sw.js"));
}
