import hashlib
import hmac
from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_PREFIX}/auth/login")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """验证密码"""
    password_bytes = plain_password.encode('utf-8')
    hashed_bytes = hashed_password.encode('utf-8')
    return bcrypt.checkpw(password_bytes, hashed_bytes)


MAX_PASSWORD_BYTES = 72  # bcrypt 只处理前 72 字节


def get_password_hash(password: str) -> str:
    """密码加密；超长时拒绝而不是截断，否则前 72 字节相同的密码都能登录"""
    password_bytes = password.encode('utf-8')
    if len(password_bytes) > MAX_PASSWORD_BYTES:
        raise ValueError("密码太长（最多 72 个英文字符或 24 个汉字）")
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password_bytes, salt)
    return hashed.decode('utf-8')


PASSWORD_FINGERPRINT_CLAIM = "pwd"
PASSWORD_FINGERPRINT_LEN = 16


def password_fingerprint(hashed_password: str) -> str:
    """由当前密码哈希派生的短指纹，写进 token；改密码后哈希变化，旧 token 随之失效"""
    digest = hmac.new(settings.JWT_SECRET.encode("utf-8"), hashed_password.encode("utf-8"), hashlib.sha256)
    return digest.hexdigest()[:PASSWORD_FINGERPRINT_LEN]


def create_user_token(user: User, expires_delta: Optional[timedelta] = None) -> str:
    """为用户签发登录 token，带上密码指纹"""
    return create_access_token(
        {"sub": user.username, PASSWORD_FINGERPRINT_CLAIM: password_fingerprint(user.hashed_password)},
        expires_delta,
    )


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """生成 JWT token"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(seconds=settings.JWT_EXPIRES_IN)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.JWT_SECRET, algorithm="HS256")
    return encoded_jwt


def decode_token(token: str) -> Optional[dict]:
    """解析验证 JWT"""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
        return payload
    except JWTError:
        return None


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
) -> User:
    """获取当前用户"""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无效的认证凭据",
        headers={"WWW-Authenticate": "Bearer"},
    )
    payload = decode_token(token)
    if payload is None:
        raise credentials_exception

    username: str = payload.get("sub")
    if username is None:
        raise credentials_exception

    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise credentials_exception

    # 密码改过（或 token 不带指纹）则拒绝，确保改密码后其他设备上的旧登录失效
    token_fingerprint = payload.get(PASSWORD_FINGERPRINT_CLAIM)
    if not isinstance(token_fingerprint, str) or not hmac.compare_digest(
        token_fingerprint, password_fingerprint(user.hashed_password)
    ):
        raise credentials_exception

    return user


def authenticate_user(db: Session, username: str, password: str) -> Optional[User]:
    """验证用户"""
    user = db.query(User).filter(User.username == username).first()
    if not user:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


def create_user(db: Session, username: str, password: str) -> User:
    """创建用户"""
    hashed_password = get_password_hash(password)
    user = User(username=username, hashed_password=hashed_password)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user