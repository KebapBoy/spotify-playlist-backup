"""The app: reads config.yml, serves /healthz, waits for the one-time authorization, archives
every playlist on its schedule (and once at start with RUN_ON_STARTUP)."""

import signal
import sys
import time
import traceback
from typing import Any

import yaml
from apscheduler.schedulers.blocking import BlockingScheduler

from spotify_playlist_backup.archive import (
    UNSUPPORTED_NOTE,
    looks_unsupported,
    prune_status,
    run_archive,
)
from spotify_playlist_backup.health import serve_in_background
from spotify_playlist_backup.settings import DataDir, http_address, run_on_startup, timezone
from spotify_playlist_backup.spotify_auth import has_token

# How often the instructions are repeated while there is no token
TOKEN_REMINDER_SECONDS = 1800
TOKEN_POLL_SECONDS = 10


def load_playlists(data_dir: DataDir) -> list[dict[str, Any]]:
    try:
        with open(data_dir.config, encoding="utf-8") as file:
            config = yaml.safe_load(file)
    except FileNotFoundError:
        raise RuntimeError(
            f"Config not found: {data_dir.config}. Copy docs/sample/config.yml into the data "
            "directory as config.yml."
        ) from None

    # an empty file or an empty "playlists:" key is read as None
    playlists: list[dict[str, Any]] = (config or {}).get("playlists") or []

    return playlists


def add_schedule(scheduler: Any, data_dir: DataDir, playlist_config: dict[str, Any]) -> None:
    schedule = playlist_config["schedule"]
    time_args = {
        "hour": playlist_config.get("hour", 0),
        "minute": playlist_config.get("minute", 0),
    }

    if schedule == "daily":
        pass
    elif schedule == "weekly":
        time_args["day_of_week"] = playlist_config.get("day_of_week", "mon")
    elif schedule == "monthly":
        time_args["day"] = playlist_config.get("day", 1)
    else:
        raise RuntimeError(f"Unknown schedule interval: {schedule}")

    scheduler.add_job(
        func=run_archive,
        args=[data_dir, playlist_config],
        id=f"backup_{playlist_config['source_name']}",
        replace_existing=True,
        trigger="cron",
        **time_args,
    )


def wait_for_token(data_dir: DataDir) -> None:
    waited = 0

    while not has_token(data_dir):
        if waited % TOKEN_REMINDER_SECONDS == 0:
            print(
                "No Spotify token found. Authorize once from a terminal where the app runs, e.g.:\n"
                "    docker exec -it <container> spotify-playlist-backup-auth\n"
                "(in Dockhand: open the container's terminal and run: "
                "spotify-playlist-backup-auth)\n"
                "Waiting for the token...",
                flush=True,
            )

        time.sleep(TOKEN_POLL_SECONDS)
        waited += TOKEN_POLL_SECONDS

    if waited:
        print("Spotify token found, continuing.", flush=True)


def stop(signum: int, frame: object) -> None:
    # as PID 1 in a container, Python ignores SIGTERM unless it handles it
    sys.exit(0)


def main() -> None:
    signal.signal(signal.SIGTERM, stop)

    data_dir = DataDir.from_env()
    playlists = load_playlists(data_dir)

    dropped = prune_status(data_dir, [playlist["source_name"] for playlist in playlists])
    if dropped:
        print(f"Dropped {dropped} result(s) of playlists no longer configured.", flush=True)

    scheduler = BlockingScheduler(timezone=str(timezone()))

    for playlist_config in playlists:
        add_schedule(scheduler, data_dir, playlist_config)

    host, port = http_address()
    serve_in_background(data_dir, host, port)

    print(f"Running Spotify Playlist Archiver, /healthz on port {port}.", flush=True)

    if not playlists:
        print(
            f"No playlists configured in {data_dir.config}; nothing to archive. "
            "Add playlists and restart.",
            flush=True,
        )

    for playlist_config in playlists:
        if looks_unsupported(playlist_config["source_name"]):
            print(
                f'WARNING: "{playlist_config["source_name"]}" will most likely fail. '
                f"{UNSUPPORTED_NOTE}",
                flush=True,
            )

    wait_for_token(data_dir)

    if run_on_startup():
        for playlist_config in playlists:
            try:
                run_archive(data_dir, playlist_config)
            except Exception:
                print(f"Startup archive failed: {playlist_config.get('source_name')}", flush=True)
                traceback.print_exc()

    scheduler.start()


if __name__ == "__main__":
    main()
