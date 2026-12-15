"""回归测试：恢复/上传备份前校验文件是有效的系统数据库"""
import io
import sqlite3

import pytest

API = "/api/v1"


def _users(path):
    conn = sqlite3.connect(path)
    try:
        return conn.execute("SELECT * FROM users ORDER BY id").fetchall()
    finally:
        conn.close()


def _restore(client, auth_headers, filename):
    return client.post(f"{API}/backup/restore", params={"filename": filename}, headers=auth_headers)


def _bad_backups(backup_dir, make_backup):
    """生成各种无效备份，返回 {文件名: 说明}"""
    backup_dir.mkdir(parents=True, exist_ok=True)
    (backup_dir / "garbage.db").write_bytes(b"this is not a database")
    (backup_dir / "empty.db").write_bytes(b"")
    (backup_dir / "corrupt.db").write_bytes(b"SQLite format 3\x00" + b"\xff" * 4080)
    make_backup(backup_dir / "other_app.db", tables=["notes"])
    make_backup(backup_dir / "no_users.db", users=0)
    return ["garbage.db", "empty.db", "corrupt.db", "other_app.db", "no_users.db"]


class TestRestoreValidation:

    @pytest.mark.parametrize("name", ["garbage.db", "empty.db", "corrupt.db", "other_app.db", "no_users.db"])
    def test_rejects_invalid_backup_and_keeps_current_db(self, client, auth_headers, backup_env, make_backup, name):
        _, backup_dir, db_path = backup_env
        _bad_backups(backup_dir, make_backup)

        resp = _restore(client, auth_headers, name)

        assert resp.status_code == 400, resp.json()
        assert db_path.read_bytes() == b"ORIGINAL_DB"
        # 校验失败时不应留下 pre_restore 备份
        assert not list(backup_dir.glob("pre_restore_*.db"))

    def test_error_message_explains_reason(self, client, auth_headers, backup_env, make_backup):
        _, backup_dir, _ = backup_env
        _bad_backups(backup_dir, make_backup)
        assert "不是有效的数据库备份" in _restore(client, auth_headers, "garbage.db").json()["detail"]
        assert "缺少必要的数据表" in _restore(client, auth_headers, "other_app.db").json()["detail"]
        assert "没有任何用户" in _restore(client, auth_headers, "no_users.db").json()["detail"]

    def test_restores_valid_backup(self, client, auth_headers, backup_env, make_backup):
        _, backup_dir, db_path = backup_env
        backup_dir.mkdir(parents=True, exist_ok=True)
        good = make_backup(backup_dir / "good.db")

        resp = _restore(client, auth_headers, "good.db")

        assert resp.status_code == 200, resp.json()
        # 恢复后会写入时间转换标记（user_version），所以比较数据而不是字节
        assert _users(db_path) == _users(good)


class TestUploadValidation:

    def test_rejects_invalid_upload_without_leaving_file(self, client, auth_headers, backup_env):
        _, backup_dir, _ = backup_env
        resp = client.post(f"{API}/backup/upload",
                           files={"file": ("junk.db", io.BytesIO(b"junk"), "application/octet-stream")},
                           headers=auth_headers)
        assert resp.status_code == 400
        assert list(backup_dir.iterdir()) == []

    def test_invalid_upload_does_not_clobber_existing_backup(self, client, auth_headers, backup_env, make_backup):
        _, backup_dir, _ = backup_env
        backup_dir.mkdir(parents=True, exist_ok=True)
        existing = make_backup(backup_dir / "keep.db")
        original = existing.read_bytes()

        resp = client.post(f"{API}/backup/upload",
                           files={"file": ("keep.db", io.BytesIO(b"junk"), "application/octet-stream")},
                           headers=auth_headers)

        assert resp.status_code == 400
        assert existing.read_bytes() == original
