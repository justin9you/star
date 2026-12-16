from datetime import datetime, date, timedelta
from typing import Optional
from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import func, or_

from app.models.sales_order import SalesOrder, SalesOrderItem, OrderPayment
from app.models.product import Product
from app.models.inventory import Inventory
from app.models.old_appliance import OldAppliance
from app.services import inventory as inventory_service

ZERO = Decimal("0")


def get_daily_sales(db: Session, target_date: Optional[date] = None) -> dict:
    """今日销售统计"""
    if not target_date:
        target_date = date.today()

    start = datetime.combine(target_date, datetime.min.time())
    end = datetime.combine(target_date, datetime.max.time())

    orders = db.query(SalesOrder).filter(
        SalesOrder.status == "有效",
        SalesOrder.created_at >= start,
        SalesOrder.created_at <= end
    ).all()

    total_orders = len(orders)
    # 金额一律用 Decimal 累加，转 float 会出现 0.30000000000000004
    total_amount = sum((o.final_amount or ZERO for o in orders), ZERO)
    subsidy_amount = sum((o.subsidy_amount or ZERO for o in orders), ZERO)
    total_quantity = 0
    for o in orders:
        for item in o.items:
            total_quantity += item.quantity

    # 今日实收金额（从付款记录统计，排除已作废订单的付款）
    payments = db.query(OrderPayment).join(
        SalesOrder, OrderPayment.order_id == SalesOrder.id
    ).filter(
        SalesOrder.status == "有效",
        OrderPayment.created_at >= start,
        OrderPayment.created_at <= end
    ).all()
    paid_amount = sum((p.amount or ZERO for p in payments), ZERO)

    return {
        "date": target_date.isoformat(),
        "total_quantity": total_quantity,
        "total_orders": total_orders,
        "total_amount": total_amount,
        "subsidy_amount": subsidy_amount,
        "paid_amount": paid_amount
    }


def get_sales_by_day(db: Session, start_date: date, end_date: date) -> list[dict]:
    """按天汇总销售（每天一行，无单的日子为 0），最后附一行合计"""
    days = [get_daily_sales(db, start_date + timedelta(days=i))
            for i in range((end_date - start_date).days + 1)]
    if len(days) <= 1:
        return days

    total = {"date": "合计"}
    for key in ("total_quantity", "total_orders"):
        total[key] = sum(d[key] for d in days)
    for key in ("total_amount", "subsidy_amount", "paid_amount"):
        total[key] = sum((d[key] for d in days), ZERO)
    return days + [total]


def get_profit_stats(db: Session, start_date: date, end_date: date) -> dict:
    """利润统计"""
    start = datetime.combine(start_date, datetime.min.time())
    end = datetime.combine(end_date, datetime.max.time())

    orders = db.query(SalesOrder).filter(
        SalesOrder.status == "有效",
        SalesOrder.created_at >= start,
        SalesOrder.created_at <= end
    ).all()

    revenue = Decimal("0")
    cost = Decimal("0")

    for o in orders:
        # 店里真实收入 = 客户实付 + 国补返款（= 总额 - 优惠 - 旧电器抵扣），漏掉国补会低估利润
        # 旧电器抵扣是让利，和优惠一样减少收入，不加回来
        revenue += o.final_amount + (o.subsidy_amount or ZERO)
        for item in o.items:
            # 优先用成交时的成本快照；旧数据无快照时回退到当前进货价
            if item.cost_price is not None and item.cost_price > 0:
                cost += item.cost_price * item.quantity
            else:
                product = db.query(Product).filter(Product.id == item.product_id).first()
                if product:
                    cost += product.purchase_price * item.quantity

    gross_profit = revenue - cost
    gross_margin = float(gross_profit / revenue * 100) if revenue > 0 else 0

    return {
        "date": start_date.isoformat(),
        "revenue": revenue,
        "cost": cost,
        "gross_profit": gross_profit,
        "gross_margin": gross_margin
    }


def get_top_products(db: Session, limit: int = 10, start_date: Optional[date] = None,
                      end_date: Optional[date] = None) -> list[dict]:
    """热销商品排行"""
    query = db.query(
        SalesOrderItem.product_id,
        func.sum(SalesOrderItem.quantity).label("total_quantity"),
        func.sum(SalesOrderItem.subtotal).label("total_amount")
    ).join(SalesOrder).filter(SalesOrder.status == "有效")

    if start_date:
        query = query.filter(SalesOrder.created_at >= datetime.combine(start_date, datetime.min.time()))
    if end_date:
        query = query.filter(SalesOrder.created_at <= datetime.combine(end_date, datetime.max.time()))

    results = query.group_by(SalesOrderItem.product_id).order_by(func.sum(SalesOrderItem.quantity).desc()).limit(limit).all()

    top_products = []
    for r in results:
        product = db.query(Product).filter(Product.id == r.product_id).first()
        top_products.append({
            "product_id": r.product_id,
            "product_name": product.name if product else "未知",
            "total_quantity": r.total_quantity,
            "total_amount": float(r.total_amount)
        })

    return top_products


# 报表要统计全部库存，不能像列表页那样分页截断
ALL_ROWS = 2 ** 31 - 1


def get_inventory_report(db: Session, warehouse_id: Optional[int] = None) -> list[dict]:
    """库存报表"""
    items, _ = inventory_service.get_inventory_list(db, page=1, page_size=ALL_ROWS, warehouse_id=warehouse_id)
    return items


def get_old_appliance_report(db: Session, start_date: Optional[date] = None,
                              end_date: Optional[date] = None) -> list[dict]:
    """旧货报表：排除已作废订单带来的旧电器；不挂订单的单独回收记录保留"""
    query = db.query(OldAppliance).outerjoin(
        SalesOrder, OldAppliance.order_id == SalesOrder.id
    ).filter(or_(OldAppliance.order_id.is_(None), SalesOrder.status != "已作废"))

    if start_date:
        query = query.filter(OldAppliance.recycle_date >= datetime.combine(start_date, datetime.min.time()))
    if end_date:
        query = query.filter(OldAppliance.recycle_date <= datetime.combine(end_date, datetime.max.time()))

    items = query.order_by(OldAppliance.id.desc()).all()

    result = []
    for item in items:
        wh = inventory_service.get_warehouse(db, item.warehouse_id) if item.warehouse_id else None
        result.append({
            "id": item.id,
            "category": item.category,
            "brand": item.brand,
            "condition": item.condition,
            "recycle_price": float(item.recycle_price),
            "warehouse_name": wh.name if wh else None,
            "recycle_date": item.recycle_date.date().isoformat() if item.recycle_date else None,
            "remark": item.remark
        })

    return result