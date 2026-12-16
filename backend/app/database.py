from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from pathlib import Path

from app.config import settings

DATABASE_PATH = Path(settings.DATABASE_PATH)
DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    except Exception:
        # 请求处理出错时回滚未提交事务，避免脏数据残留在连接上
        db.rollback()
        raise
    finally:
        db.close()


def upgrade_schema(target_engine):
    """补建缺少的表和字段；可重复执行。启动时和恢复旧备份时都会用到"""
    from app.models import (  # noqa: F401  导入后模型才会注册到 Base.metadata
        user,
        brand,
        category,
        product,
        warehouse,
        inventory,
        customer,
        sales_order,
        old_appliance,
        operation_log,
        purchase_order,
        stock_ledger
    )

    Base.metadata.create_all(bind=target_engine)
    _migrate_add_columns(target_engine)


def init_db():
    from app.models.user import User
    from app.services.auth import get_password_hash

    upgrade_schema(engine)

    # 一次性把旧数据的 UTC 时间转为本机时间（须在创建默认管理员之前）
    _convert_legacy_utc_timestamps()

    # 创建默认管理员用户
    db = SessionLocal()
    try:
        admin_user = db.query(User).filter(User.username == settings.ADMIN_USERNAME).first()
        if not admin_user:
            admin_user = User(
                username=settings.ADMIN_USERNAME,
                name="管理员",
                hashed_password=get_password_hash(settings.ADMIN_PASSWORD)
            )
            db.add(admin_user)
            db.commit()
            print(f"默认管理员用户已创建: {settings.ADMIN_USERNAME}")

        # 回填显示名：admin 默认「管理员」，其他用户先用用户名占位
        users_without_name = db.query(User).filter(User.name.is_(None)).all()
        for u in users_without_name:
            u.name = "管理员" if u.username == settings.ADMIN_USERNAME else u.username
        if users_without_name:
            db.commit()
    except Exception as e:
        print(f"创建默认管理员用户失败: {e}")
    finally:
        db.close()


def _convert_legacy_utc_timestamps():
    """旧库的时间按 UTC 存储，启动时转换一次；转换前先把整个库备份一份"""
    import shutil
    import sqlite3
    from datetime import datetime as _dt

    from app.services.tz_migration import convert_utc_to_local, needs_conversion

    if not DATABASE_PATH.exists() or not needs_conversion(DATABASE_PATH):
        return

    conn = sqlite3.connect(DATABASE_PATH)
    try:
        has_data = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0
    finally:
        conn.close()

    if has_data:
        backup_dir = Path(settings.BACKUP_DIR)
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / f"pre_tz_migration_{_dt.now().strftime('%Y%m%d_%H%M%S')}.db"
        shutil.copyfile(DATABASE_PATH, backup_path)  # 不用 copy2：它保留旧的修改时间，备份时间会显示错
        print(f"时间转换前已备份数据库: {backup_path}")

    convert_utc_to_local(DATABASE_PATH)
    print("已将历史数据的 UTC 时间转换为本机时间")


def _migrate_add_columns(engine):
    """为已有表添加缺少的列并回填默认值；失败时抛出，缺列的库继续运行会到处报错"""
    import sqlalchemy
    new_columns = [
        ("products", "barcode", sqlalchemy.String(50)),
        ("sales_orders", "customer_name", sqlalchemy.String(100)),
        ("sales_orders", "customer_phone", sqlalchemy.String(20)),
        ("sales_orders", "customer_address", sqlalchemy.String(500)),
        ("sales_orders", "subsidy_amount", sqlalchemy.Numeric(10, 2)),
        ("sales_orders", "trade_in_amount", sqlalchemy.Numeric(10, 2)),
        ("sales_orders", "created_by", sqlalchemy.Integer()),
        ("sales_orders", "cancel_reason", sqlalchemy.String(255)),
        ("sales_orders", "cancelled_at", sqlalchemy.DateTime()),
        ("sales_orders", "cancelled_by", sqlalchemy.Integer()),
        ("products", "status", sqlalchemy.Boolean()),
        ("sales_order_items", "product_name", sqlalchemy.String(200)),
        ("sales_order_items", "product_spec", sqlalchemy.String(100)),
        ("sales_order_items", "product_unit", sqlalchemy.String(20)),
        ("sales_order_items", "cost_price", sqlalchemy.Numeric(10, 2)),
        ("purchase_order_items", "previous_purchase_price", sqlalchemy.Numeric(10, 2)),
        ("inventory", "gift_quantity", sqlalchemy.Integer()),
        ("users", "name", sqlalchemy.String(50)),
    ]
    inspector = sqlalchemy.inspect(engine)
    existing = {table: {c["name"] for c in inspector.get_columns(table)} for table, _, _ in new_columns}

    with engine.connect() as conn:
        for table, column, col_type in new_columns:
            if column in existing[table]:
                continue
            col_type_str = col_type.compile(dialect=engine.dialect)
            try:
                conn.execute(sqlalchemy.text(f"ALTER TABLE {table} ADD COLUMN {column} {col_type_str}"))
                conn.commit()
            except sqlalchemy.exc.SQLAlchemyError as e:
                conn.rollback()
                # 另一个进程刚好同时启动并已加上该列，不算失败
                if "duplicate column name" in str(e):
                    continue
                raise RuntimeError(f"数据库升级失败，无法添加字段 {table}.{column}: {e}") from e

        # 回填：新增列对已有行为 NULL，需补默认值，避免被当成停用/异常
        conn.execute(sqlalchemy.text("UPDATE products SET status = 1 WHERE status IS NULL"))
        conn.execute(sqlalchemy.text("UPDATE sales_orders SET subsidy_amount = 0 WHERE subsidy_amount IS NULL"))
        conn.execute(sqlalchemy.text("UPDATE sales_orders SET trade_in_amount = 0 WHERE trade_in_amount IS NULL"))
        conn.commit()
