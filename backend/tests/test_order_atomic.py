"""回归测试：开单要么全部保存，要么全部不保存"""
from decimal import Decimal

import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.old_appliance import OldAppliance
from app.models.operation_log import OperationLog
from app.models.product import Product
from app.models.sales_order import SalesOrder, SalesOrderItem
from app.models.stock_ledger import StockLedger
from app.models.warehouse import Warehouse
from app.services import sales as sales_service

OLD_TYPE = "旧货专用仓"
OLD_FRIDGE = {"category": "旧冰箱", "recycle_price": Decimal("50")}


@pytest.fixture
def shop(test_db, test_user):
    """主仓有 5 台空调；还没有旧货仓"""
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
    return {"customer_id": customer.id, "product_id": product.id, "user_id": test_user.id}


def _create(db, shop, old_appliances):
    return sales_service.create_order(
        db, shop["customer_id"],
        [{"product_id": shop["product_id"], "quantity": 2, "unit_price": 200}],
        old_appliances=old_appliances, user_id=shop["user_id"],
    )


def _assert_nothing_saved(db, shop):
    db.rollback()
    db.expire_all()
    for model in (SalesOrder, SalesOrderItem, StockLedger, OldAppliance, OperationLog):
        assert db.query(model).count() == 0, model.__name__
    assert db.query(Warehouse).filter_by(type=OLD_TYPE).count() == 0
    assert db.query(Inventory).filter_by(product_id=shop["product_id"]).one().quantity == 5


def test_failure_after_creating_old_warehouse_saves_nothing(test_db, shop):
    broken = {"brand": "缺少类型"}
    with pytest.raises(KeyError):
        _create(test_db, shop, [OLD_FRIDGE, broken])
    _assert_nothing_saved(test_db, shop)


def test_failure_writing_the_order_log_saves_nothing(test_db, shop, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("写日志失败")
    monkeypatch.setattr(sales_service, "log_operation", fail)
    with pytest.raises(RuntimeError):
        _create(test_db, shop, [OLD_FRIDGE])
    _assert_nothing_saved(test_db, shop)


def test_first_trade_in_creates_one_old_warehouse_and_reuses_it(test_db, shop):
    first = _create(test_db, shop, [OLD_FRIDGE])
    second = _create(test_db, shop, [OLD_FRIDGE])
    test_db.rollback()  # 没有提交的内容会在这里丢掉

    warehouse = test_db.query(Warehouse).filter_by(type=OLD_TYPE).one()
    saved = test_db.query(OldAppliance).order_by(OldAppliance.id).all()
    assert [(o.order_id, o.warehouse_id) for o in saved] == [(first.id, warehouse.id), (second.id, warehouse.id)]
    assert test_db.query(Inventory).filter_by(product_id=shop["product_id"]).one().quantity == 1
    assert test_db.query(OperationLog).filter_by(operation_type="创建订单").count() == 2
    assert test_db.query(OperationLog).filter_by(operation_type="创建仓库").one().user_id == shop["user_id"]
