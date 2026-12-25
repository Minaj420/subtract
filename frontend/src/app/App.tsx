import { useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, NavLink, Route, Routes, useMatch } from "react-router-dom";
import { NavIcon } from "../components/NavIcon";
import { BackendStatus } from "../components/BackendStatus";
import { StartupStorageWarning } from "../components/StartupStorageWarning";
import { LibraryPage } from "../pages/LibraryPage";
import { NewDownloadPage } from "../pages/NewDownloadPage";
import { QueuePage } from "../pages/QueuePage";
import { SettingsPage } from "../pages/SettingsPage";
import subtractLogo from "./subtract-logo.svg";

/**
 * New Download stays mounted once opened and is only hidden on other pages, so
 * its link, analysis, choices and job panel survive a visit to another tab
 * (PRODUCT_SPEC §6). `hidden` also takes it out of the tab order and the
 * accessibility tree. A page reload still starts empty.
 */
function KeptNewDownload() {
  const active = useMatch("/") != null;
  const [opened, setOpened] = useState(active);
  if (active && !opened) setOpened(true);
  return opened ? <NewDownloadPage hidden={!active} /> : null;
}

export function App() {
  // One client per App instance (the app mounts once); keeps cached reads
  // such as the startup warning from leaking between separate renders.
  const [queryClient] = useState(
    () => new QueryClient({ defaultOptions: { queries: { retry: false } } }),
  );
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <div className="app">
          <header className="app-header">
            <div className="brand">
              <img
                className="brand-logo"
                src={subtractLogo}
                alt="Subtract"
                width={1947}
                height={373}
              />
            </div>
            <nav className="app-nav" aria-label="Primary">
              <NavLink to="/" end>
                <NavIcon name="download" />
                New Download
              </NavLink>
              <NavLink to="/queue">
                <NavIcon name="queue" />
                Queue
              </NavLink>
              <NavLink to="/library">
                <NavIcon name="library" />
                Library
              </NavLink>
              <NavLink to="/settings">
                <NavIcon name="settings" />
                Settings
              </NavLink>
            </nav>
            <BackendStatus />
          </header>
          <main className="app-main">
            <StartupStorageWarning />
            <KeptNewDownload />
            <Routes>
              <Route path="/" element={null} />
              <Route path="/queue" element={<QueuePage />} />
              <Route path="/library" element={<LibraryPage />} />
              <Route path="/settings" element={<SettingsPage />} />
            </Routes>
          </main>
        </div>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
