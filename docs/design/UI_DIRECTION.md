# Downloader — UI Design Direction

**Status:** Authoritative implementation guide for frontend visual work.

**Current visual reference (III):** [Reference III](references/downloader%20reference%20III.png)
and its dark twin, [Reference III, dark mode](references/downloader%20reference%20III%20-%20dark%20mode.png).
They are one design in two themes: shapes and layout are shared, only colour
tokens differ (approved user decision, UI-REFERENCE-III).

**Original starting point (I):** [Reference I](references/downloader%20reference%20I.png)

**Style-source rule:** The reference image is a **style source, not a product
specification**. Visual language (colour, typography, panel grammar, density)
is derived from it. Product behaviour, screen structure, actions, and scope
are derived only from `PRODUCT_SPEC.md` and `ARCHITECTURE.md`. Where the two
conflict, the specs win.

---

## 1. Visual character

Modern utility console with late-90s / early-2000s industrial download-manager
character, cleaned up for modern usability:

- Dark navy application shell, very light cool-blue working surfaces,
  controlled orange accent.
- Tight, operational, information-first layout — not a marketing page.
- Sharp, angular feel: cut corners, hairline borders, restrained gradients.
- Angular, cut-corner motifs on panels, headers and navigation (Reference III).
- Decorative technical motifs (hairlines, dot matrix, halftone/photo texture)
  confined to the shell, empty states, and branding spots.

---

## 2. Colour and tokens

Implement as CSS custom properties in `frontend/src/styles.css`; no CSS
framework or UI library. Baseline values (final values pass contrast checks,
WCAG AA for body text):

```css
:root {
  /* shell + surfaces */
  --color-ink-950: #0d2032;
  --color-ink-800: #17344d;
  --color-surface: #f7fbfe;
  --color-surface-raised: #ffffff;
  --color-surface-tint: #e8f3fa;
  --color-border: #9bb8cc;
  --color-border-strong: #55758d;

  /* semantic */
  --color-accent: #f66a0a;
  --color-accent-hover: #d95300;
  --color-accent-top: #ff8a26;
  --color-info: #1769aa;
  --color-success: #237a57;
  --color-warning: #9a5b00;
  --color-danger: #b42318;

  /* non-text accent: focus outline, radio accent, progress fill/track */
  --color-accent-ui: #d95300;
  --color-progress-track: #17344d;

  /* derived text tokens (components never hard-code colours) */
  --color-text: #1c2530;
  --color-text-muted: #55758d;
  --color-on-status: #ffffff;
  --color-header-text: #f2f8fc;
  --color-header-line: #4d7ea8;
  --color-header-tab: #1d4059;
  --color-header-online: #6fe03a;
  --color-status-neutral: #55758d;
  --color-danger-text: #b42318;

  /* geometry + type */
  --font-body: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  --font-display: "Barlow Semi Condensed", "Arial Narrow", system-ui, sans-serif;
  --font-mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  --space-1: 0.25rem;  --space-2: 0.5rem;  --space-3: 0.75rem;
  --space-4: 1rem;     --space-6: 1.5rem;  --space-8: 2rem;
  --radius-control: 4px;
  --radius-panel: 6px;
  --border-default: 1px solid var(--color-border);
  --focus-ring: 0 0 0 3px rgba(246, 106, 10, 0.35);
}

/* Dark mapping (Reference III, dark mode): token swap only; component CSS
   stays unchanged. */
@media (prefers-color-scheme: dark) {
  :root {
    --color-ink-950: #04101d;
    --color-ink-800: #143552;
    --color-surface: #07172a;
    --color-surface-raised: #0a2036;
    --color-surface-tint: #15334d;
    --color-border: #2f5f8c;
    --color-border-strong: #7fa6cc;
    --color-accent: #fd7f01;
    --color-accent-top: #ff9c26;
    --color-text: #f2f7fc;
    --color-text-muted: #a3bede;
    --color-header-line: #3f76a8;
    --color-header-tab: #17344f;
    --color-status-neutral: #4a6379; /* + --color-on-status text: 6.27:1 */
    --color-danger-text: #f2705e;
    --color-accent-ui: #fd8701;
    --color-progress-track: #24405c;
  }
}
```

Rules:

