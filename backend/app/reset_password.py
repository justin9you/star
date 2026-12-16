"""忘记登录密码时重置密码：只改密码，订单、库存、客户等数据都不动。

双击项目根目录下的 scripts/reset-password.bat，或在 backend 目录运行：
    python -m app.reset_password [用户名]
"""
import sys
from getpass import getpass

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import DATABASE_PATH, SessionLocal
from app.models.user import User
from app.services.auth import get_password_hash
from app.services.log import log_operation

MIN_PASSWORD_LENGTH = 6
MAX_PASSWORD_BYTES = 72  # bcrypt 只处理前 72 字节


def _check_new_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"新密码至少 {MIN_PASSWORD_LENGTH} 位")
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError("新密码太长（最多 72 个英文字符或 24 个汉字）")


def _get_user(db: Session, username: str) -> User:
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        names = "、".join(name for (name,) in db.query(User.username).all())
        raise ValueError(f"没有用户「{username}」，现有用户：{names or '无'}")
    return user


def reset_password(db: Session, username: str, new_password: str) -> None:
    """重置密码并记操作日志；该用户在所有设备上的旧登录随之失效"""
    _check_new_password(new_password)
    user = _get_user(db, username)
    user.hashed_password = get_password_hash(new_password)
    log_operation(db, user.id, "重置密码", f"通过命令行重置用户 {username} 的密码", commit=False)
    db.commit()


def _reset_interactively(username: str) -> None:
    if not DATABASE_PATH.exists():
        raise ValueError(f"找不到数据库文件：{DATABASE_PATH.resolve()}")
    with SessionLocal() as db:
        _get_user(db, username)
        print(f"正在重置用户「{username}」的登录密码，其他数据不受影响。")
        print("输入密码时屏幕上不会显示任何字符，输完按回车即可。")
        new_password = getpass("新密码: ")
        if getpass("再输入一次: ") != new_password:
            raise ValueError("两次输入的密码不一致")
        reset_password(db, username, new_password)


def main(argv: list[str]) -> int:
    username = argv[0] if argv else settings.ADMIN_USERNAME
    try:
        _reset_interactively(username)
    except (ValueError, SQLAlchemyError) as e:
        print(f"密码没有修改：{e}")
        return 1
    print("密码已重置，请用新密码登录。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
