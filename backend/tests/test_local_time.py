"""回归测试：时间统一按本机时间存储；旧数据（UTC）一次性转换为本机时间"""
import sqlite3
from datetime import datetime, timedelta

from decimal import Decimal

from app.models.brand import Brand
from app.models.category import Category
from app.models.customer import Customer
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.services import inventory as inventory_service
from app.services import sales as sales_service
from app.services.tz_migration import TZ_MIGRATED_VERSION, convert_utc_to_local

EIGHT_HOURS = timedelta(hours=8)


def _make_utc_db(path, user_version=0):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE sales_orders (id INTEGER PRIMARY KEY, created_at DATETIME, "
                 "updated_at DATETIME, cancelled_at DATETIME, order_no VARCHAR)")
    conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, created_at DATETIME, updated_at DATETIME)")
    conn.executemany("INSERT INTO sales_orders VALUES (?, ?, ?, ?, ?)", [
        (1, "2026-03-09 20:00:00.123456", "2026-03-09 20:00:00.123456", None, "SO1"),
        (2, "2026-03-10 01:30:00", "2026-03-10 01:30:00", "2026-03-10 02:00:00.000001", "SO2"),
    ])
    conn.execute("INSERT INTO users VALUES (1, '2026-01-01 00:00:00.000000', NULL)")
    conn.execute(f"PRAGMA user_version = {user_version}")
    conn.commit()
    conn.close()
    return path


def _rows(path, sql):
    conn = sqlite3.connect(path)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


class TestConvertUtcToLocal:

    def test_shifts_all_datetime_columns_and_keeps_format(self, tmp_path):
        db = _make_utc_db(tmp_path / "old.db")

        assert convert_utc_to_local(db, offset=EIGHT_HOURS) is True

        assert _rows(db, "SELECT created_at, updated_at, cancelled_at, order_no FROM sales_orders ORDER BY id") == [
            ("2026-03-10 04:00:00.123456", "2026-03-10 04:00:00.123456", None, "SO1"),
            ("2026-03-10 09:30:00", "2026-03-10 09:30:00", "2026-03-10 10:00:00.000001", "SO2"),
        ]
        assert _rows(db, "SELECT created_at, updated_at FROM users") == [("2026-01-01 08:00:00.000000", None)]
        assert _rows(db, "PRAGMA user_version") == [(TZ_MIGRATED_VERSION,)]

    def test_runs_only_once(self, tmp_path):
        db = _make_utc_db(tmp_path / "old.db")
        convert_utc_to_local(db, offset=EIGHT_HOURS)

        assert convert_utc_to_local(db, offset=EIGHT_HOURS) is False
        assert _rows(db, "SELECT created_at FROM sales_orders WHERE id = 1") == [("2026-03-10 04:00:00.123456",)]

    def test_skips_already_local_db(self, tmp_path):
        db = _make_utc_db(tmp_path / "new.db", user_version=TZ_MIGRATED_VERSION)

        assert convert_utc_to_local(db, offset=EIGHT_HOURS) is False
        assert _rows(db, "SELECT created_at FROM sales_orders WHERE id = 1") == [("2026-03-09 20:00:00.123456",)]

    def test_tolerates_tables_missing_in_old_backup(self, tmp_path):
        """旧备份可能缺少后来新增的表/列，不应报错"""
        db = tmp_path / "very_old.db"
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, created_at DATETIME)")
        conn.execute("INSERT INTO users VALUES (1, '2026-01-01 00:00:00')")
        conn.commit()
        conn.close()

        assert convert_utc_to_local(db, offset=EIGHT_HOURS) is True
        assert _rows(db, "SELECT created_at FROM users") == [("2026-01-01 08:00:00",)]


class TestRestoreConvertsOldBackup:

    def test_restoring_utc_backup_converts_timestamps(self, client, auth_headers, backup_env, make_backup):
        _, backup_dir, db_path = backup_env
        backup_dir.mkdir(parents=True, exist_ok=True)
        old = make_backup(backup_dir / "old.db")
        conn = sqlite3.connect(old)
        conn.execute("CREATE TABLE operation_logs (id INTEGER PRIMARY KEY, created_at DATETIME)")
        conn.execute("INSERT INTO operation_logs VALUES (1, '2026-03-09 20:00:00.000000')")
        conn.commit()
        conn.close()

        resp = client.post("/api/v1/backup/restore", params={"filename": "old.db"}, headers=auth_headers)

        assert resp.status_code == 200, resp.json()
        assert _rows(db_path, "SELECT created_at FROM operation_logs")[0][0].startswith("2026-03-10 ")
        assert _rows(db_path, "PRAGMA user_version") == [(TZ_MIGRATED_VERSION,)]


class TestNewRecordsUseLocalTime:

    def test_sales_order_created_at_is_local_now(self, test_db):
        brand, cat, wh = Brand(name="B", code="B1"), Category(name="C", code="C1"), Warehouse(name="主仓", type="主仓")
        customer = Customer(name="客户", phone="13800000000")
        test_db.add_all([brand, cat, wh, customer])
        test_db.commit()
        product = Product(name="P", brand_id=brand.id, category_id=cat.id,
                          purchase_price=Decimal("100"), sale_price=Decimal("150"), unit="台")
        test_db.add(product)
        test_db.commit()
        inventory_service.stock_in(test_db, product.id, wh.id, 5, reason="期初")

        order = sales_service.create_order(
            test_db, customer.id, [{"product_id": product.id, "quantity": 1, "unit_price": 150}],
        )

        assert abs(order.created_at - datetime.now()) < timedelta(minutes=1)