- Components consume tokens only; no hard-coded colours in component CSS.
- Orange = accent only: active navigation, primary action, progress fill,
  emphasis markers. Orange is never an error/destructive colour. Non-text
  accent usages that must meet ≥3:1 (focus outline, native radio accent,
  progress fill/track) use the dedicated contrast-safe tokens
  `--color-accent-ui` / `--color-progress-track`, not `--color-accent`.
- Danger is a distinct red system, used for destructive actions and errors.
- Tokens are defined for the light surface first. The dark theme is a
  **token-only swap** inside `@media (prefers-color-scheme: dark)` that
  inherits every light token and overrides only colour tokens (surfaces,
  borders, text, ink, header and accent); component CSS never changes between themes.

### Contrast rules

Thresholds (WCAG 2.x contrast):

- **normal text:** ≥ 4.5:1 against its surface.
- **meaningful UI boundary / non-text state indicator** (input/button
  borders, focus outline, radio accent, progress fill/track): ≥ 3:1.

The light and dark themes are validated separately; dark is a token-only
swap of the light theme (§2 above), so a token change can move a ratio in
either theme.

Any new or changed meaningful colour combination is verified during
implementation and the resulting light/dark ratios are reported in the task
output. There is no central exhaustive inventory to update.

**Guardrail:** `npm run check:contrast` in `frontend/` is a small
deterministic regression guardrail, not an authoritative or exhaustive
enforcement tool. It reads the token values directly from
`frontend/src/styles.css` (light `:root` block and the dark
`@media (prefers-color-scheme: dark)` overrides; the dark theme inherits
light tokens) and checks a short list of representative high-risk semantic
combinations in both themes. It deliberately does not resolve `color-mix()`
or other derived colours; it works directly on hex token pairs and fails
closed on a missing or non-hex token.

---

## 3. Typography

- **No external web-font requests.** Fonts load only from the app itself.
  System stacks remain for `--font-body` and `--font-mono`. Headings,
  navigation and control labels use bundled Barlow Semi Condensed
  (`--font-display`, 600/700, Latin + Latin Extended, OFL; approved user
  decision, UI-REFERENCE-III).
  Media titles use bundled Roboto Bold (`--font-media-title`, Latin + Latin
  Extended, OFL) to match YouTube (approved user decision,
  UI-NEW-DOWNLOAD-LAYOUT). Further bundled fonts need a user decision.
- Display/headings: bundled Barlow Semi Condensed, uppercase or strongly
  weighted section titles; keep hierarchy from `h1`–`h3`
  semantics.
- Body: `--font-body`. **Desktop body text must stay in the 14–16px readable
  range.** Do not import the reference's tiny micro-label sizes.
- Secondary, quiet and danger buttons use `--font-display` 600 in normal case;
  the Activity toggle uses it at 700 and stays uppercase. Plain text toggles
  keep the body face (UI-BOX-CONSISTENCY).
- Numbers, timestamps, sizes, speeds: `--font-mono` with
  `font-variant-numeric: tabular-nums`.
- Status is never colour-only; every status colour is paired with a text
  label.

---

## 4. Panels, header, navigation

- **App shell:** full-width dark navy header bar; light content area with a
  generous but dense max width (wider than the current 60rem where the
  screen benefits, e.g. queue/library tables).
- **Header contents:** brand block, primary navigation, backend status
  (accessible text label stays — `Backend online` / `Backend offline`).
- The solid red Subtract logo opens a fresh New Download form without cancelling
  jobs. The New Download navigation link preserves the existing form.
- **Primary navigation:** the four routes
  `New Download / Queue / Library / Settings` stay as router links
  (`react-router-dom` `NavLink`). Style them with the reference's angled-tab
  language and a decorative icon; the active route is solid orange with dark
  text and `aria-current`. Tab geometry follows Reference III (slant 0.85 of the
  height, even 1px edges), except that all four tabs share one shape and there
  are no hatch marks beside them (approved user decision). Phones show four
  equal flat tabs, icon above label.
  Do not convert them to ARIA tabs — they are navigation, not in-page tabs.
- **Panels (approved user decision, UI-REFERENCE-III):** cut corners with an even
  1px line, a tinted rail and an inner content frame. The header holds the title
  and a brighter full-height band that starts after it at 45 degrees. New Download uses
  this frame, the job panel only its outer cut-corner line; other pages follow.
