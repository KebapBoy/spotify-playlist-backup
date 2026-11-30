import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from importlib.metadata import version

import pytest

from spotify_playlist_backup.health import health, make_server
from spotify_playlist_backup.settings import DataDir

VERSION = version("spotify-playlist-backup")


def authorize(data_dir: DataDir) -> None:
    data_dir.token.write_text("{}")


def test_unauthorized_without_a_token(data_dir: DataDir) -> None:
    assert health(data_dir) == {"status": "unauthorized", "version": VERSION}


def test_ok_with_a_token_and_no_runs_yet(data_dir: DataDir) -> None:
    authorize(data_dir)

    assert health(data_dir)["status"] == "ok"


def test_failing_while_the_last_run_of_a_playlist_failed(data_dir: DataDir) -> None:
    authorize(data_dir)
    data_dir.status.write_text(json.dumps({"A": {"ok": True}, "B": {"ok": False}}))

    assert health(data_dir)["status"] == "failing"


@pytest.mark.parametrize("content", ["{", "[]", '{"A": "yes"}', '{"A": {}}'])
def test_failing_when_status_json_cannot_be_read(data_dir: DataDir, content: str) -> None:
    authorize(data_dir)
    data_dir.status.write_text(content)

    assert health(data_dir)["status"] == "failing"


@pytest.fixture
def base_url(data_dir: DataDir) -> Iterator[str]:
    server = make_server(data_dir, "127.0.0.1", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    yield f"http://127.0.0.1:{server.server_address[1]}"

    server.shutdown()
    server.server_close()


def test_healthz_answers_200_when_ok(data_dir: DataDir, base_url: str) -> None:
    authorize(data_dir)

    with urllib.request.urlopen(f"{base_url}/healthz") as response:
        assert response.status == 200
        assert json.load(response) == {"status": "ok", "version": VERSION}


def test_healthz_answers_503_when_not_ok(base_url: str) -> None:
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(f"{base_url}/healthz")

    assert error.value.code == 503
    assert json.load(error.value) == {"status": "unauthorized", "version": VERSION}


def test_other_paths_are_not_found(base_url: str) -> None:
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(f"{base_url}/status.json")

    assert error.value.code == 404
