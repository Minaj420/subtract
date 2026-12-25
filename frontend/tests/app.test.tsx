import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { NormalizedAnalysis } from "../src/api/analysis";
import type { Job } from "../src/api/jobs";
import { App } from "../src/app/App";

class FakeEventSource {
  static open = new Set<FakeEventSource>();
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  private readonly listeners = new Map<string, EventListener[]>();

  constructor() {
    FakeEventSource.open.add(this);
  }

  addEventListener(type: string, listener: EventListener) {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }

  emit(type: string, data: unknown) {
    const event = new MessageEvent(type, { data: JSON.stringify(data) });
    for (const listener of this.listeners.get(type) ?? []) listener(event);
  }

  close() {
    FakeEventSource.open.delete(this);
  }
}

const analysis: NormalizedAnalysis = {
  analysis_id: "a".repeat(32),
  original_url: "https://example.com/video",
  source_id: "abc123",
  detected_platform: "youtube",
  detected_platform_label: "YouTube",
  extractor: "Youtube",
  title: "Test Video",
  uploader: null,
  duration_seconds: null,
  thumbnail_url: null,
  content_type: "single",
  formats: [
    {
      variant_id: "video-best",
      format_id: "22",
      label: "Best Available (720p)",
      kind: "muxed",
      ext: "mp4",
      resolution_label: "720p",
      width: 1280,
      height: 720,
      fps: 30,
      video_codec: "h264",
      audio_codec: "aac",
      bitrate_kbps: null,
      filesize_bytes: 30_000_000,
      filesize_approx_bytes: null,
    },
  ],
  collection: null,
  platform_hint: null,
  platform_mismatch: false,
};

const queuedJob: Job = {
  id: "job-1",
  analysis_id: analysis.analysis_id,
  variant_id: "video-best",
  status: "queued",
  title: "Test Video",
  source_url: analysis.original_url,
  destination: "app_library",
  progress: {
    percent: 0,
    downloaded_bytes: null,
    total_bytes: null,
    speed_bytes_per_second: null,
    eta_seconds: null,
  },
  final_path: null,
  error: null,
  created_at: "2026-09-28T12:00:00Z",
  updated_at: "2026-09-28T12:00:00Z",
  started_at: null,
  completed_at: null,
};

const okCheck = {
  status: "completed",
  results: [
    { target: "staging", ok: true, reason: null },
    { target: "app_library", ok: true, reason: null },
  ],
};

const failedCheck = {
  status: "completed",
  results: [
    { target: "staging", ok: false, reason: "create_failed" },
    { target: "app_library", ok: true, reason: null },
  ],
};

function settingsBody(startupCheck: unknown) {
  return {
    max_concurrent_jobs: 2,
    default_destination: "app_library",
    conflict_policy: "skip",
    destinations: [
      { target: "app_library", configured: true, selectable: true, display_path: null },
      { target: "plex_music", configured: false, selectable: false, display_path: null },
      { target: "plex_video", configured: false, selectable: false, display_path: null },
    ],
    startup_storage_check: startupCheck,
  };
}

type SettingsStub = () => Promise<Response>;

const settingsOk: SettingsStub = async () =>
  new Response(JSON.stringify(settingsBody(okCheck)), {
    status: 200,
    headers: { "content-type": "application/json" },
  });

function stubHealthOk(settings: SettingsStub = settingsOk) {
  // The Queue page subscribes to the single global SSE stream on mount.
  vi.stubGlobal("EventSource", FakeEventSource);
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/v1/settings") {
        return settings();
      }
      // Navigating to Library now loads the catalog list; keep the shell
      // tests on a valid empty first page instead of the health body.
      if (url === "/api/v1/library?limit=50&offset=0") {
        return new Response(
          JSON.stringify({ items: [], limit: 50, offset: 0, has_more: false }),
          { status: 200, headers: { "content-type": "application/json" } },
        );
      }
      if (url === "/api/v1/jobs?scope=active" || url === "/api/v1/jobs?scope=history") {
        return new Response(JSON.stringify({ jobs: [], next_cursor: null }), {
          status: 200,
          headers: { "content-type": "application/json" },
        });
      }
      return new Response(JSON.stringify({ status: "ok", database: "ok" }), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    }),
  );
}

