"""Archiving one playlist: find the source, copy its tracks into a new private playlist."""

import difflib
import json
import os
import re
import threading
from datetime import datetime
from typing import Any

from spotify_playlist_backup.settings import DataDir, timezone
from spotify_playlist_backup.spotify_auth import spotify_client

# Spotify doesn't expose its own generated playlists through the Web API (see README)
UNSUPPORTED_SOURCES = (
    "discover weekly",
    "release radar",
    "dein mix der woche",
    "mix der woche",
    "on repeat",
    "repeat rewind",
    "time capsule",
)
UNSUPPORTED_NOTE = (
    "Spotify-generated playlists (Release Radar, Discover Weekly, Daily Mix, ...) "
    "aren't available through the Spotify API and can't be archived."
)

# Spotify limits playlist descriptions to 300 characters and adds at most 100 items per request
DESCRIPTION_LIMIT = 300
BATCH_SIZE = 100

Playlist = dict[str, Any]

# Jobs run in APScheduler's thread pool; status.json is read, changed and written under this lock
STATUS_LOCK = threading.Lock()


def looks_unsupported(name: str) -> bool:
    lowered = name.strip().lower()

    return lowered in UNSUPPORTED_SOURCES or lowered.startswith("daily mix")


def get_all_user_playlists(sp: Any) -> list[Playlist]:
    playlists: list[Playlist] = []
    result = sp.current_user_playlists(limit=50)

    while result:
        playlists.extend(result["items"])
        result = sp.next(result) if result["next"] else None

    return playlists


def is_owned(playlist: Playlist, user_id: str) -> bool:
    return bool(playlist["owner"]["id"] == user_id)


def find_playlist_by_name(playlists: list[Playlist], name: str, user_id: str) -> Playlist:
    matches = [playlist for playlist in playlists if playlist["name"] == name]

    if not matches:
        similar = difflib.get_close_matches(
            name,
            [playlist["name"] for playlist in playlists],
            n=5,
            cutoff=0.4,
        )
        hint = f" Similar names: {similar}." if similar else ""
        note = f" {UNSUPPORTED_NOTE}" if looks_unsupported(name) else ""

        raise RuntimeError(
            f"Source playlist not found: {name} ({len(playlists)} playlists in library)."
            f"{hint}{note}"
        )

    # prefer own playlists; playlists of other users that you follow are the fallback
    owned_matches = [playlist for playlist in matches if is_owned(playlist, user_id)]
    candidates = owned_matches or matches

    if len(candidates) > 1:
        raise RuntimeError(f"Multiple playlists with the same name found: {name}")

    return candidates[0]


def playlist_exists(playlists: list[Playlist], name: str, user_id: str) -> bool:
    return any(playlist["name"] == name and is_owned(playlist, user_id) for playlist in playlists)


def printable(text: str) -> str:
    # names come from other users (collaborators): no line breaks or escape sequences in the log
    return "".join(char if char.isprintable() else " " for char in text)


def describe_track(track: dict[str, Any]) -> str:
    artists = ", ".join(
        artist["name"] for artist in track.get("artists") or [] if artist.get("name")
    )
    name = track.get("name") or "Unknown title"

    return printable(f"{artists} - {name}" if artists else name)


def get_track_uris(sp: Any, playlist_id: str) -> tuple[list[str], list[str]]:
    uris: list[str] = []
    local_tracks: list[str] = []
    result = sp.playlist_items(
        playlist_id,
        additional_types=("track",),
        fields="items(track(uri,type,name,artists(name))),next",
    )

    while result:
        for item in result["items"]:
            track = item.get("track")
            if track and track.get("uri") and track.get("type") == "track":
                # local files can't be added to playlists through the Web API
                if track["uri"].startswith("spotify:local:"):
                    local_tracks.append(describe_track(track))
                else:
                    uris.append(track["uri"])

        result = sp.next(result) if result["next"] else None

    return uris, local_tracks


