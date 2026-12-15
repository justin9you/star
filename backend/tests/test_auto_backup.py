"""每日自动备份：每天一份、失败可重试、只清理过期的自动备份"""
import asyncio
import sqlite3
from datetime import date, timedelta

import pytest

from app.config import settings
from app.services import auto_backup
from app.services.backup import list_backups, validate_backup_file

TODAY = date(2026, 12, 15)


@pytest.fixture
def env(backup_env, make_backup):
    """数据库是真实的 SQLite 文件"""
    _, backup_dir, db_path = backup_env
    db_path.unlink()
    make_backup(db_path)
    backup_dir.mkdir()
    return backup_dir, db_path


def _names(backup_dir):
    return sorted(p.name for p in backup_dir.iterdir())


class TestCreate:

    def test_creates_one_valid_backup_per_day(self, env):
        backup_dir, _ = env

        assert auto_backup.run_daily_backup(TODAY) is True
        assert auto_backup.run_daily_backup(TODAY) is False
        assert _names(backup_dir) == ["yaxing_auto_20261215.db"]
        validate_backup_file(backup_dir / "yaxing_auto_20261215.db")

        assert auto_backup.run_daily_backup(TODAY + timedelta(days=1)) is True
        assert len(_names(backup_dir)) == 2

    def test_manual_backup_does_not_count_as_daily_backup(self, env, make_backup):
        backup_dir, _ = env
        make_backup(backup_dir / "yaxing_backup_20261215_080000.db")

        assert auto_backup.run_daily_backup(TODAY) is True

    def test_excludes_uncommitted_changes_while_database_in_use(self, env):
        backup_dir, db_path = env
        conn = sqlite3.connect(db_path)
        try:
            conn.execute("INSERT INTO users (id) VALUES (99)")  # 未提交
            auto_backup.run_daily_backup(TODAY)
        finally:
            conn.rollback()
            conn.close()

        copy = sqlite3.connect(backup_dir / "yaxing_auto_20261215.db")
        try:
            assert copy.execute("SELECT id FROM users").fetchall() == [(1,)]
        finally:
            copy.close()

    def test_failure_leaves_no_file_and_can_be_retried(self, env, make_backup):
        backup_dir, db_path = env
        db_path.write_bytes(b"broken")

        with pytest.raises((ValueError, sqlite3.Error)):
            auto_backup.run_daily_backup(TODAY)
        assert _names(backup_dir) == []

        db_path.unlink()
        make_backup(db_path)
        assert auto_backup.run_daily_backup(TODAY) is True

    def test_missing_database_is_not_created(self, env):
        _, db_path = env
        db_path.unlink()

        with pytest.raises((ValueError, sqlite3.Error)):
            auto_backup.run_daily_backup(TODAY)
        assert not db_path.exists()


class TestCleanup:

    def _add(self, backup_dir, *names):
        for name in names:
            (backup_dir / name).write_bytes(b"x")

    def test_removes_only_expired_auto_backups(self, env, monkeypatch):
        backup_dir, _ = env
        monkeypatch.setattr(settings, "BACKUP_RETENTION_DAYS", 30)
        kept = [
            "yaxing_auto_20261115.db",           # 正好 30 天
            "yaxing_backup_20260630_195645.db",  # 手动备份
            "pre_restore_20260630_195703.db",
            "pre_tz_migration_20260630_195703.db",
            "my_backup.db",
            "yaxing_auto_20269999.db",           # 日期无效，不敢删
        ]
        self._add(backup_dir, *kept, "yaxing_auto_20261114.db", "yaxing_auto_20250101.db")

        auto_backup.run_daily_backup(TODAY)

        assert _names(backup_dir) == sorted([*kept, "yaxing_auto_20261215.db"])

    def test_keeps_old_backups_when_todays_backup_fails(self, env):
        backup_dir, db_path = env
        self._add(backup_dir, "yaxing_auto_20250101.db")
        db_path.write_bytes(b"broken")

        with pytest.raises((ValueError, sqlite3.Error)):
            auto_backup.run_daily_backup(TODAY)

        assert _names(backup_dir) == ["yaxing_auto_20250101.db"]


def test_loop_keeps_running_after_a_failure(monkeypatch):
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise OSError("磁盘已满")

    monkeypatch.setattr(auto_backup, "run_daily_backup", flaky)

    async def scenario():
        task = asyncio.create_task(auto_backup.auto_backup_loop(interval_seconds=0.01))
        for _ in range(200):
            if len(calls) >= 3:
                break
            await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())
    assert len(calls) >= 3


def test_list_marks_auto_backups(env, make_backup):
    backup_dir, _ = env
    make_backup(backup_dir / "yaxing_backup_20261215_080000.db")
    auto_backup.run_daily_backup(TODAY)

    assert {b["filename"]: b["is_auto"] for b in list_backups()} == {
        "yaxing_auto_20261215.db": True,
        "yaxing_backup_20261215_080000.db": False,
    }
