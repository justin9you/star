"""回归测试：商品二维码录入与清空、类型的父级清除、旧货仓不可用时的提示"""
import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.services import inventory as inventory_service

API = "/api/v1/inventory"


@pytest.fixture
def shop(test_db):
    brand, cat = Brand(name="B", code="B1"), Category(name="C", code="C1")
    test_db.add_all([brand, cat])
    test_db.commit()
    return {"brand_id": brand.id, "category_id": cat.id}


def _create(client, auth_headers, shop, **extra):
    return client.post(f"{API}/products", headers=auth_headers, json={
        "name": "P", "purchase_price": 100, "sale_price": 150, **shop, **extra})


def _update(client, auth_headers, product_id, **data):
    return client.put(f"{API}/products/{product_id}", headers=auth_headers, json=data)


class TestProductQrCode:

    def test_create_keeps_entered_qr_code(self, client, auth_headers, shop):
        resp = _create(client, auth_headers, shop, qr_code=" SN-001 ")

        assert resp.json()["data"]["qr_code"] == "SN-001"

    @pytest.mark.parametrize("blank", [None, "", "  "])
    def test_create_generates_qr_code_when_blank(self, client, auth_headers, shop, blank):
        data = _create(client, auth_headers, shop, qr_code=blank).json()["data"]

        assert data["qr_code"] == f"P{data['id']:06d}"

    def test_create_with_used_qr_code_is_rejected_without_leftover(self, client, auth_headers, shop, test_db):
        _create(client, auth_headers, shop, qr_code="SN-001")

        resp = _create(client, auth_headers, shop, qr_code="SN-001")

        assert resp.status_code == 400
        assert "二维码" in resp.json()["detail"]
        assert test_db.query(Product).count() == 1

    def test_generated_code_already_used_is_explained(self, client, auth_headers, shop, test_db):
        first = _create(client, auth_headers, shop).json()["data"]["id"]
        _update(client, auth_headers, first, qr_code=f"P{first + 1:06d}")

        resp = _create(client, auth_headers, shop)

        assert resp.status_code == 400
        assert test_db.query(Product).count() == 1

    def test_clearing_qr_code_on_two_products_restores_their_own_codes(self, client, auth_headers, shop, test_db):
        ids = [_create(client, auth_headers, shop, qr_code=f"SN-{i}").json()["data"]["id"] for i in range(2)]

        for product_id in ids:
            assert _update(client, auth_headers, product_id, qr_code="").status_code == 200

        test_db.expire_all()
        assert [test_db.get(Product, i).qr_code for i in ids] == [f"P{i:06d}" for i in ids]

    def test_update_to_used_qr_code_is_rejected(self, client, auth_headers, shop):
        _create(client, auth_headers, shop, qr_code="SN-001")
        second = _create(client, auth_headers, shop).json()["data"]["id"]

        resp = _update(client, auth_headers, second, qr_code="SN-001")

        assert resp.status_code == 400
        assert "二维码" in resp.json()["detail"]

    def test_update_without_qr_code_leaves_it_alone(self, client, auth_headers, shop, test_db):
        product_id = _create(client, auth_headers, shop, qr_code="SN-001").json()["data"]["id"]

        _update(client, auth_headers, product_id, status=False)

        test_db.expire_all()
        assert test_db.get(Product, product_id).qr_code == "SN-001"

    def test_cleared_barcode_is_stored_as_null(self, client, auth_headers, shop, test_db):
        product_id = _create(client, auth_headers, shop, barcode="690001").json()["data"]["id"]

        assert _update(client, auth_headers, product_id, barcode="").status_code == 200

        test_db.expire_all()
        assert test_db.get(Product, product_id).barcode is None


class TestCategoryParent:

    @pytest.fixture
    def family(self, test_db):
        """大家电 > 冰箱 > 双门"""
        top = Category(name="大家电", code="T")
        test_db.add(top)
        test_db.flush()
        mid = Category(name="冰箱", code="M", parent_id=top.id)
        test_db.add(mid)
        test_db.flush()
        leaf = Category(name="双门", code="L", parent_id=mid.id)
        test_db.add(leaf)
        test_db.commit()
        return top.id, mid.id, leaf.id

    def _put(self, client, auth_headers, category_id, **data):
        return client.put(f"{API}/categories/{category_id}", headers=auth_headers, json=data)

    def _parent(self, db, category_id):
        db.expire_all()
        return db.get(Category, category_id).parent_id

    def test_null_parent_makes_it_top_level(self, client, auth_headers, family, test_db):
        assert self._put(client, auth_headers, family[1], parent_id=None).status_code == 200
        assert self._parent(test_db, family[1]) is None

    def test_omitted_parent_is_unchanged(self, client, auth_headers, family, test_db):
        assert self._put(client, auth_headers, family[1], sort=5).status_code == 200
        assert self._parent(test_db, family[1]) == family[0]

    @pytest.mark.parametrize("new_parent", [0, 1, 2])
    def test_cannot_move_under_itself_or_its_children(self, client, auth_headers, family, test_db, new_parent):
        resp = self._put(client, auth_headers, family[0], parent_id=family[new_parent])

        assert resp.status_code == 400
        assert self._parent(test_db, family[0]) is None

    def test_missing_parent_is_rejected(self, client, auth_headers, family, test_db):
        assert self._put(client, auth_headers, family[2], parent_id=9999).status_code == 400
        assert self._parent(test_db, family[2]) == family[1]


class TestOldWarehouseUnavailable:

    def test_disabled_old_warehouse_says_how_to_fix(self, test_db):
        test_db.add(Warehouse(name="旧货专用仓", type="旧货专用仓", status=False))
        test_db.commit()

        with pytest.raises(ValueError, match="已禁用.*启用"):
            inventory_service.get_or_create_old_warehouse(test_db)

    def test_name_used_by_another_type_says_how_to_fix(self, test_db):
        test_db.add(Warehouse(name="旧货专用仓", type="主仓"))
        test_db.commit()

        with pytest.raises(ValueError, match="类型"):
            inventory_service.get_or_create_old_warehouse(test_db)
