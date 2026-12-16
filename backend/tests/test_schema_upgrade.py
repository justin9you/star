"""旧数据库补字段：失败要报出来；恢复旧备份后不用重启就能用"""
import sqlite3

import pytest
import sqlalchemy
from sqlalchemy import create_engine

from app import database
from app.services import backup as backup_service


@pytest.fixture
def old_db(tmp_path, make_backup):
    """很早以前的数据库：只有核心表，缺少后来加的字段和表"""
    return make_backup(tmp_path / "old.db")


def _columns(path, table):
    conn = sqlite3.connect(path)
    try:
        return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    finally:
        conn.close()


@pytest.fixture
def engine_for():
    engines = []

    def make(path):
        engines.append(create_engine(f"sqlite:///{path}"))
        return engines[-1]
    yield make
    for engine in engines:
        engine.dispose()


def test_adds_missing_columns_and_tables_and_can_run_again(old_db, engine_for):
    engine = engine_for(old_db)
    database.upgrade_schema(engine)
    database.upgrade_schema(engine)
    assert {"barcode", "status"} <= _columns(old_db, "products")
    assert "gift_quantity" in _columns(old_db, "inventory")
    assert "trade_in_amount" in _columns(old_db, "sales_orders")
    assert "previous_purchase_price" in _columns(old_db, "purchase_order_items")
    assert _columns(old_db, "stock_ledger")


def test_failure_to_add_a_column_is_reported(old_db, engine_for):
    engine = engine_for(old_db)

    @sqlalchemy.event.listens_for(engine, "before_cursor_execute")
    def fail(conn, cursor, statement, *args):
        if "ADD COLUMN barcode" in statement:
            raise sqlalchemy.exc.OperationalError(statement, {}, sqlite3.OperationalError("disk I/O error"))

    with pytest.raises(RuntimeError, match="products.barcode"):
        database.upgrade_schema(engine)


class TestRestoreOldBackup:

    @pytest.fixture
    def env(self, backup_env, make_backup):
        _, backup_dir, db_path = backup_env
        db_path.unlink()
        make_backup(db_path, users=2)
        backup_dir.mkdir()
        make_backup(backup_dir / "old.db")
        return backup_dir, db_path

    def test_restored_database_has_new_columns_without_restart(self, env):
        backup_dir, db_path = env
        backup_service.restore_backup("old.db")
        assert "barcode" in _columns(db_path, "products")
        assert "barcode" not in _columns(backup_dir / "old.db", "products")  # 备份文件本身不改
        assert not [p for p in backup_dir.iterdir() if p.suffix != ".db"]

    def test_failed_upgrade_leaves_current_database_untouched(self, env, monkeypatch):
        backup_dir, db_path = env
        before = db_path.read_bytes()

        def fail(engine):
            raise RuntimeError("补字段失败")
        monkeypatch.setattr(database, "upgrade_schema", fail, raising=False)
        with pytest.raises((RuntimeError, ValueError), match="补字段失败"):
            backup_service.restore_backup("old.db")
        assert db_path.read_bytes() == before
        assert [p.name for p in backup_dir.iterdir()] == ["old.db"]
