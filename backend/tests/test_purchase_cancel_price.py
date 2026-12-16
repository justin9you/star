"""作废进货单后，商品进价恢复成进货前的；之后又进过货或手动改过价的，不覆盖"""
from decimal import Decimal

import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.services import purchase as purchase_service


@pytest.fixture
def shop(test_db):
    """商品「冰箱」，当前进价 100"""
    brand = Brand(name="B", code="B1")
    cat = Category(name="C", code="C1")
    wh = Warehouse(name="主仓", type="主仓")
    test_db.add_all([brand, cat, wh])
    test_db.commit()
    product = Product(name="冰箱", brand_id=brand.id, category_id=cat.id,
                      purchase_price=Decimal("100"), sale_price=Decimal("150"), unit="台")
    test_db.add(product)
    test_db.commit()
    return test_db, product, wh


def _buy(shop, *prices, gift=False):
    db, product, wh = shop
    items = [{"product_id": product.id, "quantity": 1, "unit_price": p, "is_gift": gift} for p in prices]
    return purchase_service.create_purchase_order(db, wh.id, items)


def _cancel(shop, order):
    return purchase_service.cancel_purchase_order(shop[0], order.id)


def _price(shop):
    db, product, _ = shop
    db.refresh(product)
    return product.purchase_price


def test_cancel_restores_price_before_the_order(shop):
    order = _buy(shop, 120)
    assert _price(shop) == 120
    _cancel(shop, order)
    assert _price(shop) == 100


def test_cancel_older_order_keeps_newer_price(shop):
    older = _buy(shop, 120)
    _buy(shop, 130)
    _cancel(shop, older)
    assert _price(shop) == 130


def test_cancel_both_orders_returns_to_original_in_any_sequence(shop):
    """先作废旧单再作废新单：不能恢复成已作废的那张单的价格"""
    older, newer = _buy(shop, 120), _buy(shop, 130)
    _cancel(shop, older)
    _cancel(shop, newer)
    assert _price(shop) == 100

    older, newer = _buy(shop, 120), _buy(shop, 130)
    _cancel(shop, newer)
    assert _price(shop) == 120
    _cancel(shop, older)
    assert _price(shop) == 100


def test_newer_order_at_same_price_is_kept(shop):
    older = _buy(shop, 120)
    _buy(shop, 120)
    _cancel(shop, older)
    assert _price(shop) == 120


def test_manual_price_change_after_order_is_kept(shop):
    db, product, _ = shop
    order = _buy(shop, 120)
    product.purchase_price = Decimal("110")
    db.commit()
    _cancel(shop, order)
    assert _price(shop) == 110


def test_manual_change_between_orders_is_what_newer_order_restores(shop):
    db, product, _ = shop
    older = _buy(shop, 120)
    product.purchase_price = Decimal("125")
    db.commit()
    newer = _buy(shop, 130)
    _cancel(shop, older)
    _cancel(shop, newer)
    assert _price(shop) == 125


def test_same_product_twice_in_one_order(shop):
    order = _buy(shop, 120, 130)
    _cancel(shop, order)
    assert _price(shop) == 100


def test_gift_and_zero_price_orders_do_not_affect_price(shop):
    gift, free = _buy(shop, 120, gift=True), _buy(shop, 0)
    _cancel(shop, gift)
    _cancel(shop, free)
    assert _price(shop) == 100


def test_rejected_cancel_does_not_change_price(shop):
    from app.services import inventory as inventory_service
    db, product, wh = shop
    order = _buy(shop, 120)
    inventory_service.stock_out(db, product.id, wh.id, 1)
    with pytest.raises(ValueError, match="库存不足"):
        _cancel(shop, order)
    db.rollback()
    assert _price(shop) == 120


class TestCancelResponse:
    """接口告诉前端哪些商品的进价恢复了、哪些没有记录要人工核对"""

    def _post(self, client, auth_headers, order):
        res = client.post(f"/api/v1/purchase/orders/{order.id}/cancel", headers=auth_headers)
        assert res.status_code == 200
        return res.json()["data"]

    def test_lists_restored_products(self, client, auth_headers, shop):
        assert self._post(client, auth_headers, _buy(shop, 120)) == {
            "price_restored": ["冰箱"], "price_unknown": []}

    def test_unchanged_price_is_not_listed(self, client, auth_headers, shop):
        assert self._post(client, auth_headers, _buy(shop, 100)) == {
            "price_restored": [], "price_unknown": []}

    def test_order_from_before_upgrade_keeps_price_and_asks_to_check(self, client, auth_headers, shop):
        db = shop[0]
        order = _buy(shop, 120)
        order.items[0].previous_purchase_price = None
        db.commit()
        assert self._post(client, auth_headers, order) == {
            "price_restored": [], "price_unknown": ["冰箱"]}
        assert _price(shop) == 120
