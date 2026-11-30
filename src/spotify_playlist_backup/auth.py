"""One-time authorization, run where the app runs, e.g. inside its container:

    docker exec -it <container> spotify-playlist-backup-auth

The running app picks up the token on its own.
"""

import os

from spotify_playlist_backup.settings import DataDir
from spotify_playlist_backup.spotify_auth import has_token, spotify_client

# The user the app runs as in the image; the token must belong to it
APP_UID = 1000
APP_GID = 1000


def drop_privileges() -> None:
    # some terminals (Dockhand's, for one) open a root shell
    if os.geteuid() != 0:
        return

    try:
        os.setgroups([])
        os.setgid(APP_GID)
        os.setuid(APP_UID)
    except PermissionError:
        raise SystemExit(
            "This shell runs as root without the right to switch users (the container drops all "
            f"capabilities). Run it as UID {APP_UID} instead: "
            f"docker exec -it -u {APP_UID} <container> spotify-playlist-backup-auth"
        ) from None


def main() -> None:
    drop_privileges()

    data_dir = DataDir.from_env()

    if has_token(data_dir):
        print("A Spotify token already exists; checking that it works...", flush=True)
    else:
        print("Starting Spotify authorization flow...", flush=True)

    user = spotify_client(data_dir).current_user()

    print(f"Authenticated as: {user['display_name']} ({user['id']})", flush=True)


if __name__ == "__main__":
    main()
