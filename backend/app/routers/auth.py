from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from datetime import timedelta
import json

from app.database import get_db
from app.schemas.common import Token, ResponseModel, ChangePasswordRequest
from app.config import settings
from app.services.auth import (
    authenticate_user,
    create_user_token,
    get_current_user,
    verify_password,
    get_password_hash,
    oauth2_scheme
)
from app.models.user import User
from app.services.log import log_operation

router = APIRouter()


@router.post("/login", response_model=Token)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    """用户登录"""
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_user_token(user, expires_delta=timedelta(seconds=settings.JWT_EXPIRES_IN))

    # 记录登录日志
    log_operation(db, user.id, "登录", f"用户 {user.username} 登录成功")

    return Token(access_token=access_token, token_type="bearer")


@router.post("/logout")
async def logout(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """用户登出"""
    log_operation(db, current_user.id, "登出", f"用户 {current_user.username} 登出")
    return ResponseModel(message="登出成功")


@router.post("/change-password", response_model=ResponseModel)
async def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """修改当前登录用户的密码"""
    if not verify_password(payload.old_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="原密码不正确"
        )
    if payload.new_password == payload.old_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="新密码不能与原密码相同"
        )

    try:
        current_user.hashed_password = get_password_hash(payload.new_password)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    db.commit()

    log_operation(db, current_user.id, "修改密码", f"用户 {current_user.username} 修改密码")
    return ResponseModel(message="密码修改成功")


@router.get("/me")
async def get_current_user_info(current_user: User = Depends(get_current_user)):
    """获取当前用户信息"""
    return {
        "id": current_user.id,
        "username": current_user.username,
        "name": current_user.name or current_user.username,
        "created_at": current_user.created_at.isoformat()
    }