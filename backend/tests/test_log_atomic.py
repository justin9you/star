"""回归测试：收款、作废订单、进货、作废进货单、采购入库写日志失败时，业务数据不能已经存下"""
from decimal import Decimal

import pytest

from app.database import Base
from app.models.brand import Brand
from app.models.category import Category
from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.operation_log import OperationLog
from app.models.product import Product
from app.services import inventory as inventory_service
from app.services import purchase as purchase_service
from app.services import sales as sales_service


@pytest.fixture
def shop(test_db, test_user):
    """主仓有空调，已有一张未收款的销售单和一张进货单"""
    brand, category = Brand(name="格力"), Category(name="空调")
    customer = Customer(name="张三", phone="13800000000")
    test_db.add_all([brand, category, customer])
    test_db.flush()
    product = Product(name="挂机", brand_id=brand.id, category_id=category.id,
                      purchase_price=Decimal("100"), sale_price=Decimal("200"))
    test_db.add(product)
    test_db.flush()
    test_db.add(Inventory(product_id=product.id, warehouse_id=1, quantity=5))
    test_db.commit()
    sale = sales_service.create_order(
        test_db, customer.id, [{"product_id": product.id, "quantity": 2, "unit_price": 200}], user_id=test_user.id)
    purchase = purchase_service.create_purchase_order(
        test_db, 1, [{"product_id": product.id, "quantity": 3, "unit_price": 90}], user_id=test_user.id)
    return {"product_id": product.id, "sale_id": sale.id, "purchase_id": purchase.id, "user_id": test_user.id}


def _pay(db, shop):
    return sales_service.add_payment(
        db, shop["sale_id"], [{"payment_method": "现金", "amount": Decimal("150")}], user_id=shop["user_id"])


def _cancel_sale(db, shop):
    return sales_service.cancel_order(db, shop["sale_id"], user_id=shop["user_id"], cancel_reason="测试")


def _purchase(db, shop):
    return purchase_service.create_purchase_order(
        db, 1, [{"product_id": shop["product_id"], "quantity": 4, "unit_price": 80}], user_id=shop["user_id"])


def _cancel_purchase(db, shop):
    return purchase_service.cancel_purchase_order(db, shop["purchase_id"], user_id=shop["user_id"])


def _stock_in(db, shop):
    return inventory_service.stock_in(
        db, shop["product_id"], 1, 6, Decimal("70"), shop["user_id"], reason="采购入库")


ACTIONS = [
    pytest.param(sales_service, _pay, "添加付款", id="收款"),
    pytest.param(sales_service, _cancel_sale, "作废订单", id="作废订单"),
    pytest.param(purchase_service, _purchase, "创建进货单", id="进货"),
    pytest.param(purchase_service, _cancel_purchase, "作废进货单", id="作废进货单"),
    pytest.param(inventory_service, _stock_in, "采购入库", id="采购入库"),
]


def _saved_rows(db):
    """所有表已提交的内容；先回滚，丢掉没提交的部分"""
    db.rollback()
    return {t.name: [tuple(r) for r in db.execute(t.select().order_by(*t.primary_key))] for t in Base.metadata.sorted_tables}


@pytest.mark.parametrize("service, action, log_type", ACTIONS)
def test_log_failure_saves_nothing(test_db, shop, monkeypatch, service, action, log_type):
    before = _saved_rows(test_db)

    def fail(*args, **kwargs):
        raise RuntimeError("写日志失败")
    monkeypatch.setattr(service, "log_operation", fail)

    with pytest.raises(RuntimeError):
        action(test_db, shop)
    assert _saved_rows(test_db) == before


@pytest.mark.parametrize("service, action, log_type", ACTIONS)
def test_success_saves_the_change_and_one_log(test_db, shop, service, action, log_type):
    logs = test_db.query(OperationLog).filter_by(operation_type=log_type)
    logs_before, rows_before = logs.count(), _saved_rows(test_db)
    action(test_db, shop)
    rows_after = _saved_rows(test_db)
    assert logs.count() == logs_before + 1
    assert logs.order_by(OperationLog.id.desc()).first().user_id == shop["user_id"]
    changed = {name for name in rows_after if rows_after[name] != rows_before[name]}
    assert changed - {"operation_logs"}
