# Spotify Playlist Backup

A small containerized service that archives Spotify playlists on a schedule. It is meant for playlists that change over time without you being in control of them, such as collaborative playlists or public playlists of other users that you follow: it keeps dated copies as private playlists in your own account.

> [!WARNING]
> **Spotify-generated playlists do not work.** Release Radar, Discover Weekly ("Dein Mix der Woche"), Daily Mix, On Repeat, Repeat Rewind, Time Capsule and similar playlists can't be read through the Spotify Web API, so they can't be used as a source. Spotify withholds them from apps in development mode and from apps registered since 2024-11-27 ([announcement](https://developer.spotify.com/blog/2024-11-27-changes-to-the-web-api)).

## How it works

1. `config.yml` in the data directory lists the playlists to archive, each with a schedule (`daily`, `weekly`, `monthly`) and a target name template.
2. For each entry, a scheduled job:
    - looks up the source playlist by exact name (fails if missing or ambiguous),
    - collects all track URIs (podcast episodes are skipped),
    - renders the target name from the template,
    - skips the run if a playlist with that name already exists,
    - otherwise creates a new **private** playlist and adds the tracks.
3. With `SPOTIFY_PLAYLIST_BACKUP_RUN_ON_STARTUP=true`, every configured playlist is archived once when the app starts, before the schedules take over.

## Requirements

- Docker with Compose.
- An app in the [Spotify developer dashboard](https://developer.spotify.com/dashboard) with a redirect URI registered, e.g. `https://127.0.0.1/callback` (the page behind it never has to load).

## Installation

[deploy/compose.yaml](deploy/compose.yaml) is the compose file for an installation. It builds the image from the repository, so it works as a git stack of a stack manager such as Dockhand (compose path `deploy/compose.yaml`) or from a clone with `docker compose -f deploy/compose.yaml up -d --build`.

1. Create the data directory, writable by UID 1000 (`mkdir data && chown 1000:1000 data`), and copy [docs/sample/config.yml](docs/sample/config.yml) into it as `config.yml`. List your playlists there.
2. Set the environment variables (see [Configuration](#configuration)) in the stack, or in a `.env` next to the compose file.
3. Start the stack. Without a Spotify token the app logs how to authorize and waits.
4. Authorize once, from a terminal where the app runs: `docker exec -it <container> spotify-playlist-backup-auth` (in Dockhand: open the container's terminal and run `spotify-playlist-backup-auth`). Open the printed URL, approve, and paste the URL you were redirected to. The token is stored in the data directory.

The app notices the token on its own and continues: it runs the optional startup archive and starts the schedules. No restart is needed.

`deploy/compose.yaml` runs the container with a read-only file system and without capabilities. A terminal that opens as root therefore can't switch to the app's user; the command then says so, and `docker exec -it -u 1000 <container> spotify-playlist-backup-auth` works.

## Configuration

### `config.yml`

Start from [docs/sample/config.yml](docs/sample/config.yml), which also documents every option. The file has to be named `config.yml` and live in the data directory (`/data` in the container). It is not part of the image or the repository.

```yaml
playlists:
    - source_name: "Friends Road Trip"
      schedule: weekly
      day_of_week: mon
      hour: 6
      minute: 0
      target_name: "{date:%d.%m.%y} - {source_name}"
```

| Field            | Applies to | Default  | Notes                                |
| ---------------- | ---------- | -------- | ------------------------------------ |
| `source_name`    | all        | required | Exact playlist name, must be unique  |
| `schedule`       | all        | required | `daily`, `weekly` or `monthly`       |
| `day_of_week`    | weekly     | `mon`    | `mon`..`sun`                         |
| `day`            | monthly    | `1`      | Day of month                         |
| `hour`, `minute` | all        | `0`, `0` |                                      |
| `target_name`    | all        | required | Template, see below                  |

Template placeholders: `{source_name}`, `{track_count}`, `{date:<strftime>}` (e.g. `{date:%Y-%m-%d}`).

Changes to `config.yml` take effect when the app restarts.

### Environment variables

Keys, comments and example values: [.env.example](.env.example).

| Variable                                                                | Description                                                                                  |
| ----------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| `SPOTIFY_PLAYLIST_BACKUP_CLIENT_ID` / `SPOTIFY_PLAYLIST_BACKUP_CLIENT_SECRET` | Credentials of your app in the Spotify developer dashboard (required)                   |
| `SPOTIFY_PLAYLIST_BACKUP_REDIRECT_URI`                                  | The redirect URI registered for that app (required)                                          |
| `SPOTIFY_PLAYLIST_BACKUP_DATA_DIR`                                      | The data directory on the host, mounted at `/data` (required)                                |
| `SPOTIFY_PLAYLIST_BACKUP_PORT`                                          | The port on the host for `/healthz` (required)                                               |
| `SPOTIFY_PLAYLIST_BACKUP_RUN_ON_STARTUP`                                | `true` archives all configured playlists once on start (default `false`)                    |
| `TZ`                                                                    | Time zone of the schedules and of `{date:...}` (default `UTC`)                               |

## Monitoring

Each archive run writes its result (`ok`, time, error) per playlist to `status.json` in the data directory. At startup, results of playlists no longer in `config.yml` are dropped.

`/healthz` (port 8000 in the container) answers with the state and the version of the app, e.g. `{"status": "ok", "version": "0.2.0"}`. It answers `503` with the status `unauthorized` until the one-time authorization is done, and `failing` while the most recent run of any playlist failed, until that playlist succeeds again or is removed from `config.yml` and the app restarts. The container's health check uses it, so failures show up in Docker and stack managers. The container restarts automatically (`unless-stopped`). No notifications are sent.

## Demo

`just demo` (or `docker compose up --build`) builds the image and runs it with the sample `config.yml`; `/healthz` is at http://127.0.0.1:8080/healthz. With your Spotify app's credentials in `.env` and the one-time authorization (`docker compose exec spotify-playlist-backup spotify-playlist-backup-auth`) it archives into your account. `docker compose down -v` starts afresh.

## Development

See [AGENTS.md](AGENTS.md), "Development": a devcontainer, Run and Debug (F5) and the `justfile`.

## Known limitations

- **Local files** are not copied into the archive. They are logged and listed in the archive playlist's description.
- A new copy is created even if the playlist is unchanged since the last run; only name collisions are deduplicated.

See [CHANGELOG.md](CHANGELOG.md) for the changes per release.

## License

MIT, see [LICENSE](LICENSE).
