import os
import re
import shutil
import sqlite3
import time
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Iterator, Optional

from app.config import settings


def get_backup_dir() -> Path:
    backup_dir = Path(settings.BACKUP_DIR)
    backup_dir.mkdir(parents=True, exist_ok=True)
    return backup_dir


BACKUP_SUFFIX = ".db"
AUTO_BACKUP_PATTERN = re.compile(r"yaxing_auto_(\d{8})\.db")


def auto_backup_filename(day: date) -> str:
    return f"yaxing_auto_{day:%Y%m%d}{BACKUP_SUFFIX}"


def auto_backup_date(filename: str) -> Optional[date]:
    """从文件名取自动备份的日期；不是自动备份或日期无效则返回 None"""
    match = AUTO_BACKUP_PATTERN.fullmatch(filename)
    if not match:
        return None
    try:
        return datetime.strptime(match.group(1), "%Y%m%d").date()
    except ValueError:
        return None


def resolve_backup_path(filename: str) -> Path:
    """把用户给的备份文件名解析为备份目录内的路径。

    只接受不含目录成分的 .db 文件名，拒绝 ../、子目录、绝对路径，防止读写备份目录之外的文件。
    """
    name = (filename or "").strip()
    if (
        not name
        or name != Path(name).name
        or "/" in name
        or "\\" in name
        or name in (".", "..")
        or Path(name).suffix.lower() != BACKUP_SUFFIX
    ):
        raise ValueError(f"非法的备份文件名: {filename}（只允许不含路径的 {BACKUP_SUFFIX} 文件名）")

    backup_dir = get_backup_dir().resolve()
    path = (backup_dir / name).resolve()
    if path.parent != backup_dir:
        raise ValueError(f"非法的备份文件名: {filename}")
    return path


SQLITE_HEADER = b"SQLite format 3\x00"
# 只要求历代版本都有的核心表；后来新增的表由启动时的 init_db 补建，不在此强求
REQUIRED_TABLES = frozenset({"users", "products", "inventory", "warehouses", "sales_orders", "sales_order_items"})


def validate_backup_file(path: Path) -> None:
    """确认文件是本系统可用的 SQLite 数据库，否则抛 ValueError 说明原因。

    依次检查：SQLite 文件头、完整性、核心表齐全、至少一个用户（否则恢复后无法登录）。
    """
    with path.open("rb") as f:
        if f.read(len(SQLITE_HEADER)) != SQLITE_HEADER:
            raise ValueError("不是有效的数据库备份文件")

    try:
        conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    except sqlite3.Error as e:
        raise ValueError(f"无法打开备份文件: {e}") from e
    try:
        check = conn.execute("PRAGMA quick_check").fetchone()
        if not check or check[0] != "ok":
            raise ValueError("备份文件已损坏，完整性检查未通过")
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        missing = REQUIRED_TABLES - tables
        if missing:
            raise ValueError(f"备份文件缺少必要的数据表: {', '.join(sorted(missing))}，不是本系统的备份")
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            raise ValueError("备份中没有任何用户，恢复后将无法登录")
    except sqlite3.DatabaseError as e:
        raise ValueError(f"备份文件已损坏: {e}") from e
    finally:
        conn.close()


def save_uploaded_backup(filename: str, content: bytes) -> Path:
    """校验通过后才落盘；先写临时文件，避免无效上传覆盖同名的已有备份"""
    target = resolve_backup_path(filename)
    tmp = target.with_name(target.name + ".uploading")
    tmp.write_bytes(content)
    try:
        validate_backup_file(tmp)
    except ValueError:
        tmp.unlink(missing_ok=True)
        raise
    os.replace(tmp, target)
    return target


BUSY_TIMEOUT_SECONDS = 5


class DatabaseBusyError(ValueError):
    """数据库一直被占用，暂时无法备份"""


@contextmanager
def _write_then_rename(target: Path) -> Iterator[Path]:
    """先写临时文件，全部成功才改成正式文件名；失败不留残缺文件，也不覆盖同名的已有文件"""
    tmp = target.with_name(target.name + ".tmp")
    try:
        yield tmp
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def _copy_database(source_path: Path, dest_path: Path) -> None:
    """用 SQLite 在线备份复制数据库，只包含已提交的数据"""
    deadline = time.monotonic() + BUSY_TIMEOUT_SECONDS

    def give_up_if_busy(status: int, remaining: int, total: int) -> None:
        # 数据库被锁时 backup() 会无限重试，必须自己设上限，否则整个服务卡住
        if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) and time.monotonic() > deadline:
            raise DatabaseBusyError("数据库正在写入，请稍后再试")

    source = sqlite3.connect(f"{source_path.resolve().as_uri()}?mode=ro", uri=True, timeout=0.1)
    try:
        dest = sqlite3.connect(dest_path)
        try:
            source.backup(dest, progress=give_up_if_busy)
        finally:
            dest.close()
    finally:
        source.close()


