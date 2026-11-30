import pytest

from spotify_playlist_backup.app import add_schedule, load_playlists
from spotify_playlist_backup.settings import DataDir


def test_missing_config_explains_what_to_do(data_dir: DataDir) -> None:
    with pytest.raises(RuntimeError, match="Copy docs/sample/config.yml"):
        load_playlists(data_dir)


@pytest.mark.parametrize("content", ["", "playlists:\n"])
def test_empty_config_means_no_playlists(data_dir: DataDir, content: str) -> None:
    data_dir.config.write_text(content)

    assert load_playlists(data_dir) == []


class FakeScheduler:
    def __init__(self) -> None:
        self.jobs: list[dict[str, object]] = []

    def add_job(self, **kwargs: object) -> None:
        self.jobs.append(kwargs)


def test_schedules_become_cron_jobs(data_dir: DataDir) -> None:
    scheduler = FakeScheduler()

    add_schedule(scheduler, data_dir, {"source_name": "A", "schedule": "daily", "hour": 6})
    add_schedule(scheduler, data_dir, {"source_name": "B", "schedule": "weekly"})
    add_schedule(scheduler, data_dir, {"source_name": "C", "schedule": "monthly", "day": 15})

    times = [
        {key: job[key] for key in ("hour", "minute", "day_of_week", "day") if key in job}
        for job in scheduler.jobs
    ]

    assert times == [
        {"hour": 6, "minute": 0},
        {"hour": 0, "minute": 0, "day_of_week": "mon"},
        {"hour": 0, "minute": 0, "day": 15},
    ]
    assert [job["id"] for job in scheduler.jobs] == ["backup_A", "backup_B", "backup_C"]


def test_unknown_schedule_fails(data_dir: DataDir) -> None:
    with pytest.raises(RuntimeError, match="Unknown schedule interval: hourly"):
        add_schedule(FakeScheduler(), data_dir, {"source_name": "A", "schedule": "hourly"})
