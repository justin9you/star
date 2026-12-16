from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field
from decimal import Decimal


# Customer schemas
class CustomerCreate(BaseModel):
    name: str
    phone: str
    province: Optional[str] = "江苏省"
    city: Optional[str] = "苏州市"
    district: Optional[str] = "吴中区"
    town: Optional[str] = "临湖镇"
    address: Optional[str] = None
    contact: Optional[str] = None
    remark: Optional[str] = None


class CustomerUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    province: Optional[str] = None
    city: Optional[str] = None
    district: Optional[str] = None
    town: Optional[str] = None
    address: Optional[str] = None
    contact: Optional[str] = None
    remark: Optional[str] = None


class CustomerResponse(BaseModel):
    id: int
    name: str
    phone: str
    province: str
    city: str
    district: str
    town: str
    address: Optional[str] = None
    contact: Optional[str] = None
    remark: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# Sales Order Item schemas
class SalesOrderItemCreate(BaseModel):
    product_id: int
    quantity: int = Field(gt=0, description="数量，必须为正整数")
    unit_price: Decimal = Field(ge=0, description="成交单价，不能为负（0 元表示赠送）")


class SalesOrderItemResponse(BaseModel):
    id: int
    order_id: int
    product_id: int
    product_name: Optional[str] = None
    product_spec: Optional[str] = None
    product_unit: Optional[str] = None
    quantity: int
    unit_price: Decimal
    subtotal: Decimal

    model_config = {"from_attributes": True}


# Old Appliance schema (for trade-in)
class OldApplianceCreate(BaseModel):
    category: str
    brand: Optional[str] = None
    condition: str = "旧"
    recycle_price: Decimal = Field(Decimal("0"), ge=0)
    warehouse_id: Optional[int] = None
    remark: Optional[str] = None


class OldApplianceResponse(BaseModel):
    id: int
    category: str
    brand: Optional[str] = None
    condition: str
    recycle_price: Decimal
    warehouse_id: Optional[int] = None
    recycle_date: datetime
    remark: Optional[str] = None

    model_config = {"from_attributes": True}


# Sales Order schemas
class SalesOrderCreate(BaseModel):
    customer_id: int
    items: List[SalesOrderItemCreate] = Field(min_length=1)
    discount_amount: Optional[Decimal] = Field(Decimal("0"), ge=0)
    subsidy_amount: Optional[Decimal] = Field(Decimal("0"), ge=0)
    old_appliances: Optional[List[OldApplianceCreate]] = None
    remark: Optional[str] = None


class SalesOrderUpdate(BaseModel):
    customer_id: Optional[int] = None
    items: Optional[List[SalesOrderItemCreate]] = Field(None, min_length=1)
    discount_amount: Optional[Decimal] = Field(None, ge=0)
    subsidy_amount: Optional[Decimal] = Field(None, ge=0)
    payment_status: Optional[str] = None
    remark: Optional[str] = None


class OrderPaymentCreate(BaseModel):
    payment_method: str
    amount: Decimal = Field(gt=0, description="付款金额，必须大于 0")
    remark: Optional[str] = None


class OrderPaymentResponse(BaseModel):
    id: int
    order_id: int
    payment_method: str
    amount: Decimal
    remark: Optional[str] = None
    created_at: datetime
    created_by_name: Optional[str] = None

    model_config = {"from_attributes": True}


class SalesOrderResponse(BaseModel):
    id: int
    order_no: str
    customer_id: int
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_address: Optional[str] = None
    total_amount: Decimal
    discount_amount: Decimal
    subsidy_amount: Decimal = Decimal("0")
    trade_in_amount: Decimal = Decimal("0")
    final_amount: Decimal
    payment_status: str
    status: str
    paid_amount: Decimal = Decimal("0")
    remark: Optional[str] = None
    created_by: Optional[int] = None
    created_by_name: Optional[str] = None
    cancel_reason: Optional[str] = None
    cancelled_at: Optional[datetime] = None
    created_at: datetime
    items: List[SalesOrderItemResponse] = []
    old_appliances: List[OldApplianceResponse] = []
    payments: List[OrderPaymentResponse] = []

    model_config = {"from_attributes": True}