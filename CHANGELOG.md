# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.1] - 2026-12-01

### Fixed
- A failed run of a playlist that was later removed from `config.yml` kept `/healthz` at `failing` for good. At startup the app now drops the results of playlists no longer configured from `status.json`.

## [0.2.0] - 2026-12-01

### Added
- `/healthz` on port 8000 answers with the state and the version of the app (`{"status": "ok", "version": "x.y.z"}`); it answers `503` with `unauthorized` until the one-time authorization is done and `failing` while the last run of any playlist failed. The container health check uses it.
- Each archive run records its result per playlist in `status.json` in the data directory.

### Changed
- **Breaking:** The compose file for an installation is now `deploy/compose.yaml` (for a git stack, set its compose path to it); the `compose.yaml` in the root is a demo with a sample configuration (`just demo`). `deploy/compose.yaml` publishes `/healthz` on the port `SPOTIFY_PLAYLIST_BACKUP_PORT`, which has to be set, and requires `SPOTIFY_PLAYLIST_BACKUP_CLIENT_ID`, `SPOTIFY_PLAYLIST_BACKUP_CLIENT_SECRET`, `SPOTIFY_PLAYLIST_BACKUP_REDIRECT_URI` and `SPOTIFY_PLAYLIST_BACKUP_DATA_DIR`. It runs the container with a read-only file system, without capabilities and without gaining privileges.
- **Breaking:** Authorization is a command of its own, run where the app runs: `docker exec -it <container> spotify-playlist-backup-auth`. Without a token the app logs instructions and waits; once the token exists it continues on its own (startup archive, then the schedules). From a root shell, as some terminals (Dockhand's, for one) open, the command switches to UID 1000 where it may, and otherwise says how to run it as UID 1000.
- The configuration is no longer part of the image or the compose file: `config.yml` is read from the data directory (`/data` in the container, a bind mount of `SPOTIFY_PLAYLIST_BACKUP_DATA_DIR`), which also holds the Spotify token and `status.json` and must be writable by UID 1000. The example is `docs/sample/config.yml`; a missing `config.yml` fails with a message explaining how to create it.
- The image contains the application and builds straight from the repository. It runs Python 3.14 with pinned dependencies as the user `spotify-playlist-backup` (UID 1000).
- Missing Spotify credentials fail with a message naming the variables to set.
- Warns at startup when a configured `source_name` looks like a Spotify-generated playlist, which the Spotify API doesn't provide (see README); the "Source playlist not found" error carries the same note.
- "Source playlist not found" reports how many playlists the library contains and the closest matching names, to make name typos and missing library entries easy to diagnose.
- Source playlist lookup prefers playlists you own; followed playlists of other users are used only when no owned playlist has that name. An ambiguity error is raised only within the chosen group.
- The "archive already exists" check only considers your own playlists, so a followed playlist with the target name no longer causes a run to be skipped.
- Local files in a source playlist are skipped instead of making the run fail. They are logged as "artist - title" and listed in the archive playlist's description (truncated to Spotify's 300 character limit). `{track_count}` counts only the tracks that were actually archived.
- Restart policy is now `unless-stopped` (was `no`).

### Removed
- The `SPOTIFY_AUTH_ONLY` environment variable and the auth-only mode.

### Fixed
- The container stops right away on `docker stop` instead of being killed after 10 seconds.
- An empty config (`playlists:` without entries, or an empty `config.yml`) crashed the app and sent the container into a restart loop. It now logs that there is nothing to archive and keeps running.
- `config.yml` comments documented a default `hour` of 8 for daily and weekly jobs; the actual default is 0.
- Typos ("archieve") in log messages.
- A failing playlist during the `RUN_ON_STARTUP` run no longer aborts the remaining playlists or prevents the scheduler from starting; the error is logged with a traceback.

## [0.1.0] - 2026-11-01

Initial version, migrated unchanged from the Dockhand `spotify` stack.

### Added
- Scheduled archiving of Spotify playlists into private snapshot playlists (APScheduler cron jobs: `daily`, `weekly`, `monthly`).
- YAML configuration with target name templates (`{source_name}`, `{track_count}`, `{date:<strftime>}`).
- Spotify OAuth login with token cached in `/data`, plus an auth-only mode (`SPOTIFY_AUTH_ONLY`).
- Optional archive run on container start (`RUN_ON_STARTUP`).
- Dockerfile and standalone `compose.yaml`.

### Known issues
- Spotify-generated playlists are not supported (see README).
- Local files are not archived (see above). Whether the Web API can add them at all is untested; planned: try adding them separately and fall back to skipping.
- A new copy is created even if the playlist is unchanged; only name collisions are deduplicated.
