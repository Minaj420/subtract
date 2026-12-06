# Changelog

## Unreleased

- The app now shows Subtract branding: header logo, browser tab favicon and title, and the user-facing product name. Existing installation settings and data are preserved.
- Backend Python dependencies, including transitive ones, are now pinned in `backend/uv.lock`, and Docker images install from that lock. yt-dlp now lives in the image's project virtualenv, so if you manually set `DOWNLOADER_YT_DLP_BINARY=/usr/local/bin/yt-dlp` (the previous image path), remove that override to use the default `yt-dlp` name; normal installs are unaffected.
- Docker installs now pin yt-dlp 2026.11.23, so image builds use a consistent yt-dlp version.
- Fresh Docker builds no longer return HTTP 500 on the app and health endpoints: FastAPI 0.165.1 is now paired with opentelemetry-api 1.45.3, and CI checks the health of the real built image.
- The frontend now uses React Router 7.18.5, which fixes the security advisories GHSA-2rq8-3rm6-2w8f and GHSA-qhgm-jj2j-75wj.
- The Docker container now runs as a non-root user: set numeric, non-zero `DOWNLOADER_UID` and `DOWNLOADER_GID` (for example in `.env`) and prepare the `data/` folders for that user. Startup refuses root, mismatched IDs and an inaccessible state folder or database files before migrations. Installs that previously ran as root must follow the README upgrade steps first.
