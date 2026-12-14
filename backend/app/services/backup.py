import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.config import settings


def get_backup_dir() -> Path:
    backup_dir = Path(settings.BACKUP_DIR)
    backup_dir.mkdir(parents=True, exist_ok=True)
    return backup_dir


BACKUP_SUFFIX = ".db"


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


def create_backup(filename: Optional[str] = None) -> dict:
    """创建数据库备份"""
    db_path = Path(settings.DATABASE_PATH)
    if not db_path.exists():
        raise ValueError("数据库文件不存在")

    if not filename:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"yaxing_backup_{timestamp}.db"

    backup_path = resolve_backup_path(filename)
    shutil.copy2(db_path, backup_path)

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
            "path": str(f)
        })

    return backups


def restore_backup(filename: str) -> dict:
    """恢复备份"""
    # 延迟导入避免循环依赖
    from app.database import engine

    backup_path = resolve_backup_path(filename)
    backup_dir = backup_path.parent

    if not backup_path.exists():
        raise ValueError(f"备份文件不存在: {filename}")

    db_path = Path(settings.DATABASE_PATH)

    # 先备份当前数据库
    if db_path.exists():
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        pre_restore_backup = backup_dir / f"pre_restore_{timestamp}.db"
        shutil.copy2(db_path, pre_restore_backup)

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
    shutil.copy2(backup_path, db_path)

    return {
        "filename": filename,
        "restored_at": datetime.now().isoformat(),
        "message": "数据恢复成功"
    }


def delete_backup(filename: str) -> dict:
    """删除备份文件"""
    backup_path = resolve_backup_path(filename)

    if not backup_path.exists():
        raise ValueError(f"备份文件不存在: {filename}")

    backup_path.unlink()

    return {"message": f"备份 {filename} 已删除"}


def cleanup_old_backups() -> int:
    """清理过期备份"""
    backup_dir = get_backup_dir()
    retention_days = settings.BACKUP_RETENTION_DAYS
    cutoff = datetime.now().timestamp() - (retention_days * 86400)

    deleted_count = 0
    for f in backup_dir.glob("*.db"):
        if f.stat().st_mtime < cutoff:
            f.unlink()
            deleted_count += 1

    return deleted_count