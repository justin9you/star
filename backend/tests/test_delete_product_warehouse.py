"""回归测试：删除商品/仓库不再因残留的库存行或历史单据报 500"""
from decimal import Decimal

import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.services import inventory as inventory_service
from app.services import purchase as purchase_service
from app.services import sales as sales_service

API = "/api/v1/inventory"


@pytest.fixture
def base(test_db):
    brand, cat = Brand(name="B", code="B1"), Category(name="C", code="C1")
    wh = Warehouse(name="主仓", type="主仓")
    customer = Customer(name="客户", phone="13800000000")
    test_db.add_all([brand, cat, wh, customer])
    test_db.commit()

    def new_product(name):
        p = Product(name=name, brand_id=brand.id, category_id=cat.id,
                    purchase_price=Decimal("100"), sale_price=Decimal("150"), unit="台")
        test_db.add(p)
        test_db.commit()
        return p

    return test_db, wh, customer, new_product


def _delete_product(client, auth_headers, product_id):
    return client.delete(f"{API}/products/{product_id}", headers=auth_headers)


def _delete_warehouse(client, auth_headers, warehouse_id):
    return client.delete(f"{API}/warehouses/{warehouse_id}", headers=auth_headers)


class TestDeleteProduct:

    def test_sold_out_product_rejected_with_hint_not_500(self, client, auth_headers, base):
        db, wh, customer, new_product = base
        p = new_product("售罄商品")
        inventory_service.stock_in(db, p.id, wh.id, 1, reason="期初")
        sales_service.create_order(db, customer.id, [{"product_id": p.id, "quantity": 1, "unit_price": 150}])

        resp = _delete_product(client, auth_headers, p.id)

        assert resp.status_code == 400, resp.json()
        assert "停用" in resp.json()["detail"]
        assert db.get(Product, p.id) is not None

    def test_product_with_only_gift_stock_rejected(self, client, auth_headers, base):
        db, wh, _, new_product = base
        p = new_product("只有搭送库存")
        inventory_service.stock_in(db, p.id, wh.id, 2, is_gift=True, reason="期初搭送")

        resp = _delete_product(client, auth_headers, p.id)

        assert resp.status_code == 400
        assert "库存" in resp.json()["detail"]

    def test_purchased_then_cancelled_product_rejected(self, client, auth_headers, base):
        db, wh, _, new_product = base
        p = new_product("进过货")
        order = purchase_service.create_purchase_order(db, wh.id, [{"product_id": p.id, "quantity": 1, "unit_price": 100}])
        purchase_service.cancel_purchase_order(db, order.id)

        resp = _delete_product(client, auth_headers, p.id)

        assert resp.status_code == 400
        assert "停用" in resp.json()["detail"]

    def test_unused_product_with_empty_inventory_row_is_deleted(self, client, auth_headers, base):
        db, wh, _, new_product = base
        p = new_product("误建商品")
        inventory_service.get_or_create_inventory(db, p.id, wh.id)

        resp = _delete_product(client, auth_headers, p.id)

        assert resp.status_code == 200, resp.json()
        db.expire_all()
        assert db.get(Product, p.id) is None
        assert db.query(Inventory).filter_by(product_id=p.id).count() == 0


class TestDeleteWarehouse:

    def test_warehouse_with_history_rejected_not_500(self, client, auth_headers, base):
        db, _, customer, new_product = base
        wh2 = Warehouse(name="二号仓", type="主仓")
        db.add(wh2)
        db.commit()
        p = new_product("P")
        inventory_service.stock_in(db, p.id, wh2.id, 1, reason="期初")
        sales_service.create_order(db, customer.id, [{"product_id": p.id, "quantity": 1, "unit_price": 150}])

        resp = _delete_warehouse(client, auth_headers, wh2.id)

        assert resp.status_code == 400, resp.json()
        assert db.get(Warehouse, wh2.id) is not None

    def test_warehouse_with_only_gift_stock_rejected(self, client, auth_headers, base):
        db, wh, _, new_product = base
        p = new_product("P")
        inventory_service.stock_in(db, p.id, wh.id, 1, is_gift=True, reason="期初搭送")

        resp = _delete_warehouse(client, auth_headers, wh.id)

        assert resp.status_code == 400
        assert "库存" in resp.json()["detail"]

    def test_unused_warehouse_with_empty_inventory_row_is_deleted(self, client, auth_headers, base):
        db, _, _, new_product = base
        wh2 = Warehouse(name="空仓", type="主仓")
        db.add(wh2)
        db.commit()
        p = new_product("P")
        inventory_service.get_or_create_inventory(db, p.id, wh2.id)

        resp = _delete_warehouse(client, auth_headers, wh2.id)

        assert resp.status_code == 200, resp.json()
        db.expire_all()
        assert db.get(Warehouse, wh2.id) is None
        assert db.query(Inventory).filter_by(warehouse_id=wh2.id).count() == 0
