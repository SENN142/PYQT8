import os
from datetime import datetime, timedelta

from loguru import logger

from app import logging_config
from app.config import settings


class LogMessage(str):
    def __new__(cls, value, timestamp):
        result = super().__new__(cls, value)
        result.record = {"time": timestamp}
        return result


def test_rotation_rules(tmp_path):
    path = tmp_path / "rotation.log"
    now = datetime.now().astimezone()
    with path.open("w+", encoding="utf-8") as file:
        file.write("normal")
        file.flush()
        assert not logging_config.rotate_daily_or_size(LogMessage("small", now), file)
        file.truncate(logging_config.MAX_LOG_BYTES)
        file.flush()
        assert logging_config.rotate_daily_or_size(LogMessage("next", now), file)
        file.truncate(6)
        file.flush()
    yesterday = (now - timedelta(days=1)).timestamp()
    os.utime(path, (yesterday, yesterday))
    with path.open("a", encoding="utf-8") as file:
        assert logging_config.rotate_daily_or_size(LogMessage("new day", now), file)


def test_loguru_rotates_and_compresses(tmp_path, monkeypatch):
    path = tmp_path / "rotation.log"
    monkeypatch.setattr(settings, "log_file", str(path))
    monkeypatch.setattr(settings, "log_level", "INFO")
    monkeypatch.setattr(logging_config, "MAX_LOG_BYTES", 4096)
    logging_config.setup_logging()
    try:
        for _ in range(12):
            logger.error("test rotation " + "x" * 1000)
        logger.complete()
        assert list(tmp_path.glob("*.gz")), "Expected compressed rotated log"
    finally:
        logger.remove()
