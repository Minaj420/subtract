import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./app/App";
// Bundled (self-hosted) Roboto Bold for media titles; Latin + Latin Extended
// covers Turkish letters. No request leaves the app for fonts.
import "@fontsource/roboto/latin-700.css";
import "@fontsource/roboto/latin-ext-700.css";
// Bundled Barlow Semi Condensed for headings, navigation and control labels.
import "@fontsource/barlow-semi-condensed/latin-600.css";
import "@fontsource/barlow-semi-condensed/latin-ext-600.css";
import "@fontsource/barlow-semi-condensed/latin-700.css";
import "@fontsource/barlow-semi-condensed/latin-ext-700.css";
import "./styles.css";

const rootElement = document.getElementById("root");
if (!rootElement) {
  throw new Error("Root element not found");
}

createRoot(rootElement).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