- **Numbered section plates (`01`, `02`, `03`)** sit on the panel's top left
  corner with a tail down the frame. They are allowed only where the
  workflow is genuinely sequential within one screen (New Download flow).
  Never on unrelated panels.
- **In-page tabs** (e.g. video/audio format groups) may use tab styling but
  must follow real tab semantics when implemented as such.

### 4a. Combined New Download layout (approved; planned, not implemented)

Layout based on Reference III, across desktop. Product behaviour (Download
Queue, Recent Downloads, filters, count, `Open Library`, exclusions) is defined
only in PRODUCT_SPEC §6 and §23; this section records placement and style only.

Top to bottom:

1. URL field and Analyze, above everything else, full width and separate from
   the analysis result.
2. After Analyze, one result panel (see below).
3. Download Queue.
4. Recent Downloads.

Items 3 and 4 record the planned product order only; the current result-panel
layout slice does not implement them.

**Result panel.** Preview and output settings share one outer frame and one
common heading, `Media Preview & Output`. They must not look like two
independent cards.

- **Wide screens (approved user decision, UI-NEW-DOWNLOAD-LAYOUT):** a title
  strip runs edge to edge right under the panel heading, in the heading's
  tint, holding the media title and channel. Below
  it, three columns split by hairlines: artwork (with a collection list under
  it) | Audio / Video and quality | output format, destination and Download.
  Opening a list never moves Download.
- **Column alignment (approved user decision, UI-COLUMN-ALIGN):** for a single
  item the fourth quality row, Download and a 16:9 cover end on one line at
  full page width; quality rows, audio rows and Download share one fixed
  height. The quality and output columns are only as wide as their content
  needs. On narrower wide windows the cover shrinks and Download follows it.
  Collections stay top-aligned, with Download directly under Save to, because
  their item list would drag it down the page.
- **Shared heights (UI-BOX-CONSISTENCY):** URL field and Analyze use
  `--field-height` (about 39px on wide fine-pointer screens), Audio / Video and
  selects `--control-height` (about 36px); both are 46px on coarse pointers, so
  a framed input stays 44px. Choice rows on wide screens and Download use
  `--choice-row` (about 42px on wide fine-pointer screens).
- **Ruled tables (UI-BOX-CONSISTENCY):** quality rows, audio rows and
  collection items are tables without gaps: a strong 1px outer line, faint
  lines between rows and `--radius-control` on the outer corners only. An open
  scrolling list keeps those corners on its visible window. Collection items
  tint on hover and are never filled orange when selected.
- **Cover badges (approved user decision, UI-COVER-BADGES):** the source badge,
  then `Playlist` for collections, then the duration when known, sit on the
  cover's bottom-right corner as opaque badges. A single item has no type
  badge. On narrow screens the cover is too small, so they sit beside it under
  the title and channel; without a usable cover they stay in the title strip.
- **Narrow screens:** within the same panel, preview, settings and Download
  stack in that natural order, with no horizontal overflow.
- **Long titles:** media titles and collection item titles wrap in full; they
  are never truncated or clipped.

**Output controls (approved user decisions, UI-NEW-DOWNLOAD-LAYOUT):**

- Audio / Video is a segmented two-button control over real radios, with
  Video on the left and Audio on the right.
- Video quality is one column of rows (labels per PRODUCT_SPEC §9: plain `Xp`
  when exact, `Up to Xp` as a caution otherwise, `4K` / `HD` markers; Best
  Available merges into the top row, marked `Best`, when it is the same source
  format). A single-video row's size, without `~`, sits right-aligned at the
  row end (approved user decision, UI-VIDEO-SIZE). Single
  video shows its four highest rows first; the rest sit behind a `Lower [n]`
  disclosure. On wide screens the open list scrolls inside the same four-row
  area, starting at the rows it revealed, and no row changes size; scrolling
  rests on whole rows, and choosing a cut-off row brings it into view. On narrow
  screens it grows downward, without a nested scroll area (approved user
  decision, UI-COLUMN-ALIGN; supersedes the common-ceiling set). In the closed
  list a selected lower row takes the fourth place.