def snapshot_database(target: Path) -> None:
    """给当前数据库生成一份一致且校验过的快照"""
    with _write_then_rename(target) as tmp:
        try:
            _copy_database(Path(settings.DATABASE_PATH), tmp)
        except sqlite3.Error as e:
            raise ValueError(f"备份失败: {e}") from e
        validate_backup_file(tmp)


def _save_before_restore(db_path: Path, target: Path) -> None:
    """恢复前保存当前数据库；当前库已损坏时原样保存，不能因此挡住恢复"""
    try:
        snapshot_database(target)
    except DatabaseBusyError:
        raise
    except ValueError:
        with _write_then_rename(target) as tmp:
            shutil.copyfile(db_path, tmp)


def create_backup(filename: Optional[str] = None) -> dict:
    """创建数据库备份"""
    db_path = Path(settings.DATABASE_PATH)
    if not db_path.exists():
        raise ValueError("数据库文件不存在")

    if not filename:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"yaxing_backup_{timestamp}.db"

    backup_path = resolve_backup_path(filename)
    snapshot_database(backup_path)

    return {
        "filename": backup_path.name,
        "size": backup_path.stat().st_size,
        "created_at": datetime.now().isoformat(),
        "path": str(backup_path)
    }


def list_backups() -> list[dict]:
    """列出所有备份文件"""
    backup_dir = get_backup_dir()
    backups = []

    for f in sorted(backup_dir.glob("*.db"), reverse=True):
        stat = f.stat()
        backups.append({
            "filename": f.name,
            "size": stat.st_size,
            "created_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
            "path": str(f),
            "is_auto": auto_backup_date(f.name) is not None
        })

    return backups


def _upgrade_to_current_version(path: Path) -> None:
    """把旧版本的备份升级到当前版本：补缺少的表和字段、UTC 时间转为本机时间"""
    from sqlalchemy import create_engine
    from app import database
    from app.services.tz_migration import convert_utc_to_local

    upgrade_engine = create_engine(f"sqlite:///{path}")
    try:
        database.upgrade_schema(upgrade_engine)
    finally:
        upgrade_engine.dispose()
    convert_utc_to_local(path)


def restore_backup(filename: str) -> dict:
    """恢复备份"""
    backup_path = resolve_backup_path(filename)
    backup_dir = backup_path.parent

    if not backup_path.exists():
        raise ValueError(f"备份文件不存在: {filename}")

    # 先校验再动当前数据库，无效文件不得覆盖
    validate_backup_file(backup_path)

    # 在临时副本上升级，全部成功才替换当前数据库；备份文件本身保持原样
    prepared = backup_path.with_name(backup_path.name + ".restoring")
    try:
        _copy_database(backup_path, prepared)
        _upgrade_to_current_version(prepared)
        _replace_database(prepared, backup_dir)
    finally:
        prepared.unlink(missing_ok=True)

    return {
        "filename": filename,
        "restored_at": datetime.now().isoformat(),
        "message": "数据恢复成功"
    }


def _replace_database(prepared: Path, backup_dir: Path) -> None:
    """备份当前数据库，再用准备好的文件覆盖它"""
    from app.database import engine

    db_path = Path(settings.DATABASE_PATH)

    # 先备份当前数据库
    if db_path.exists():
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        _save_before_restore(db_path, backup_dir / f"pre_restore_{timestamp}.db")

    # 关键：释放所有数据库连接。否则正在运行的引擎连接池仍指向旧库（读到旧数据），
    # Windows 下文件还会被占用导致覆盖失败 —— 这正是“恢复没用”的根因。
    engine.dispose()

    # 清理可能存在的 WAL/SHM，避免旧数据回放覆盖恢复结果
    for suffix in ("-wal", "-shm"):
        side = Path(str(db_path) + suffix)
        if side.exists():
            try:
                side.unlink()
            except Exception:
                pass

    # 恢复备份（此时无打开的连接，覆盖生效）
    shutil.copy2(prepared, db_path)


def delete_backup(filename: str) -> dict:
    """删除备份文件"""
    backup_path = resolve_backup_path(filename)

    if not backup_path.exists():
        raise ValueError(f"备份文件不存在: {filename}")

    backup_path.unlink()

    return {"message": f"备份 {filename} 已删除"}