describe("App shell", () => {
  it("renders primary navigation and the default page", async () => {
    stubHealthOk();
    render(<App />);

    expect(screen.getByRole("heading", { name: "New Download" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Subtract" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Subtract — New Download" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Queue" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Library" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Settings" })).toBeInTheDocument();
    expect(await screen.findByText("Backend online")).toBeInTheDocument();
  });

  it("preserves the URL through tabs but starts fresh through the logo", async () => {
    stubHealthOk();
    render(<App />);
    const user = userEvent.setup();
    const url = "https://example.com/video";
    await user.type(screen.getByLabelText("URL"), url);
    await user.click(screen.getByRole("link", { name: "Queue" }));
    await user.click(screen.getByRole("link", { name: "New Download" }));
    expect(screen.getByLabelText("URL")).toHaveValue(url);
    const logo = screen.getByRole("link", { name: "Subtract — New Download" });
    await user.click(screen.getByRole("link", { name: "Queue" }));
    await user.click(logo);
    expect(screen.getByLabelText("URL")).toHaveValue("");
    expect(screen.getByRole("link", { name: "New Download" })).toHaveAttribute("aria-current", "page");
    await user.type(screen.getByLabelText("URL"), url);
    await user.click(logo);
    expect(screen.getByLabelText("URL")).toHaveValue("");
  });

  it("leaves a running job alone on a logo reset and lists it in Queue", async () => {
    FakeEventSource.open.clear();
    vi.stubGlobal("EventSource", FakeEventSource);
    // The mock server's only job; it exists after the create POST.
    let serverJob: Job | null = null;
    const json = (body: unknown) =>
      new Response(JSON.stringify(body), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/v1/health") return json({ status: "ok", database: "ok" });
      if (url === "/api/v1/settings") return settingsOk();
      if (url === "/api/v1/analysis") return json(analysis);
      if (url === "/api/v1/jobs" && init?.method === "POST") {
        serverJob = queuedJob;
        return json(serverJob);
      }
      if (url === "/api/v1/jobs?scope=active") {
        return json({ jobs: serverJob ? [serverJob] : [], next_cursor: null });
      }
      if (url === "/api/v1/jobs?scope=history") return json({ jobs: [], next_cursor: null });
      if (url === "/api/v1/jobs/job-1") return json(serverJob);
      if (url === "/api/v1/jobs/job-1/activity") return json({ events: [] });
      throw new Error(`Unexpected fetch: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("URL"), analysis.original_url);
    await user.click(screen.getByRole("button", { name: "Analyze" }));
    await user.click(await screen.findByRole("button", { name: "Download" }));
    await screen.findByRole("region", { name: "Download progress" });
    await waitFor(() => expect(FakeEventSource.open.size).toBe(1));

    const running: Job = {
      ...queuedJob,
      status: "downloading",
      progress: { ...queuedJob.progress, percent: 42 },
      updated_at: "2026-09-28T12:00:01Z",
    };
    serverJob = running;
    act(() => FakeEventSource.open.forEach((source) => source.emit("job.updated", running)));
    expect(
      within(screen.getByRole("region", { name: "Download progress" })).getByText("Downloading"),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: "Subtract — New Download" }));
    expect(screen.getByLabelText("URL")).toHaveValue("");
    expect(screen.queryByRole("region", { name: "Download progress" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Download" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: "Queue" }));
    const row = await within(screen.getByRole("region", { name: "Active and queued" }))
      .findByRole("listitem", { name: "Test Video" });
    expect(within(row).getByText("Downloading")).toBeInTheDocument();
    expect(within(row).getByText("42%")).toBeInTheDocument();
    expect(fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/cancel"))).toHaveLength(0);
    // The browser URL outlives this render; leave it on the start page.
    await user.click(screen.getByRole("link", { name: "New Download" }));
  });

  it("marks the active navigation link with aria-current", async () => {
    stubHealthOk();
    render(<App />);

    expect(screen.getByRole("link", { name: "New Download" })).toHaveAttribute("aria-current", "page");

    const user = userEvent.setup();
    await user.click(screen.getByRole("link", { name: "Settings" }));
    expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "New Download" })).not.toHaveAttribute("aria-current");
  });

  it("navigates between pages", async () => {
    stubHealthOk();
    render(<App />);

    const user = userEvent.setup();
    await user.click(screen.getByRole("link", { name: "Queue" }));
    expect(screen.getByRole("heading", { name: "Queue" })).toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: "Library" }));
    expect(screen.getByRole("heading", { name: "Library" })).toBeInTheDocument();
  });
});

const WARNING = "Storage write check failed at startup.";

describe("Startup storage warning", () => {
  it("stays visible on every page for a stored failed target, without dismiss", async () => {
    stubHealthOk(async () =>
      new Response(JSON.stringify(settingsBody(failedCheck)), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    render(<App />);
    const user = userEvent.setup();

    const warning = await screen.findByText(WARNING);
    const banner = warning.closest("[role='alert']");
    expect(banner).not.toBeNull();
    expect(banner).toHaveTextContent("Staging — could not create a test file");
    expect(banner).not.toHaveTextContent("App Library");
    expect(banner?.querySelector("button")).toBeNull();

    for (const page of ["Queue", "Library", "Settings", "New Download"]) {
      await user.click(screen.getByRole("link", { name: page }));
      expect(screen.getByRole("heading", { name: page, level: 1 })).toBeInTheDocument();
      expect(screen.getByText(WARNING)).toBeInTheDocument();
    }
  });

  it("keeps the seen warning on a read error and clears it on a healthy snapshot", async () => {
    let call = 0;
    const sequence: SettingsStub[] = [
      async () =>
        new Response(JSON.stringify(settingsBody(failedCheck)), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
      () => Promise.reject(new TypeError("Failed to fetch")),
      settingsOk,
    ];
    stubHealthOk(() => sequence[Math.min(call++, sequence.length - 1)]());
    render(<App />);
    const user = userEvent.setup();

    await user.click(screen.getByRole("link", { name: "New Download" }));
    expect(await screen.findByText(WARNING)).toBeInTheDocument();

    // Opening Settings re-reads the shared query; the network error is a
    // read error, not a new disk failure, and keeps the last valid warning.
    await user.click(screen.getByRole("link", { name: "Settings" }));
    expect(await screen.findByText(/Could not load settings\./)).toBeInTheDocument();
    expect(screen.getByText(WARNING)).toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "Queue" }));
    expect(screen.getByText(WARNING)).toBeInTheDocument();

    // A later healthy snapshot (normal re-read on opening Settings again)
    // removes the old warning everywhere.
    await user.click(screen.getByRole("link", { name: "Settings" }));
    expect(await screen.findAllByText("Writable at startup")).toHaveLength(2);
    expect(screen.queryByText(WARNING)).not.toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "Library" }));
    expect(screen.queryByText(WARNING)).not.toBeInTheDocument();
    expect(call).toBe(3);
  });

  it.each([
    ["a successful check", settingsOk],
    [
      "a missing snapshot",
      async () =>
        new Response(JSON.stringify(settingsBody({ status: "unavailable", results: [] })), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
    ],
    ["a network error", () => Promise.reject(new TypeError("Failed to fetch"))],
    ["a server error", async () => new Response("unavailable", { status: 503 })],
  ] satisfies [string, SettingsStub][])("is not shown for %s", async (_label, settings) => {
    stubHealthOk(settings);
    render(<App />);

    expect(await screen.findByText("Backend online")).toBeInTheDocument();
    await waitFor(() =>
      expect(vi.mocked(fetch).mock.calls.map(([input]) => String(input))).toContain(
        "/api/v1/settings",
      ),
    );
    const user = userEvent.setup();
    await user.click(screen.getByRole("link", { name: "Settings" }));
    const settled = await screen.findAllByText(
      /Writable at startup|No startup check result|Could not load settings/,
    );
    expect(settled.length).toBeGreaterThan(0);
    expect(screen.queryByText(WARNING)).not.toBeInTheDocument();
  });
});