- Collections use the same controls and labels (approved user decision,
  UI-COLLECTION-PARITY): a mode is preselected and the quality rows read plain
  `Xp` with the same markers. All of their few fixed rows stay visible, so
  there is no `Lower` toggle.
- The single Audio source selector (PRODUCT_SPEC §8) mirrors it: collapsed,
  the selected source shows as a selected-looking row (`Automatic:` or
  `Manual:`, codec, bitrate); expanded, the automatic row and the sources,
  still ordered by codec, use the same rows. Each row starts with its codec
  instead of a visible group heading, so on wide screens the open list scrolls
  in the same four-row area as Video and opens at the chosen source.
  `Change [n]` sits on the section's label line.
- The whole row of a quality, audio source or collection item is its click
  target, including its size text and padding (approved user decision,
  UI-ROW-CLICK). Moving the mouse while pressed still selects, as long as it
  is released on the same row; row text is therefore not selectable.
- Output format and Save to are native selects; unavailable destinations stay
  as disabled options with their reason, and the extra checkboxes follow.
- The page title is visually hidden and the Add Media subtitle is removed.

**Desktop density:** on wide viewports with a fine pointer the root size is
87.5% (14px body, the low end of §3), so the whole New Download flow fits a
laptop screen at 100% zoom. Phones and touch screens keep 16px.

No other breakpoints are fixed here. This layout slice changes no colours and
keeps the existing options, defaults and download behaviour.

**Visual acceptance:** compare with Reference III in a real browser, on wide and
narrow screens, including a collection list with long titles. Two columns alone
do not meet acceptance.

The responsive and accessibility rules of §6 apply unchanged. The reference
image stays a style source only (see the style-source rule above): features
shown in it that PRODUCT_SPEC does not approve are not added by this layout.

### 4b. Queue page (UI-REFERENCE-III)

`Active and queued` and `History` are two panels in the §4 frame, without number
plates. Clear History sits in its own bar above the History list. On wide
screens (from 64rem) each job summary is one line with status, progress or
date/source and actions aligned across rows; below that the parts stack. Titles
wrap in full and errors take their own line. A decorative strip on each row's
left edge repeats the status badge's colour.

---

## 5. Buttons, inputs, status, progress

Buttons (single visual family, `--radius-control`; cut corners belong to panels
only, approved user decision):

- `primary` — orange gradient fill, dark text/ink contrast, for the one main action
  per view (Analyze, Download).
- `secondary` — cool-blue tinted/outline fill for supporting actions
  (Use detected platform, Open Library).
- `quiet` — panel-coloured fill with a steel border, for toggles like Activity disclosure.
- Disclosure toggles show `▾` when closed and `▴` when open, the marker hidden
  from the accessible name. A toggle that extends a choice list is a
  plain muted text button at the right end of the section's label line, so the
  list holds choices only (approved user decision, UI-HEADING-TOGGLE;
  supersedes the dashed last row). Its label is one word with the hidden count
  in square brackets when closed: `Lower [2]` / `Less`, `Change [3]` / `Hide`;
  the accessible name carries the full wording. Other disclosures (Activity) use the quiet button with
  a short uppercase label.
- Primary action icons are inline, decorative (`aria-hidden`) and take the
  button's text colour: Download shows the stepped download glyph before
  its label.
- `danger` — red system, reserved for destructive flows (Cancel is
  conservative; Delete File is destructive).
- Hover colours apply only under `@media (hover: hover)`, for buttons, tabs,
  toggles and rows alike (UI-BOX-CONSISTENCY).
- All buttons: visible `:focus-visible` ring (`--focus-ring`), disabled at
  ≥ `opacity: 0.55` with `cursor: not-allowed`, min touch target 44px on
  coarse pointers.
- Icon-only buttons must carry an accessible name; never reuse one ambiguous
  glyph (X / trash) for different actions (Cancel vs Remove vs Delete File).

Inputs:

- Raised surface, 1px steel border, `--radius-control`. On
  `:focus-visible` the visible frame itself turns `--color-accent-ui` and
  thickens to 2px, with no second outline (approved user decision,
  UI-REFERENCE-III).
- Quality and audio rows form one ruled table without gaps; the chosen row is
  solid orange. The radio mark is a square with a smaller solid square when
  chosen, never a tick (approved user decision).
