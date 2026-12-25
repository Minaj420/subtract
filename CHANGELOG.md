# Changelog

## Unreleased

- The Subtract logo opens a blank New Download form. The New Download tab keeps
  current selections, and running downloads remain available in Queue.
- On New Download, single-video quality rows now show an approximate total size at the right end of the row (picture plus the audio that is merged in), including YouTube qualities that showed none, such as Premium ones, whose size is read from the stream's own playlist. It stays blank when no reliable size is known, and describes the source streams, not a converted MP4. Downloaded streams are unchanged. Analyze the link again to see it.
- The New Download analysis result is now a single `Media Preview & Output` panel below the URL field. Wide screens use more width, with a larger thumbnail on the left and the output settings and a full-width Download button on the right; narrow screens stack them. Long media and playlist item titles wrap. Options and download behaviour are unchanged.
- New Download output settings are more compact: Audio / Video is a two-part switch, video quality is one column with YouTube-style labels (`1080p HD`, `2160p 4K`; `Up to` appears only when the source is not exactly that size; when Best Available is the same source as the top size it is shown as that row with a `Best` marker) and a toggle for the less common lower ones (a selected one stays visible while the list is collapsed), and Output format and Save to are dropdowns. The per-row source resolution is no longer shown. On desktop the screen is denser so the whole flow fits a laptop screen. Download behaviour is unchanged.
- On wide screens the New Download result now shows the media title in a strip under the panel heading, with the artwork, quality choices and output settings in three columns and Download under the destination. The audio source picker matches the quality list, playlist rows stay on one line on phones, and media titles use the bundled Roboto font (no external font request).
- On New Download, the source and duration now appear as badges on the cover's bottom-right corner on wide screens and beside the cover on narrow ones. The `Single item` badge is gone; playlists keep their `Playlist` badge.
- Playlists without their own cover, such as YouTube Mixes, now show the first available item's thumbnail on New Download. Analyze the link again to see it.
- Playlists on New Download now behave like single videos: Audio or Video is already selected (Audio for YouTube Music, SoundCloud and Bandcamp, Video for other sources), so Download is available right away. Quality rows read `1080p HD` or `2160p 4K` without `Up to`, and the notes are shorter. Which quality is downloaded is unchanged.
- On New Download, the quality and audio source toggles are now short text buttons beside their section title (`Lower [2]`, `Change [3]`) instead of a dashed row in the list.
- On New Download, a single video now shows its four highest qualities. On wide screens `Lower` scrolls the rest inside the same area, so nothing else moves; on phones the list still opens downward. The audio source list scrolls the same way, and each of its rows now names its codec. The cover, the fourth quality and Download end on one line, and the quality and output columns are narrower.
- On New Download, a click anywhere on a quality, audio source or playlist item row now selects it, not only on its text. It also works when the mouse moves slightly while clicking, which Firefox used to ignore.
- On New Download, the audio source toggle shows how many sources it hides. The selected quality row has a visible keyboard focus outline, and Analyze and the setting checkboxes are at least 44 px tall on touch screens.
- On New Download, the note under Output format is now one short sentence and appears only when a conversion format is selected, not for Original. The `MP4 (compatible)` choice is now called `MP4`, with `H.264 + AAC. Plays on most devices.` as its note. Downloaded files are unchanged.
- New Download keeps its link, analysis, choices and job panel when you switch to another page and come back. An analysis started there also continues. Reloading the page still clears them.
- The app now follows the Reference III look: deep navy dark theme with brighter blue lines, slanted navigation tabs with icons, a bundled condensed heading font (no external font request) and wider pages. Panels have cut corners, controls keep small rounded ones, section numbers sit on the panel corner, and quality choices read as one ruled list. Phones show four equal navigation tabs.
- The version shown in the app header and in the API documentation (OpenAPI) now reads 0.2.0 instead of 0.1.0. This is a display fix only; no API paths or behaviour changed.
- The Queue page now matches the New Download look: `Active and queued` and `History` are framed panels, Clear History has its own bar, and each job row has a status colour on its left edge. On wide screens a job fits on one line; on phones its parts stack. Behaviour is unchanged.
- File sizes and download speeds are now shown in decimal units (`kB`, `MB`, `GB`; 1 MB = 1,000,000 bytes), matching macOS Finder, instead of `KiB`, `MiB` and `GiB`. The same file now reads as a slightly larger number; files and downloads are unchanged.
- Boxes and controls look more consistent: quality, audio source and playlist lists are ruled tables with rounded outer corners, checkboxes and secondary buttons match the rest of the design, control heights line up, and buttons no longer stay in their hover colour after a tap. Behaviour is unchanged.

## [0.2.0]

> **Upgrade warning:** Docker Compose now requires numeric, non-zero `DOWNLOADER_UID` and `DOWNLOADER_GID` values, and the state, staging and Library host folders must be prepared for that user before the first start. Follow [Non-root runtime](README.md#non-root-runtime) for upgrading and rolling back.
>
> - Make a verified backup before upgrading, and use a separate working copy of it if you need to roll back.
> - Do not start the old image against upgraded data. Changes made after the upgrade will not appear after you restore the old backup.
> - Plex subfolders that were previously created as root may need targeted access for the new user.

- The app now shows Subtract branding: header logo, browser tab favicon and title, and the user-facing product name. Existing installation settings and data are preserved.
- Backend Python dependencies, including transitive ones, are now pinned in `backend/uv.lock`, and Docker images install from that lock. yt-dlp now lives in the image's project virtualenv, so if you manually set `DOWNLOADER_YT_DLP_BINARY=/usr/local/bin/yt-dlp` (the previous image path), remove that override to use the default `yt-dlp` name; normal installs are unaffected.
- Docker installs now pin yt-dlp 2026.11.23, so image builds use a consistent yt-dlp version.
- Fresh Docker builds no longer return HTTP 500 on the app and health endpoints: FastAPI 0.165.1 is now paired with opentelemetry-api 1.45.3, and CI checks the health of the real built image.
- The frontend now uses React Router 7.18.5, which fixes the security advisories GHSA-2rq8-3rm6-2w8f and GHSA-qhgm-jj2j-75wj.
- The Docker container now runs as a non-root user: set numeric, non-zero `DOWNLOADER_UID` and `DOWNLOADER_GID` (for example in `.env`) and prepare the `data/` folders for that user. Startup refuses root, mismatched IDs and an inaccessible state folder or database files before migrations. Installs that previously ran as root must follow the README upgrade steps first.
