from sqlalchemy import Column, Integer, String, DateTime, Text, Boolean
from sqlalchemy.orm import relationship
from app.database import Base
from app.utils.clock import local_now


class Brand(Base):
    __tablename__ = "brands"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, index=True, nullable=False, comment="品牌名称")
    code = Column(String(50), unique=True, index=True, comment="品牌编码")
    status = Column(Boolean, default=True, comment="状态：True启用，False禁用")
    remark = Column(Text, comment="备注")
    created_at = Column(DateTime, default=local_now, comment="创建时间")
    updated_at = Column(DateTime, default=local_now, onupdate=local_now)

    products = relationship("Product", back_populates="brand")