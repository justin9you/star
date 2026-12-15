"""一次性把旧数据里按 UTC 存的时间转换为本机时间。

早期版本用 datetime.utcnow 写库，导致显示与按日统计都差 8 小时。
转换完成后把 SQLite 的 user_version 设为 TZ_MIGRATED_VERSION，之后不再重复转换；
恢复一份旧备份时也会按同样规则转换一次。
"""
import importlib
import pkgutil
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

TZ_MIGRATED_VERSION = 1
SQLITE_DATETIME_LEN = 19  # "YYYY-MM-DD HH:MM:SS"


def local_utc_offset() -> timedelta:
    return datetime.now().astimezone().utcoffset() or timedelta(0)


def _datetime_columns() -> dict[str, list[str]]:
    """从 ORM 模型收集所有 DateTime 列：{表名: [列名]}"""
    from sqlalchemy import DateTime

    import app.models
    from app.database import Base

    for module in pkgutil.iter_modules(app.models.__path__):
        importlib.import_module(f"app.models.{module.name}")

    columns: dict[str, list[str]] = {}
    for table in Base.metadata.tables.values():
        names = [c.name for c in table.columns if isinstance(c.type, DateTime)]
        if names:
            columns[table.name] = names
    return columns


def _user_version(conn: sqlite3.Connection) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def needs_conversion(db_path: Path) -> bool:
    conn = sqlite3.connect(db_path)
    try:
        return _user_version(conn) < TZ_MIGRATED_VERSION
    finally:
        conn.close()


def convert_utc_to_local(db_path: Path, offset: Optional[timedelta] = None) -> bool:
    """把数据库里所有 DateTime 列从 UTC 平移到本机时间；已转换过则跳过。

    返回是否执行了转换。整个过程在一个事务里，失败则全部回滚。
    """
    shift = f"{int((offset if offset is not None else local_utc_offset()).total_seconds()):+d} seconds"
    conn = sqlite3.connect(db_path, isolation_level=None)
    try:
        if _user_version(conn) >= TZ_MIGRATED_VERSION:
            return False
        conn.execute("BEGIN IMMEDIATE")
        try:
            existing_tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            for table, columns in _datetime_columns().items():
                if table not in existing_tables:
                    continue
                present = {r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')}
                for col in columns:
                    if col not in present:
                        continue
                    # datetime() 只处理到秒，小数部分原样拼回；无法解析的值不动
                    conn.execute(
                        f'UPDATE "{table}" SET "{col}" = datetime("{col}", ?) || substr("{col}", ?) '
                        f'WHERE "{col}" IS NOT NULL AND datetime("{col}") IS NOT NULL',
                        (shift, SQLITE_DATETIME_LEN + 1),
                    )
            conn.execute(f"PRAGMA user_version = {TZ_MIGRATED_VERSION}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        return True
    finally:
        conn.close()
