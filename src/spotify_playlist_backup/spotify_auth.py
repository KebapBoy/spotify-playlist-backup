"""The Spotify client, authorized through OAuth with the token cached in the data directory."""

from typing import Any

import spotipy
from spotipy.oauth2 import SpotifyOAuth

from spotify_playlist_backup.settings import PREFIX, DataDir, env

REQUIRED_ENV = ("CLIENT_ID", "CLIENT_SECRET", "REDIRECT_URI")

SCOPE = (
    "playlist-read-private "
    "playlist-read-collaborative "
    "playlist-modify-private "
    "playlist-modify-public"
)


def auth_manager(data_dir: DataDir) -> SpotifyOAuth:
    missing = [PREFIX + name for name in REQUIRED_ENV if not env(name)]

    if missing:
        raise RuntimeError(
            f"Missing environment variable(s): {', '.join(missing)} (see .env.example)."
        )

    return SpotifyOAuth(
        client_id=env("CLIENT_ID"),
        client_secret=env("CLIENT_SECRET"),
        redirect_uri=env("REDIRECT_URI"),
        scope=SCOPE,
        cache_path=str(data_dir.token),
        open_browser=False,
    )


def spotify_client(data_dir: DataDir) -> Any:
    return spotipy.Spotify(auth_manager=auth_manager(data_dir))


def has_token(data_dir: DataDir) -> bool:
    return auth_manager(data_dir).cache_handler.get_cached_token() is not None