def render_local_tracks_description(local_tracks: list[str]) -> str:
    description = f"Skipped {len(local_tracks)} local file(s): " + "; ".join(local_tracks)

    if len(description) > DESCRIPTION_LIMIT:
        description = description[: DESCRIPTION_LIMIT - 1] + "…"

    return description


def render_name(template: str, source_name: str, track_count: int, now: datetime) -> str:
    name = re.sub(r"\{date:([^}]+)\}", lambda match: now.strftime(match.group(1)), template)

    return name.replace("{source_name}", source_name).replace("{track_count}", str(track_count))


def read_status(data_dir: DataDir) -> dict[str, Any]:
    try:
        with open(data_dir.status, encoding="utf-8") as file:
            status = json.load(file)
    except OSError, ValueError:
        return {}

    return status if isinstance(status, dict) else {}


def write_status(data_dir: DataDir, status: dict[str, Any]) -> None:
    # written next to it and renamed, so /healthz never reads half a file
    temporary = data_dir.status.with_name(data_dir.status.name + ".tmp")
    with open(temporary, "w", encoding="utf-8") as file:
        json.dump(status, file, indent=2)
    os.replace(temporary, data_dir.status)


def record_status(data_dir: DataDir, source_name: str, ok: bool, error: str | None = None) -> None:
    with STATUS_LOCK:
        status = read_status(data_dir)
        status[source_name] = {
            "ok": ok,
            "time": datetime.now(timezone()).isoformat(timespec="seconds"),
            "error": error,
        }
        write_status(data_dir, status)


def prune_status(data_dir: DataDir, source_names: list[str]) -> int:
    """Drops the results of playlists that are no longer configured, so an old failure doesn't
    keep /healthz failing for good. Returns how many were dropped."""
    with STATUS_LOCK:
        if not data_dir.status.exists():
            return 0

        status = read_status(data_dir)
        kept = {name: result for name, result in status.items() if name in source_names}
        dropped = len(status) - len(kept)

        if dropped:
            write_status(data_dir, kept)

        return dropped


def run_archive(data_dir: DataDir, job_config: dict[str, Any]) -> None:
    source_name = job_config["source_name"]

    try:
        archive_playlist(spotify_client(data_dir), job_config)
    except Exception as error:
        record_status(data_dir, source_name, False, str(error))
        raise

    record_status(data_dir, source_name, True)


def archive_playlist(sp: Any, job_config: dict[str, Any]) -> None:
    source_name = job_config["source_name"]
    target_template = job_config["target_name"]

    print(f"Start archiving playlist: {source_name}", flush=True)

    user_id = sp.current_user()["id"]

    playlists = get_all_user_playlists(sp)
    source_playlist = find_playlist_by_name(playlists, source_name, user_id)

    track_uris, local_tracks = get_track_uris(sp, source_playlist["id"])

    if not track_uris:
        raise RuntimeError(f"Source playlist doesn't contain any tracks: {source_name}")

    target_name = render_name(
        template=target_template,
        source_name=source_name,
        track_count=len(track_uris),
        now=datetime.now(timezone()),
    )

    if playlist_exists(playlists, target_name, user_id):
        print(f"Archive playlist already exists: {target_name}", flush=True)
        return

    archive = sp.user_playlist_create(user=user_id, name=target_name, public=False)

    for i in range(0, len(track_uris), BATCH_SIZE):
        sp.playlist_add_items(archive["id"], track_uris[i : i + BATCH_SIZE])

    if local_tracks:
        print(f"Skipped {len(local_tracks)} local file(s) in {source_name}:", flush=True)
        for local_track in local_tracks:
            print(f"  {local_track}", flush=True)

        sp.playlist_change_details(
            archive["id"],
            description=render_local_tracks_description(local_tracks),
        )

    print(f"Archived playlist: {target_name}, Tracks: {len(track_uris)}", flush=True)
