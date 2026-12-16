"""手动备份与恢复前备份：生成一致的快照，备份时间准确，失败不留残缺文件"""
import os
import sqlite3
from datetime import datetime, timedelta

import pytest

from app.services import backup as backup_service
from app.services.backup import validate_backup_file

API = "/api/v1/backup"


@pytest.fixture
def env(backup_env, make_backup):
    """数据库是真实的 SQLite 文件，最后修改时间在 30 天前"""
    _, backup_dir, db_path = backup_env
    db_path.unlink()
    make_backup(db_path)
    long_ago = (datetime.now() - timedelta(days=30)).timestamp()
    os.utime(db_path, (long_ago, long_ago))
    backup_dir.mkdir()
    return backup_dir, db_path


def _user_ids(path):
    conn = sqlite3.connect(path)
    try:
        return [row[0] for row in conn.execute("SELECT id FROM users ORDER BY id")]
    finally:
        conn.close()


def _open_half_written(db_path):
    """模拟正在写库：改动已写进数据库文件，但还没提交"""
    conn = sqlite3.connect(db_path, isolation_level=None)
    conn.execute("PRAGMA cache_size = 1")
    conn.execute("PRAGMA cache_spill = 1")
    conn.execute("BEGIN")
    conn.execute("CREATE TABLE filler (body TEXT)")
    conn.executemany("INSERT INTO filler VALUES (?)", [("x" * 2000,) for _ in range(200)])
    return conn


def _is_recent(iso_time):
    return abs(datetime.now() - datetime.fromisoformat(iso_time)) < timedelta(minutes=1)


class TestManualBackup:

    def test_backup_is_valid_and_listed_with_real_backup_time(self, client, auth_headers, env):
        backup_dir, db_path = env
        name = client.post(f"{API}/create", headers=auth_headers).json()["data"]["filename"]

        validate_backup_file(backup_dir / name)
        assert _user_ids(backup_dir / name) == _user_ids(db_path)
        [item] = client.get(f"{API}/list", headers=auth_headers).json()["data"]
        assert _is_recent(item["created_at"])
        assert item["is_auto"] is False

    def test_refuses_when_database_is_being_written(self, client, auth_headers, env, monkeypatch):
        backup_dir, db_path = env
        monkeypatch.setattr(backup_service, "BUSY_TIMEOUT_SECONDS", 0.2, raising=False)
        conn = _open_half_written(db_path)
        try:
            resp = client.post(f"{API}/create", headers=auth_headers)
        finally:
            conn.rollback()
            conn.close()
        assert resp.status_code == 400
        assert "稍后再试" in resp.json()["detail"]
        assert list(backup_dir.iterdir()) == []

    def test_refuses_damaged_database_and_keeps_same_named_backup(self, client, auth_headers, env, make_backup):
        backup_dir, db_path = env
        kept = make_backup(backup_dir / "keep.db", users=3)
        db_path.write_bytes(b"SQLite format 3\x00" + b"\xff" * 4080)

        resp = client.post(f"{API}/create", params={"filename": "keep.db"}, headers=auth_headers)
        assert resp.status_code == 400
        assert _user_ids(kept) == [1, 2, 3]
        assert [p.name for p in backup_dir.iterdir()] == ["keep.db"]


class TestBackupBeforeRestore:

    @pytest.fixture
    def good(self, env, make_backup):
        return make_backup(env[0] / "good.db", users=5)

    @staticmethod
    def _restore(client, auth_headers):
        return client.post(f"{API}/restore", params={"filename": "good.db"}, headers=auth_headers)

    def test_keeps_a_valid_copy_of_the_replaced_database(self, client, auth_headers, env, good):
        backup_dir, db_path = env
        assert self._restore(client, auth_headers).status_code == 200
        assert _user_ids(db_path) == [1, 2, 3, 4, 5]

        [saved] = backup_dir.glob("pre_restore_*.db")
        validate_backup_file(saved)
        assert _user_ids(saved) == [1]
        listed = {b["filename"]: b for b in client.get(f"{API}/list", headers=auth_headers).json()["data"]}
        assert _is_recent(listed[saved.name]["created_at"])

    def test_damaged_database_can_still_be_restored(self, client, auth_headers, env, good):
        backup_dir, db_path = env
        damaged = b"SQLite format 3\x00" + b"\xff" * 4080
        db_path.write_bytes(damaged)

        assert self._restore(client, auth_headers).status_code == 200
        assert _user_ids(db_path) == [1, 2, 3, 4, 5]
        [saved] = backup_dir.glob("pre_restore_*.db")
        assert saved.read_bytes() == damaged

    def test_does_not_restore_while_database_is_being_written(self, client, auth_headers, env, good, monkeypatch):
        backup_dir, db_path = env
        monkeypatch.setattr(backup_service, "BUSY_TIMEOUT_SECONDS", 0.2, raising=False)
        conn = _open_half_written(db_path)
        try:
            resp = self._restore(client, auth_headers)
        finally:
            conn.rollback()
            conn.close()
        assert resp.status_code == 400
        assert _user_ids(db_path) == [1]
        assert [p.name for p in backup_dir.iterdir()] == ["good.db"]

    def test_stops_if_the_current_database_cannot_be_saved(self, env, good, monkeypatch):
        backup_dir, db_path = env
        damaged = b"SQLite format 3\x00" + b"\xff" * 4080
        db_path.write_bytes(damaged)

        def disk_full(src, dst, **kwargs):
            with open(dst, "wb") as f:
                f.write(b"half")
            raise OSError("磁盘空间不足")
        monkeypatch.setattr(backup_service.shutil, "copyfile", disk_full)
        with pytest.raises(OSError):
            backup_service.restore_backup("good.db")
        assert db_path.read_bytes() == damaged
        assert [p.name for p in backup_dir.iterdir()] == ["good.db"]
