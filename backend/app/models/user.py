from sqlalchemy import Column, Integer, String, DateTime
from app.database import Base
from app.utils.clock import local_now


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    name = Column(String(50), comment="显示名（开单人/顶栏展示用）")
    hashed_password = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=local_now)
    updated_at = Column(DateTime, default=local_now, onupdate=local_now)