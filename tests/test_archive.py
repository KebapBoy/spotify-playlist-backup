import json
from datetime import datetime

import pytest

from spotify_playlist_backup.archive import (
    archive_playlist,
    find_playlist_by_name,
    looks_unsupported,
    playlist_exists,
    prune_status,
    record_status,
    render_local_tracks_description,
    render_name,
)
from spotify_playlist_backup.settings import DataDir, timezone
from tests.conftest import FakeSpotify, playlist, track

JOB = {"source_name": "Road Trip", "target_name": "{date:%Y-%m-%d} - {source_name}"}


def test_render_name_fills_in_date_name_and_count() -> None:
    name = render_name(
        "{date:%d.%m.%y} {source_name} ({track_count}) {date:%Y}",
        source_name="Road Trip",
        track_count=12,
        now=datetime(2026, 5, 13),
    )

    assert name == "13.05.26 Road Trip (12) 2026"


def test_find_playlist_prefers_owned_playlists() -> None:
    playlists = [playlist("Mix", owner="friend", playlist_id="theirs"), playlist("Mix")]

    assert find_playlist_by_name(playlists, "Mix", "me")["id"] == "Mix"


def test_find_playlist_falls_back_to_followed_playlists() -> None:
    playlists = [playlist("Mix", owner="friend", playlist_id="theirs")]

    assert find_playlist_by_name(playlists, "Mix", "me")["id"] == "theirs"


def test_find_playlist_fails_on_ambiguous_names() -> None:
    playlists = [playlist("Mix", playlist_id="a"), playlist("Mix", playlist_id="b")]

    with pytest.raises(RuntimeError, match="Multiple playlists"):
        find_playlist_by_name(playlists, "Mix", "me")


def test_find_playlist_names_similar_playlists_when_missing() -> None:
    with pytest.raises(RuntimeError, match=r"1 playlists in library\)\. Similar names: \['Mixx'\]"):
        find_playlist_by_name([playlist("Mixx")], "Mix", "me")


def test_find_playlist_explains_spotify_generated_playlists() -> None:
    with pytest.raises(RuntimeError, match="Spotify-generated"):
        find_playlist_by_name([], "Daily Mix 1", "me")


def test_looks_unsupported() -> None:
    assert looks_unsupported(" Release Radar ")
    assert looks_unsupported("Daily Mix 3")
    assert not looks_unsupported("Road Trip")


def test_playlist_exists_only_counts_owned_playlists() -> None:
    playlists = [playlist("Archive", owner="friend")]

    assert not playlist_exists(playlists, "Archive", "me")
    assert playlist_exists([*playlists, playlist("Archive")], "Archive", "me")


def test_local_tracks_description_is_cut_at_300_characters() -> None:
    description = render_local_tracks_description(["x" * 400])

    assert len(description) == 300
    assert description.endswith("…")


def test_archive_copies_tracks_in_batches_and_skips_local_files() -> None:
    items = [track(f"spotify:track:{i}") for i in range(150)]
    items.append(track("spotify:local:a", name="Demo", artists=("Band",)))
    sp = FakeSpotify([playlist("Road Trip", playlist_id="src")], {"src": items})

    archive_playlist(sp, JOB)

    assert len(sp.created) == 1
    assert sp.created[0]["public"] is False
    assert sp.created[0]["name"].endswith(" - Road Trip")
    assert [len(uris) for _, uris in sp.added] == [100, 50]
    assert sp.descriptions["new-0"] == "Skipped 1 local file(s): Band - Demo"


def test_control_characters_in_local_file_names_are_not_logged() -> None:
    sp = FakeSpotify(
        [playlist("Road Trip", playlist_id="src")],
        {"src": [track("spotify:track:1"), track("spotify:local:a", name="Fake\nArchived x")]},
    )

    archive_playlist(sp, JOB)

    assert sp.descriptions["new-0"] == "Skipped 1 local file(s): Artist - Fake Archived x"


def test_archive_skips_an_existing_archive() -> None:
    target = render_name(JOB["target_name"], "Road Trip", 1, datetime.now(timezone()))
    sp = FakeSpotify(
        [playlist("Road Trip", playlist_id="src"), playlist(target)],
        {"src": [track("spotify:track:1")]},
    )

    archive_playlist(sp, JOB)

    assert sp.created == []


def test_archive_fails_on_an_empty_playlist() -> None:
    sp = FakeSpotify([playlist("Road Trip", playlist_id="src")], {"src": []})

    with pytest.raises(RuntimeError, match="doesn't contain any tracks"):
        archive_playlist(sp, JOB)


def test_record_status_keeps_other_playlists(data_dir: DataDir) -> None:
    record_status(data_dir, "A", True)
    record_status(data_dir, "B", False, "boom")

    status = json.loads(data_dir.status.read_text())

    assert [path.name for path in data_dir.path.iterdir()] == ["status.json"]
    assert status["A"]["ok"] is True
    assert status["B"] == {"ok": False, "time": status["B"]["time"], "error": "boom"}


def test_prune_status_drops_playlists_no_longer_configured(data_dir: DataDir) -> None:
    record_status(data_dir, "A", True)
    record_status(data_dir, "B", False, "boom")

    assert prune_status(data_dir, ["A"]) == 1

    assert list(json.loads(data_dir.status.read_text())) == ["A"]


def test_prune_status_without_playlists_empties_it(data_dir: DataDir) -> None:
    record_status(data_dir, "B", False, "boom")

    assert prune_status(data_dir, []) == 1

    assert json.loads(data_dir.status.read_text()) == {}


def test_prune_status_leaves_a_missing_or_unreadable_file_alone(data_dir: DataDir) -> None:
    assert prune_status(data_dir, ["A"]) == 0
    assert not data_dir.status.exists()

    data_dir.status.write_text("{not json")

    assert prune_status(data_dir, ["A"]) == 0
    assert data_dir.status.read_text() == "{not json"
