"""每日自动备份。

店里的电脑会关机，固定时刻执行容易一直错过，所以启动时检查一次、之后每小时检查，
当天还没有自动备份就补一份；失败只记日志，下次检查时重试。
"""
import asyncio
import logging
import os
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from app.config import settings
from app.services.backup import auto_backup_date, auto_backup_filename, get_backup_dir, validate_backup_file

logger = logging.getLogger(__name__)

CHECK_INTERVAL_SECONDS = 3600


def _snapshot_database(target: Path) -> None:
    """用 SQLite 在线备份生成一致的快照；先写临时文件，校验通过才改成正式文件名"""
    source_uri = f"{Path(settings.DATABASE_PATH).resolve().as_uri()}?mode=ro"
    tmp = target.with_name(target.name + ".tmp")
    try:
        source = sqlite3.connect(source_uri, uri=True)
        try:
            dest = sqlite3.connect(tmp)
            try:
                source.backup(dest)
            finally:
                dest.close()
        finally:
            source.close()
        validate_backup_file(tmp)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def _cleanup_expired(today: date) -> None:
    """只清理过期的自动备份；手动备份、恢复前备份等由用户自己决定是否删除"""
    oldest_kept = today - timedelta(days=max(settings.BACKUP_RETENTION_DAYS, 1))
    for path in get_backup_dir().glob("*.db"):
        backup_day = auto_backup_date(path.name)
        if backup_day is not None and backup_day < oldest_kept:
            path.unlink()
            logger.info("已清理过期自动备份: %s", path.name)


def run_daily_backup(today: Optional[date] = None) -> bool:
    """当天还没有自动备份就创建一份并清理过期的；返回是否新建了备份"""
    today = today or date.today()
    target = get_backup_dir() / auto_backup_filename(today)
    if target.exists():
        return False
    _snapshot_database(target)
    logger.info("每日自动备份完成: %s", target.name)
    _cleanup_expired(today)
    return True


async def auto_backup_loop(interval_seconds: float = CHECK_INTERVAL_SECONDS) -> None:
    while True:
        try:
            await asyncio.to_thread(run_daily_backup)
        except Exception:
            # 一次失败（磁盘满、文件被占用等）不能让后续的自动备份都停掉
            logger.exception("每日自动备份失败，将在下次检查时重试")
        await asyncio.sleep(interval_seconds)
