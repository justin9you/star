"""回归测试：作废订单带来的旧电器不再出现在旧电器报表里"""
from decimal import Decimal

import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.customer import Customer
from app.models.old_appliance import OldAppliance
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.services import inventory as inventory_service
from app.services import report as report_service
from app.services import sales as sales_service


@pytest.fixture
def orders_with_old(test_db):
    """两张以旧换新订单（旧空调、旧冰箱），作废冰箱那张；另有一条不挂订单的旧电器"""
    brand, cat, wh = Brand(name="B", code="B1"), Category(name="C", code="C1"), Warehouse(name="主仓", type="主仓")
    customer = Customer(name="客户", phone="13800000000")
    test_db.add_all([brand, cat, wh, customer])
    test_db.commit()
    product = Product(name="P", brand_id=brand.id, category_id=cat.id,
                      purchase_price=Decimal("100"), sale_price=Decimal("150"), unit="台")
    test_db.add(product)
    test_db.commit()
    inventory_service.stock_in(test_db, product.id, wh.id, 10, reason="期初")

    def order_with(category):
        return sales_service.create_order(
            test_db, customer.id, [{"product_id": product.id, "quantity": 1, "unit_price": 150}],
            old_appliances=[{"category": category, "recycle_price": 50}],
        )

    order_with("旧空调")
    cancelled = order_with("旧冰箱")
    sales_service.cancel_order(test_db, cancelled.id, cancel_reason="测试")

    test_db.add(OldAppliance(order_id=None, category="单独回收的旧洗衣机", recycle_price=Decimal("30")))
    test_db.commit()
    return test_db


def test_report_excludes_old_appliances_of_cancelled_orders(orders_with_old):
    categories = {r["category"] for r in report_service.get_old_appliance_report(orders_with_old)}

    assert categories == {"旧空调", "单独回收的旧洗衣机"}


def test_report_api_excludes_cancelled(client, auth_headers, orders_with_old):
    data = client.get("/api/v1/report/old-appliances", headers=auth_headers).json()["data"]

    assert "旧冰箱" not in {r["category"] for r in data}
    assert len(data) == 2
