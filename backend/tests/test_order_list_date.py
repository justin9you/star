"""回归测试：订单列表日期参数格式错误时报 422，不再静默返回全部订单"""
from datetime import datetime
from decimal import Decimal

import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.customer import Customer
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.services import inventory as inventory_service
from app.services import sales as sales_service

API = "/api/v1/sales/orders"


@pytest.fixture
def orders(test_db):
    """3 月 1 日、3 月 2 日各一单"""
    brand, cat, wh = Brand(name="B", code="B1"), Category(name="C", code="C1"), Warehouse(name="主仓", type="主仓")
    customer = Customer(name="客户", phone="13800000000")
    test_db.add_all([brand, cat, wh, customer])
    test_db.commit()
    product = Product(name="P", brand_id=brand.id, category_id=cat.id,
                      purchase_price=Decimal("100"), sale_price=Decimal("150"), unit="台")
    test_db.add(product)
    test_db.commit()
    inventory_service.stock_in(test_db, product.id, wh.id, 10, reason="期初")
    for day in (1, 2):
        order = sales_service.create_order(
            test_db, customer.id, [{"product_id": product.id, "quantity": 1, "unit_price": 150}])
        order.created_at = datetime(2026, 3, day, 23, 30)
    test_db.commit()


@pytest.mark.parametrize("bad", ["2026/03/01", "not-a-date", "2026-13-01", "20260301"])
def test_invalid_date_rejected(client, auth_headers, orders, bad):
    resp = client.get(API, params={"date": bad}, headers=auth_headers)

    assert resp.status_code == 422


def test_valid_date_filters_that_day(client, auth_headers, orders):
    resp = client.get(API, params={"date": "2026-03-01"}, headers=auth_headers)

    assert resp.status_code == 200
    assert resp.json()["total"] == 1


def test_no_date_returns_all(client, auth_headers, orders):
    assert client.get(API, headers=auth_headers).json()["total"] == 2
