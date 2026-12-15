"""回归测试：已停用的商品不能开单，扫码结果标明是否停用"""
from decimal import Decimal

import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.sales_order import SalesOrder
from app.models.warehouse import Warehouse
from app.services import inventory as inventory_service

ORDERS = "/api/v1/sales/orders"
SCAN = "/api/v1/inventory/products/scan"


@pytest.fixture
def shop(test_db):
    """一个停用商品、一个上架商品、一个 status 为 NULL 的老商品，各有库存 5"""
    brand, cat, wh = Brand(name="B", code="B1"), Category(name="C", code="C1"), Warehouse(name="主仓", type="主仓")
    customer = Customer(name="客户", phone="13800000000")
    test_db.add_all([brand, cat, wh, customer])
    test_db.commit()

    def add(name, status):
        product = Product(name=name, brand_id=brand.id, category_id=cat.id, barcode=f"code-{name}",
                          purchase_price=Decimal("100"), sale_price=Decimal("150"), unit="台")
        test_db.add(product)
        test_db.commit()
        product.status = status
        test_db.commit()
        inventory_service.stock_in(test_db, product.id, wh.id, 5, reason="期初")
        return product

    return test_db, customer, {"disabled": add("disabled", False), "active": add("active", True),
                               "legacy": add("legacy", None)}


def _order(client, auth_headers, customer, products):
    items = [{"product_id": p.id, "quantity": 1, "unit_price": 150} for p in products]
    return client.post(ORDERS, json={"customer_id": customer.id, "items": items}, headers=auth_headers)


def _total_stock(db):
    db.expire_all()
    return sum(i.quantity for i in db.query(Inventory).all())


def test_order_with_disabled_product_rejected_and_stock_untouched(client, auth_headers, shop):
    db, customer, products = shop

    resp = _order(client, auth_headers, customer, [products["active"], products["disabled"]])

    assert resp.status_code == 400
    assert "停用" in resp.json()["detail"]
    assert db.query(SalesOrder).count() == 0
    assert _total_stock(db) == 15


@pytest.mark.parametrize("key", ["active", "legacy"])
def test_active_and_legacy_null_status_products_can_be_sold(client, auth_headers, shop, key):
    _, customer, products = shop
    assert _order(client, auth_headers, customer, [products[key]]).status_code == 200


@pytest.mark.parametrize("key,expected", [("disabled", False), ("active", True), ("legacy", True)])
def test_scan_reports_active_state(client, auth_headers, shop, key, expected):
    data = client.get(f"{SCAN}/code-{key}", headers=auth_headers).json()["data"]
    assert data["is_active"] is expected
