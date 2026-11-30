# AGENTS.md

Instructions for AI coding agents (and humans) working on this repository: architecture, layout and conventions. How to use and run it is in [README.md](README.md).

## Project

A small service (Python) that archives Spotify playlists on a schedule into dated private copies in the user's own account, for playlists that change without the user being in control of them (collaborative playlists, followed playlists of other users). It runs as one container with a data directory for its configuration and state; it has no web interface, only `/healthz`.

## Architecture

- One process: APScheduler's `BlockingScheduler` runs one cron job per playlist in `config.yml`; a thread serves `/healthz` with the standard library's HTTP server.
- **Start** (`app.py`): read `config.yml`, add the jobs, serve `/healthz`, wait until a Spotify token exists (the user authorizes once with the separate command `spotify-playlist-backup-auth`), archive once if `RUN_ON_STARTUP`, then run the schedules. SIGTERM ends the process (as PID 1 Python would ignore it).
- **Archiving** (`archive.py`): find the source among the user's playlists (own ones first), collect its track URIs (local files are skipped and named in the description), create a private playlist with the rendered name unless one exists, add the tracks in batches of 100. Every run records its result per playlist in `status.json`; at startup the app drops the results of playlists no longer configured.
- **State** lives only in the data directory (`SPOTIFY_PLAYLIST_BACKUP_DATA_DIR`, `/data` in the image): `config.yml` (written by the user), `.spotify-token` (spotipy's token cache) and `status.json`.
- **Health** (`health.py`): `ok` with a token and no failed last run, `unauthorized` without a token, `failing` while a last run failed; 200 or 503 with `{"status", "version"}`, the version from the package metadata. It never shows playlist names or errors: the port may be reachable from the network.

## Layout

| Path                              | Contents                                                                                       |
| --------------------------------- | ---------------------------------------------------------------------------------------------- |
| `src/spotify_playlist_backup/`    | The package: `app.py` (entry point, scheduling), `archive.py`, `health.py`, `auth.py` (entry point of the authorization), `spotify_auth.py`, `settings.py` (environment, data directory) |
| `tests/`                          | pytest, with a fake Spotify API (`conftest.py`) and a temporary data directory                  |
| `docs/sample/config.yml`          | The documented example configuration; the demo and development start from it                   |
| `pyproject.toml`, `uv.lock`       | Version (the version source), dependencies, Ruff, mypy and pytest settings                     |
| `Dockerfile`                      | Stages `base` → `build` → `dev` (devcontainer) → `app` (the image)                             |
| `compose.yaml`                    | The demo (`just demo`)                                                                         |
| `deploy/compose.yaml`             | The installation as a Dockhand git stack                                                       |
| `.devcontainer/devcontainer.json` | Template of the devcontainer (the host builds from its own copy)                               |
| `.vscode/`                        | Run and Debug (`launch.json`) and the task `install` (`tasks.json`)                            |
| `justfile`                        | The development commands                                                                       |

## Development

The devcontainer comes from [dev-kit](https://github.com/KebapBoy/dev-kit): the code lives in the Docker volume `spotify-playlist-backup-workspace`, and the host builds the container from its own copies of `.devcontainer/devcontainer.json` and `Dockerfile` (see dev-kit's README, "Files from the host"). It creates `.env` from `.env.example` and starts nothing: **Run and Debug (F5)** (`.vscode/launch.json`) installs the dependencies and creates `data/` with the sample `config.yml` (`just install`), then starts the app with the debugger; `/healthz` is at http://localhost:8000/healthz. To reach Spotify, put your Spotify app's credentials into `.env` and run `just auth` once; the token goes to `data/` (git-ignored).

Use the recipes of the `justfile`, not the tools directly:

| Command                          | Does                                                                                            |
| -------------------------------- | ----------------------------------------------------------------------------------------------- |
| `just check`                     | Ruff (lint and format check), mypy (strict), pytest                                             |
| `just fmt`                       | Sort imports and format                                                                         |
| `just serve`                     | The app from the working tree with the settings of `.env` (F5 starts it with the debugger)      |
| `just auth`                      | The one-time Spotify authorization for `serve`                                                  |
| `just install`                   | Installs the dependencies and creates the data directory (`check`, `fmt`, `serve` run it)       |
| `just demo`                      | Builds the image and runs it with the sample config, `/healthz` at http://127.0.0.1:8080/healthz |
| `just release <x.y.z> <summary>` | Release: changelog, version, signed commit and tag (`dev-kit release`, runs `just check` first) |
| `just deploy`                    | Deploys the release on `origin/main` through the Dockhand webhook and waits for `/healthz`      |

The devcontainer signs commits but cannot push: push on the host with `dev-kit-host push spotify-playlist-backup main` (for a release with the tag, e.g. `v0.2.0`).

## Conventions

- Python 3.14 with uv. Dependencies are pinned exactly in `pyproject.toml`, and uv only takes versions that have been out for two weeks (`exclude-newer`); the same for the base image in the `Dockerfile`.
- Formatting: Ruff with 4 spaces, double quotes, trailing commas, lines up to 100 characters. Run `just fmt` before every commit (`just check` checks it). mypy runs strict over `src` and `tests`; spotipy and APScheduler have no types, so their objects are `Any` at the edges.
- Settings are environment variables with the prefix `SPOTIFY_PLAYLIST_BACKUP_`, read in `settings.py`. Add every new one with a comment to `.env.example`, to `deploy/compose.yaml` and to the table in the README.
- Paths in the data directory go through `DataDir`; nothing else writes outside it (the image is read-only in `deploy/compose.yaml`).
- Code takes the Spotify client as a parameter where it can (`archive_playlist(sp, …)`), so tests use the fake in `tests/conftest.py`; never call Spotify in tests.
- Secrets and personal data never go into the repository or the logs: no tokens, client secrets, Spotify user IDs or real playlist names. This repository is public; use `example.com` and made-up names.
- Identifiers, comments and docs in English. The README describes what the app does now; it has no open todos or known bugs.

## With every change

1. Add the change to `CHANGELOG.md` ([Keep a Changelog](https://keepachangelog.com/en/1.1.0/)) under `## [Unreleased]`. A release (`just release`) turns that section into `## [x.y.z] - YYYY-MM-DD` under [Semantic Versioning](https://semver.org/spec/v2.0.0.html), sets `version` in `pyproject.toml`, is committed as `chore: release x.y.z` and tagged `v<x.y.z>`. MAJOR for changes that need action from people running it (settings, compose file, data), MINOR for new features, PATCH for fixes.
2. Update `README.md` when features, requirements, installation or configuration change, and this file when the layout or the conventions change.
3. Check: `just fmt`, `just check`, and for changes to the image `just demo` and a request to `/healthz`.
4. Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/): `feat` (MINOR), `fix` (PATCH), `perf` (PATCH), `docs`, `refactor`, `test` or `chore` (no release); `!` after the type plus a `BREAKING CHANGE:` footer for MAJOR. Scopes where they help: `archive`, `health`, `auth`, `config`, `docker`, `dev`. Imperative, lower-case subject up to 72 characters; the body says what changes for the user and why.
