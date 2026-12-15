"""回归测试：作废进货单按明细原路扣回库存（正常扣正常、搭送扣搭送）"""
from decimal import Decimal

import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.services import inventory as inventory_service
from app.services import purchase as purchase_service


@pytest.fixture
def setup(test_db):
    """商品 P，主仓期初：正常 10、搭送 3"""
    brand = Brand(name="B", code="B1")
    cat = Category(name="C", code="C1")
    wh = Warehouse(name="主仓", type="主仓")
    test_db.add_all([brand, cat, wh])
    test_db.commit()
    product = Product(name="P", brand_id=brand.id, category_id=cat.id,
                      purchase_price=Decimal("100"), sale_price=Decimal("150"), unit="台")
    test_db.add(product)
    test_db.commit()
    inventory_service.stock_in(test_db, product.id, wh.id, 10, reason="期初")
    inventory_service.stock_in(test_db, product.id, wh.id, 3, is_gift=True, reason="期初搭送")
    return test_db, product, wh


def _pools(db, product, wh):
    inv = db.query(Inventory).filter_by(product_id=product.id, warehouse_id=wh.id).one()
    db.refresh(inv)
    return inv.quantity, inv.gift_quantity


def _purchase(db, product, wh, normal=0, gift=0):
    items = []
    if normal:
        items.append({"product_id": product.id, "quantity": normal, "unit_price": 100, "is_gift": False})
    if gift:
        items.append({"product_id": product.id, "quantity": gift, "is_gift": True})
    return purchase_service.create_purchase_order(db, wh.id, items)


class TestCancelPurchaseRestoresPools:

    def test_cancel_normal_only_order_does_not_touch_gift_pool(self, setup):
        db, product, wh = setup
        order = _purchase(db, product, wh, normal=5)
        assert _pools(db, product, wh) == (15, 3)

        purchase_service.cancel_purchase_order(db, order.id)

        assert _pools(db, product, wh) == (10, 3)

    def test_cancel_mixed_order_restores_both_pools_exactly(self, setup):
        db, product, wh = setup
        order = _purchase(db, product, wh, normal=5, gift=2)
        assert _pools(db, product, wh) == (15, 5)

        purchase_service.cancel_purchase_order(db, order.id)

        assert _pools(db, product, wh) == (10, 3)

    def test_falls_back_to_other_pool_when_own_pool_short(self, setup):
        """搭送那 2 台已被销售消耗，但总库存够，作废仍应成功，差额从正常库存扣"""
        db, product, wh = setup
        order = _purchase(db, product, wh, normal=5, gift=2)
        # 模拟销售：先消耗搭送 5 台
        inventory_service.stock_out(db, product.id, wh.id, 5, reason="销售")
        assert _pools(db, product, wh) == (15, 0)

        purchase_service.cancel_purchase_order(db, order.id)

        assert _pools(db, product, wh) == (8, 0)

    def test_rejects_when_total_stock_insufficient_and_changes_nothing(self, setup):
        db, product, wh = setup
        order = _purchase(db, product, wh, normal=5, gift=2)
        inventory_service.stock_out(db, product.id, wh.id, 15, reason="销售")
        before = _pools(db, product, wh)
        assert sum(before) == 5  # 不够扣回 7 台

        with pytest.raises(ValueError, match="库存不足"):
            purchase_service.cancel_purchase_order(db, order.id)
        db.rollback()

        assert _pools(db, product, wh) == before
        assert purchase_service.get_purchase_order(db, order.id).status == "已入库"
