from pathlib import Path
from typing import Any

import pytest

from spotify_playlist_backup.settings import DataDir


@pytest.fixture
def data_dir(tmp_path: Path) -> DataDir:
    return DataDir(tmp_path)


def playlist(name: str, owner: str = "me", playlist_id: str | None = None) -> dict[str, Any]:
    return {"id": playlist_id or name, "name": name, "owner": {"id": owner}}


def track(uri: str, name: str = "Song", artists: tuple[str, ...] = ("Artist",)) -> dict[str, Any]:
    return {
        "track": {
            "uri": uri,
            "type": "track",
            "name": name,
            "artists": [{"name": artist} for artist in artists],
        },
    }


class FakeSpotify:
    """The part of spotipy.Spotify the app uses; pages hold two items to exercise paging."""

    def __init__(self, playlists: list[dict[str, Any]], items: dict[str, list[Any]]) -> None:
        self.playlists = playlists
        self.items = items
        self.created: list[dict[str, Any]] = []
        self.added: list[tuple[str, list[str]]] = []
        self.descriptions: dict[str, str] = {}

    def _page(self, items: list[Any], offset: int = 0) -> dict[str, Any]:
        rest = items[offset + 2 :]
        page = {"items": items[offset : offset + 2], "next": "more" if rest else None}

        return {**page, "_all": items, "_offset": offset + 2}

    def next(self, result: dict[str, Any]) -> dict[str, Any]:
        return self._page(result["_all"], result["_offset"])

    def current_user(self) -> dict[str, Any]:
        return {"id": "me", "display_name": "Me"}

    def current_user_playlists(self, limit: int) -> dict[str, Any]:
        return self._page(self.playlists)

    def playlist_items(self, playlist_id: str, **kwargs: Any) -> dict[str, Any]:
        return self._page(self.items[playlist_id])

    def user_playlist_create(self, user: str, name: str, public: bool) -> dict[str, Any]:
        created = {"id": f"new-{len(self.created)}", "name": name, "public": public}
        self.created.append(created)

        return created

    def playlist_add_items(self, playlist_id: str, uris: list[str]) -> None:
        self.added.append((playlist_id, uris))

    def playlist_change_details(self, playlist_id: str, description: str) -> None:
        self.descriptions[playlist_id] = description
