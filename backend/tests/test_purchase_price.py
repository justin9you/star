"""回归测试：进货单价不能为负、填 0 不会被替换成商品当前进价"""
from decimal import Decimal

import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.warehouse import Warehouse

API = "/api/v1"


@pytest.fixture
def setup(test_db):
    """商品进价 100，主仓无库存"""
    brand = Brand(name="B", code="B1")
    cat = Category(name="C", code="C1")
    wh = Warehouse(name="主仓", type="主仓")
    test_db.add_all([brand, cat, wh])
    test_db.commit()
    product = Product(name="P", brand_id=brand.id, category_id=cat.id,
                      purchase_price=Decimal("100"), sale_price=Decimal("150"), unit="台")
    test_db.add(product)
    test_db.commit()
    return test_db, product, wh


def _post(client, auth_headers, wh, items):
    return client.post(f"{API}/purchase/orders", json={"warehouse_id": wh.id, "items": items},
                       headers=auth_headers)


def _stock(db, product, wh):
    inv = db.query(Inventory).filter_by(product_id=product.id, warehouse_id=wh.id).first()
    return inv.quantity if inv else 0


class TestPurchasePriceValidation:

    @pytest.mark.parametrize("item", [
        {"quantity": 1, "unit_price": -1},
        {"quantity": 0, "unit_price": 100},
        {"quantity": -3, "unit_price": 100},
    ])
    def test_rejects_negative_price_or_non_positive_quantity(self, client, auth_headers, setup, item):
        db, product, wh = setup
        resp = _post(client, auth_headers, wh, [{"product_id": product.id, **item}])
        assert resp.status_code == 422
        assert _stock(db, product, wh) == 0
        db.refresh(product)
        assert product.purchase_price == Decimal("100")

    def test_rejects_empty_items(self, client, auth_headers, setup):
        _, _, wh = setup
        assert _post(client, auth_headers, wh, []).status_code == 422


class TestPurchaseZeroPrice:

    def test_zero_price_is_kept_not_replaced(self, client, auth_headers, setup):
        db, product, wh = setup
        resp = _post(client, auth_headers, wh, [{"product_id": product.id, "quantity": 2, "unit_price": 0}])
        assert resp.status_code == 200, resp.json()

        detail = client.get(f"{API}/purchase/orders/{resp.json()['data']['id']}", headers=auth_headers).json()["data"]
        assert detail["total_amount"] == 0
        assert Decimal(str(detail["items"][0]["unit_price"])) == 0

    def test_missing_price_falls_back_to_product_price(self, client, auth_headers, setup):
        db, product, wh = setup
        resp = _post(client, auth_headers, wh, [{"product_id": product.id, "quantity": 2}])
        assert resp.status_code == 200, resp.json()

        detail = client.get(f"{API}/purchase/orders/{resp.json()['data']['id']}", headers=auth_headers).json()["data"]
        assert detail["total_amount"] == 200


class TestProductCostUpdate:

    def test_zero_price_does_not_overwrite_product_purchase_price(self, client, auth_headers, setup):
        db, product, wh = setup
        resp = _post(client, auth_headers, wh, [{"product_id": product.id, "quantity": 2, "unit_price": 0}])
        assert resp.status_code == 200, resp.json()
        db.refresh(product)
        assert product.purchase_price == Decimal("100")
        assert _stock(db, product, wh) == 2

    def test_positive_price_still_updates_product_purchase_price(self, client, auth_headers, setup):
        db, product, wh = setup
        resp = _post(client, auth_headers, wh, [{"product_id": product.id, "quantity": 1, "unit_price": 120}])
        assert resp.status_code == 200, resp.json()
        db.refresh(product)
        assert product.purchase_price == Decimal("120")
