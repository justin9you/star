"""已停用的商品不能进货"""
from decimal import Decimal

import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.purchase_order import PurchaseOrder
from app.services import inventory as inventory_service

API = "/api/v1"


@pytest.fixture
def products(test_db):
    """停用、上架、status 为 NULL 的老商品各一个，都没有库存"""
    brand, category = Brand(name="格力"), Category(name="空调")
    test_db.add_all([brand, category])
    test_db.flush()
    result = {}
    for name, status in (("停用空调", False), ("上架空调", True), ("老空调", None)):
        product = Product(name=name, brand_id=brand.id, category_id=category.id,
                          purchase_price=Decimal("100"), sale_price=Decimal("200"))
        test_db.add(product)
        test_db.flush()
        product.status = status
        result[name] = product.id
    test_db.commit()
    return result


@pytest.fixture
def purchase(client, auth_headers):
    return lambda *ids, **extra: client.post(f"{API}/purchase/orders", headers=auth_headers, json={
        "warehouse_id": 1, "items": [{"product_id": i, "quantity": 1, "unit_price": 90, **extra} for i in ids]})


@pytest.mark.parametrize("is_gift", [False, True])
def test_purchase_with_a_disabled_product_is_rejected_as_a_whole(purchase, products, test_db, is_gift):
    resp = purchase(products["上架空调"], products["停用空调"], is_gift=is_gift)
    assert resp.status_code == 400
    assert "停用空调" in resp.json()["detail"] and "已停用" in resp.json()["detail"]
    assert test_db.query(PurchaseOrder).count() == 0
    assert test_db.query(Inventory).count() == 0


def test_active_and_legacy_products_can_be_purchased(purchase, products):
    assert purchase(products["上架空调"], products["老空调"]).status_code == 200


def test_manual_stock_in_is_rejected_too(client, auth_headers, products, test_db):
    stock_in = lambda name: client.post(f"{API}/inventory/inventory/stock-in", headers=auth_headers, json={
        "product_id": products[name], "warehouse_id": 1, "quantity": 1})
    resp = stock_in("停用空调")
    assert resp.status_code == 400
    assert "已停用" in resp.json()["detail"]
    assert test_db.query(Inventory).count() == 0
    assert stock_in("上架空调").status_code == 200


def test_purchase_made_before_disabling_can_still_be_cancelled(client, auth_headers, purchase, products, test_db):
    order_id = purchase(products["上架空调"]).json()["data"]["id"]
    inventory_service.get_product(test_db, products["上架空调"]).status = False
    test_db.commit()
    assert client.post(f"{API}/purchase/orders/{order_id}/cancel", headers=auth_headers).status_code == 200
