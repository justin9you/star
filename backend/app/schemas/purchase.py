from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field
from decimal import Decimal


class PurchaseOrderItemCreate(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)
    # 不传时取商品当前进价；传 0 表示 0 元进货，按 0 记账
    unit_price: Optional[Decimal] = Field(default=None, ge=0)
    is_gift: bool = False


class PurchaseOrderItemResponse(BaseModel):
    id: int
    order_id: int
    product_id: int
    product_name: Optional[str] = None
    product_spec: Optional[str] = None
    product_unit: Optional[str] = None
    quantity: int
    unit_price: Decimal
    subtotal: Decimal
    is_gift: bool

    model_config = {"from_attributes": True}


class PurchaseOrderCreate(BaseModel):
    warehouse_id: int
    items: List[PurchaseOrderItemCreate] = Field(min_length=1)
    supplier_name: Optional[str] = None
    supplier_phone: Optional[str] = None
    remark: Optional[str] = None


class PurchaseOrderResponse(BaseModel):
    id: int
    order_no: str
    supplier_name: Optional[str] = None
    supplier_phone: Optional[str] = None
    warehouse_id: int
    warehouse_name: Optional[str] = None
    total_amount: Decimal
    total_quantity: int
    gift_quantity: int
    status: str
    remark: Optional[str] = None
    created_at: datetime
    items: List[PurchaseOrderItemResponse] = []

    model_config = {"from_attributes": True}