- Checkboxes are native inputs with one shared mark: a 16px square with a 2px
  line in the text colour and 2px corners; checked, an accent fill with a dark
  tick. Forced colours use the native control (UI-BOX-CONSISTENCY).
- **Form inputs keep a font size that avoids mobile focus zoom (16px on
  coarse pointers; never below 16px for `input`/`select` on mobile).**
- Labels are always visible; placeholder is never the only label.
- Select keeps native behaviour (Platform dropdown is a spec requirement).

Status:

- Status badges: small rounded rectangle, semantic colour + text
  (`Queued`, `Downloading`, `Completed`, `Failed`, `Cancelled`, …). Same
  vocabulary and colours app-wide.

Progress:

- Progress bar always paired with human-readable meta: percent, downloaded /
  total bytes, speed, ETA (as available), plus the status label.
- `role="progressbar"` with ARIA value attributes is preserved.
- Fills use accent orange; states use status colours, not the fill alone.

---

## 6. Responsive and accessibility

- Responsive from phone to desktop; phone is a first-class target
  (PRODUCT_SPEC §34). Desktop-dense rows (queue, library) collapse into
  stacked cards on mobile; no horizontal scrolling tables on small screens.
- Body text 14–16px on desktop; inputs 16px+ on mobile (no focus zoom).
- Touch targets ≥ 44px on coarse pointers.
- Colour contrast: body text meets WCAG AA against its surface; orange is
  checked against dark ink or white backgrounds before shipping. New or
  changed meaningful colour combinations are verified per the contrast
  rules in §2; `npm run check:contrast` is a small regression guardrail.
- Visible keyboard focus everywhere (`--focus-ring`; framed inputs and
  selects per §5); focus order follows DOM order; disclosure panels use `aria-expanded` / `aria-controls`.
- Live regions: errors `role="alert"`, background completions `role="status"`
  (existing conventions stay).
- Respect `prefers-reduced-motion`: progress transitions and any future
  animation degrade to instant state changes.
- Thumbnails/artwork are decorative (`alt=""`) unless they carry information
  not present in adjacent text.

---

## 7. Activity and Library patterns

Activity (PRODUCT_SPEC §18):

- Per-job collapsible disclosure, **collapsed by default** — never a global,
  always-open global log sidebar (not approved; PRODUCT_SPEC §18).
- Structured `HH:MM:SS message` rows in mono font, tabular timestamps.
- Clean human-readable events only; no raw `yt-dlp` terminal output.
- Loading / empty / error states with retry, as implemented today.
- When reused across multiple job cards, panel IDs must be unique
  (current fixed `id="activity-list"` is single-use).

Library (PRODUCT_SPEC §20–21):

- Desktop: scannable list/table (`Name, Type, Size, Downloaded At, Format,
  Location, Path`); mobile: card per item carrying the same fields.
- Selecting an item reveals a detail panel (title, artwork, URL, platform,
  size, format, path, membership).
- One item-level **Delete** entry (red danger styling) opens a single
  confirmation dialog that keeps catalog-only removal and Delete File
  clearly distinct; the behaviour (defaults, copy choice, retry and
  guards) is defined only in PRODUCT_SPEC §21.
- Deletion is ID-based through the API; no arbitrary filesystem paths.

---

## 8. Decorative elements — do not copy 1:1

Take the mood, not the artefacts. The following stay out of the product:

- Low-contrast micro-text captions.
- Photo collages, model photography, slogan blocks ("Good media travels
  further"), fake ad banners.
- CPU / disk / network system monitors.
- `Convert`, `About` nav entries; `Pause All`, `Clear All`, drag handles,
  Play/Folder icon rows — no backend behaviour behind them.
- Fake fixed format lists (4K/1080p/720p…) — real options come from the
  backend analysis.
- Global always-on Activity stream; raw terminal-style output.
- Scanlines, glow, and any texture that hurts readability.

---

## 9. Behaviour rule

No screen, action, navigation entry, status, or flow may be invented because
it exists in the reference image. Product behaviour comes from
`PRODUCT_SPEC.md`; technical boundaries (backend-authoritative data, ID-based
APIs, normalized formats, job state machine) come from `ARCHITECTURE.md`.
The reference contributes **visual language only**.
