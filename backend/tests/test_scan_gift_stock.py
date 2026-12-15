"""回归测试：扫码返回的库存包含搭送库存，与开单的可售库存口径一致"""
from decimal import Decimal

import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.warehouse import Warehouse

BARCODE = "6900000000001"


@pytest.fixture
def shop(test_db):
    brand, cat = Brand(name="B", code="B1"), Category(name="C", code="C1")
    warehouses = [Warehouse(name="主仓", type="主仓"), Warehouse(name="分店仓", type="分店仓")]
    customer = Customer(name="客户", phone="13800000000")
    test_db.add_all([brand, cat, customer, *warehouses])
    test_db.commit()
    product = Product(name="P", brand_id=brand.id, category_id=cat.id, barcode=BARCODE,
                      purchase_price=Decimal("100"), sale_price=Decimal("150"), unit="台")
    test_db.add(product)
    test_db.commit()
    return test_db, product, warehouses, customer


@pytest.mark.parametrize("stocks,expected", [
    ([(0, 2)], 2),              # 只剩搭送
    ([(3, 2)], 5),              # 正常 + 搭送
    ([(1, 0), (0, 4)], 5),      # 分散在两个仓库
    ([(3, None)], 3),           # 老数据 gift_quantity 为 NULL
    ([(0, 0)], 0),              # 无库存
    ([], 0),                    # 没有库存记录
])
def test_scan_stock_matches_sellable_stock(client, auth_headers, shop, stocks, expected):
    db, product, warehouses, customer = shop
    for warehouse, (quantity, gift) in zip(warehouses, stocks):
        inv = Inventory(product_id=product.id, warehouse_id=warehouse.id, quantity=quantity)
        db.add(inv)
        db.commit()
        inv.gift_quantity = gift
        db.commit()

    data = client.get(f"/api/v1/inventory/products/scan/{BARCODE}", headers=auth_headers).json()["data"]

    assert data["total_stock"] == expected
    assert data["has_stock"] is (expected > 0)

    # 扫码显示的库存应当正好能全部卖出，多一台就不行
    def order(quantity):
        return client.post("/api/v1/sales/orders", headers=auth_headers, json={
            "customer_id": customer.id,
            "items": [{"product_id": product.id, "quantity": quantity, "unit_price": 150}],
        }).status_code

    assert order(expected + 1) == 400
    if expected:
        assert order(expected) == 200
