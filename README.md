# Downloader

Self-hosted web app that downloads audio and video from media URLs and saves them straight into your Plex Music and Videos folders or an app library. Supported audio outputs can embed text tags and track cover art.

**Status:** v0.1.0, a personal homelab release. Scope: [PRODUCT_SPEC.md](PRODUCT_SPEC.md). Design: [ARCHITECTURE.md](ARCHITECTURE.md).

<!-- Screenshot placeholder: add a New Download page screenshot here. -->

## Quick start

The container runs as a numeric non-root host user. Every Compose command, including `stop`, `ps` and `logs`, fails until `DOWNLOADER_UID` and `DOWNLOADER_GID` are set. On a fresh install:

1. As the normal host user that should own the app data (not with `sudo`), print its IDs with `id -u` and `id -g`.
2. Add them to the `.env` file next to `compose.yml` (create it if missing; keep any lines it already has). If `.env` already sets these two names, edit those lines instead of adding second copies. Example with IDs 1000/1000:

   ```text
   DOWNLOADER_UID=1000
   DOWNLOADER_GID=1000
   ```

   Both values are required and must not be `0`.
3. As the same user, create the three host folders, then start:

   ```bash
   mkdir -p data/state data/staging data/library
   docker compose up --build
   ```

- App: <http://localhost:8080>
- Health: <http://localhost:8080/api/v1/health>
- Persistent host folders (mounted by `compose.yml`): `./data/state/` (database), `./data/staging/` (temporary downloads), `./data/library/` (App Library media). Create them yourself before the first start so that UID/GID can write them; the app never repairs or re-owns them (see [Non-root runtime](#non-root-runtime)).
- Optional Plex: uncomment the Plex `environment` and `volumes` examples in `compose.yml` and mount Plex Music and Videos folders that this UID can write, or add a numeric host group with write access via the commented `group_add` example.

## Non-root runtime

Before database migrations, the start check:

- refuses to run as root (UID or GID `0`) and refuses `DOWNLOADER_UID`/`DOWNLOADER_GID` values that are missing, empty, non-numeric, zero-prefixed or different from the running IDs;
- requires the state folder (`/data/state` in the container) to be a directory the app can read, write and traverse;
- requires each existing `downloader.db`, `downloader.db-wal` and `downloader.db-shm` to be a regular file (a symlink is refused) that the app can read and write.

A failure stops startup with a message in `docker compose logs downloader`; the check creates nothing, uses no fallback path and changes no ownership. Separately from this check, prepare all three host folders (state, staging, Library) before the first start: Docker may create a missing bind source as root, after which the start check refuses a root-owned state folder and the startup write check reports staging or Library as not writable.

**Upgrading an install that previously ran as root.** Files the old image wrote are owned by root, so the new image refuses to start until the app's own folders are prepared. `./data/...` below are the default bind sources; if your `compose.yml` mounts other host paths, use those. Do not continue to a later step until the current one is confirmed.

1. **IDs first.** Add `DOWNLOADER_UID` and `DOWNLOADER_GID` to `.env` as in Quick start, without replacing existing lines. The new `compose.yml` needs them for every Compose command, including `stop`; adding them does not affect the running container.
2. **Keep the old image.** Read the image the running (or last) container actually uses, rather than trusting the `latest` tag, and give it its own tag so a rebuild cannot remove it, for example `docker inspect --format '{{.Image}}' downloader`, then `docker tag <that image ID> downloader:pre-non-root`. Note the ID.
3. **Drain and stop.** Wait until the Queue has no queued or running jobs, then `docker compose stop`. Confirm the container really stopped and exited cleanly: `docker inspect --format '{{.State.Status}} {{.State.ExitCode}} {{.State.OOMKilled}}' downloader` should print `exited 0 false`. If not, do not continue.
4. **Confirm the real host paths.** List the container's bind sources, for example `docker inspect --format '{{range .Mounts}}{{.Source}} -> {{.Destination}}{{println}}{{end}}' downloader`, and note which host folders back `/data/state`, `/data/staging` and `/data/library`. Plex mounts are listed separately.
5. **Back up and verify.** While stopped, make an independent copy of the state folder (the database and any `-wal`/`-shm` files), staging and Library in a separate location. Check that each copy has the same files and sizes (or checksums) as its source. Plex folders are not part of this backup; back them up separately only if you decide they are in scope. Keep the backup untouched.
6. **Prepare only the app's folders.** Give the chosen UID:GID read/write access to the verified state, staging and Library host folders from step 4. Do not change ownership of Plex roots in bulk; grant write access to a Plex target root through its existing owner or a numeric group (`group_add` in `compose.yml`).
7. **Start the new image.** `docker compose up --build -d`, then check the health endpoint, the Settings write check, and that History and Library show the existing entries.

Folders and files the old root container created inside Plex roots stay root-owned: the non-root app may be unable to Retry into them or delete them. Fix just those items on the host if needed.

**Rolling back (suggested method, not verified for this release).** The old image is not claimed to work with a database the new image has migrated, so never start it on the upgraded state folder and never run it on your only backup copy.

1. Stop the new Compose service with `docker compose stop`, then confirm the container is really stopped and not in a restart loop: `docker inspect --format '{{.State.Status}} {{.State.Restarting}} {{.State.ExitCode}}' downloader` should show status `exited` and `false` for restarting. Exit code `0` is not required here: if the start check refused to run (for example root-owned database files) the exit code is `1`, which is fine as long as the container is stopped. If the exit code is not `0`, keep the output of `docker compose logs downloader` before going on.
2. Keep the upgraded state folder, and any media that jobs created after the upgrade, separately; those jobs will not appear in the old version.
3. Make fresh working copies of the pre-upgrade state, staging and Library backups from step 5, keeping the original backup untouched.
4. Start the image tagged in step 2 with the `compose.yml` from that earlier release (its previous run configuration): set its `image:` to `downloader:pre-non-root`, start it without `--build` (otherwise `latest` would be rebuilt and used), and point its state, staging and Library mounts at those working copies.
5. Check the health endpoint, History, Library and that the listed files open.

## Features

- Analyze a URL, then download a single item or choose items from a playlist/album; for a long source the first 25 items are analyzed and shown.
- Audio or video mode with quality choices derived from the source; conversion profiles are MP3, M4A, Opus, FLAC, WAV and MP4.
- New audio files in supported formats (MP3, M4A, FLAC, Opus and Ogg Vorbis; Ogg Vorbis is not a conversion profile above) can embed text tags and, when a valid track thumbnail exists and no front cover is present, cover art; an existing front cover is kept. Video, WAV and unsupported containers are not tagged, and artwork is not guaranteed.
- Save to the App Library (default), Plex Music (audio only) or Plex Videos (video only); a Plex destination is selectable only when configured and the startup write check passed.
- Optional extra physical copy in the App Library for Plex downloads (`Keep a copy in App Library`).
- Plex Music: by default each new audio download gets its own folder, `Title [job-…]` for a single download or `Track Title [item-…]` per collection track. For a collection, the checkbox `Save selected tracks to one album folder` (off by default) puts the selected tracks in one `Title [job-…]` folder. Plex Videos files go directly into the target root. The app triggers no Plex scan.
- Live Queue and Activity with Cancel and Retry, plus Clear History. An interrupted job is not resumed automatically; use Retry.
- Library with size, download date and path. **Remove from Library** keeps the file; confirmed **Delete File** removes one chosen physical copy and is blocked for files shared by several entries.
- Read-only Settings page with effective configuration, destination status and the startup write-check result; the browser remembers your last format/quality choice.

Verification note (not a feature): in a homelab, a Plex Music library scan was verified once. Files were written to both Plex targets, but no Plex Videos scan has been verified; do not assume the Music result applies to Videos.

## Security

There is no application login. Use it on loopback or a trusted private network such as Tailscale, and never expose it publicly. Compose binds to `127.0.0.1` by default; to reach it from other devices:

```bash
DOWNLOADER_BIND_ADDRESS=100.x.y.z docker compose up -d   # Tailscale IP
DOWNLOADER_BIND_ADDRESS=0.0.0.0 docker compose up -d     # trusted private networks only
```

Never use `0.0.0.0` on a network you do not fully trust. You can also set `DOWNLOADER_BIND_ADDRESS` and the host-side `DOWNLOADER_PORT` in a `.env` file next to `compose.yml`.

## Configuration

Optional: if you have no `.env` yet, run `cp .env.example .env` (template: [.env.example](.env.example)).

All app settings are environment variables with the `DOWNLOADER_` prefix (defaults below are the app's own):

| Variable                                       | Default        | Purpose                                   |
| ---------------------------------------------- | -------------- | ----------------------------------------- |
| `DOWNLOADER_STATE_DIR`                         | `data/state`   | SQLite database location                  |
| `DOWNLOADER_STAGING_DIR`                       | `data/staging` | Incomplete/temporary download workspace   |
| `DOWNLOADER_LIBRARY_DIR`                       | `data/library` | App Library media root                    |
| `DOWNLOADER_PLEX_MUSIC_DIR`                    | —              | Plex Music mount (optional)               |
| `DOWNLOADER_PLEX_VIDEO_DIR`                    | —              | Plex Videos mount (optional)              |
| `DOWNLOADER_PLEX_MUSIC_DISPLAY_PATH`           | —              | Human-readable path shown in the UI       |
| `DOWNLOADER_PLEX_VIDEO_DISPLAY_PATH`           | —              | Human-readable path shown in the UI       |
| `DOWNLOADER_FRONTEND_DIST_DIR`                 | —              | Built frontend served by FastAPI          |
| `DOWNLOADER_YT_DLP_BINARY`                     | `yt-dlp`       | yt-dlp binary or path                     |
| `DOWNLOADER_FFMPEG_BINARY`                     | `ffmpeg`       | FFmpeg binary or path                     |
| `DOWNLOADER_FFPROBE_BINARY`                    | `ffprobe`      | ffprobe binary or path                    |
| `DOWNLOADER_DOWNLOAD_CONCURRENCY`              | `2`            | Maximum concurrent jobs                   |
| `DOWNLOADER_ANALYSIS_TIMEOUT_SECONDS`          | `90`           | URL analysis timeout                      |
| `DOWNLOADER_DOWNLOAD_TIMEOUT_SECONDS`          | `3600`         | Download timeout                          |
| `DOWNLOADER_FFMPEG_TIMEOUT_SECONDS`            | `600`          | FFmpeg post-processing timeout            |
| `DOWNLOADER_FFMPEG_CONVERSION_TIMEOUT_SECONDS` | `3600`         | FFmpeg conversion timeout                 |
| `DOWNLOADER_FFPROBE_TIMEOUT_SECONDS`           | `30`           | ffprobe timeout                           |
| `DOWNLOADER_QUEUE_POLL_INTERVAL_SECONDS`       | `1`            | Queue polling interval                    |
| `DOWNLOADER_PROGRESS_MIN_INTERVAL_SECONDS`     | `0.25`         | Minimum interval between progress updates |

The Plex directories are optional mount points configured through Compose/environment. App settings reach the container through `environment:` under the `downloader` service in `compose.yml` (state, staging and library dirs set to `/data/state`, `/data/staging`, `/data/library`, backed by the `./data/...` host folders; Plex values are commented examples), and the image sets `DOWNLOADER_FRONTEND_DIST_DIR`. `DOWNLOADER_BIND_ADDRESS` and `DOWNLOADER_PORT` are different: they come from the project `.env` file or your shell, only feed the Compose `ports:` mapping, and are not app settings. The required `DOWNLOADER_UID` and `DOWNLOADER_GID` also come from `.env` or the shell; Compose uses them for the container `user:` and passes them in for the startup check only (see [Non-root runtime](#non-root-runtime)).

## Development

Setup, checks, repository layout and deployment internals: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## License

GPL-3.0-or-later; see [LICENSE](LICENSE). Third-party attributions, including Simple Icons, are listed in [NOTICE](NOTICE).
