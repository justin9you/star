"""回归测试：备份路径穿越、接口鉴权、同商品多行超卖、销售/付款数值校验"""
import io

import pytest

from app.config import settings
from app.models.inventory import Inventory
from app.models.sales_order import SalesOrder

API = "/api/v1"


# ==================== 备份路径穿越 ====================
@pytest.fixture
def backup_env(tmp_path, monkeypatch):
    """把备份目录和数据库路径指向临时目录，避免碰真实数据"""
    backup_dir = tmp_path / "backups"
    db_path = tmp_path / "data" / "app.db"
    db_path.parent.mkdir()
    db_path.write_bytes(b"ORIGINAL_DB")
    monkeypatch.setattr(settings, "BACKUP_DIR", str(backup_dir))
    monkeypatch.setattr(settings, "DATABASE_PATH", str(db_path))
    return tmp_path, backup_dir, db_path


class TestBackupPathTraversal:

    @pytest.mark.parametrize("filename", ["../evil.db", "..\\evil.db", "sub/evil.db", "evil.txt"])
    def test_upload_rejects_unsafe_filename(self, client, auth_headers, backup_env, filename):
        tmp_path, backup_dir, _ = backup_env
        resp = client.post(
            f"{API}/backup/upload",
            files={"file": (filename, io.BytesIO(b"payload"), "application/octet-stream")},
            headers=auth_headers,
        )
        assert resp.status_code == 400
        assert not (tmp_path / "evil.db").exists()
        assert not (tmp_path / "evil.txt").exists()

    def test_upload_accepts_plain_db_filename(self, client, auth_headers, backup_env):
        _, backup_dir, _ = backup_env
        resp = client.post(
            f"{API}/backup/upload",
            files={"file": ("ok.db", io.BytesIO(b"payload"), "application/octet-stream")},
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert (backup_dir / "ok.db").read_bytes() == b"payload"

    @pytest.mark.parametrize("filename", ["../escaped.db", "sub/escaped.db", "escaped.txt"])
    def test_create_rejects_unsafe_filename(self, client, auth_headers, backup_env, filename):
        tmp_path, _, _ = backup_env
        resp = client.post(f"{API}/backup/create", params={"filename": filename}, headers=auth_headers)
        assert resp.status_code == 400
        assert not (tmp_path / "escaped.db").exists()

    def test_create_rejects_absolute_path(self, client, auth_headers, backup_env):
        tmp_path, _, _ = backup_env
        target = tmp_path / "abs_escaped.db"
        resp = client.post(f"{API}/backup/create", params={"filename": str(target)}, headers=auth_headers)
        assert resp.status_code == 400
        assert not target.exists()

    def test_create_without_filename_still_works(self, client, auth_headers, backup_env):
        _, backup_dir, _ = backup_env
        resp = client.post(f"{API}/backup/create", headers=auth_headers)
        assert resp.status_code == 200
        assert len(list(backup_dir.glob("*.db"))) == 1

    def test_restore_rejects_file_outside_backup_dir(self, client, auth_headers, backup_env):
        tmp_path, _, db_path = backup_env
        (tmp_path / "outside.db").write_bytes(b"MALICIOUS")
        resp = client.post(f"{API}/backup/restore", params={"filename": "../outside.db"}, headers=auth_headers)
        assert resp.status_code == 400
        assert db_path.read_bytes() == b"ORIGINAL_DB"


# ==================== 接口鉴权 ====================
class TestAuthRequired:

    @pytest.mark.parametrize("method,path", [
        ("get", "/sales/customers"),
        ("get", "/sales/orders"),
        ("get", "/sales/orders/1"),
        ("get", "/sales/orders/1/payments"),
        ("get", "/purchase/orders"),
        ("get", "/inventory/products"),
        ("get", "/inventory/inventory"),
        ("get", "/inventory/warehouses"),
        ("get", "/report/profit"),
        ("get", "/report/daily-sales"),
        ("post", "/report/export"),
        ("get", "/backup/list"),
    ])
    def test_requires_token(self, client, test_user, method, path):
        resp = getattr(client, method)(f"{API}{path}")
        assert resp.status_code == 401

    def test_login_still_public(self, client, test_user):
        resp = client.post(f"{API}/auth/login", data={"username": "testuser", "password": "testpass123"})
        assert resp.status_code == 200

    def test_authenticated_get_works(self, client, auth_headers):
        assert client.get(f"{API}/sales/customers", headers=auth_headers).status_code == 200


# ==================== 销售：超卖与数值校验 ====================
@pytest.fixture
def sale_setup(client, auth_headers):
    """建一个库存 6 台的商品和一个客户"""
    brand_id = client.post(f"{API}/inventory/brands", json={"name": "校验品牌", "code": "VB01"},
                           headers=auth_headers).json()["data"]["id"]
    category_id = client.post(f"{API}/inventory/categories", json={"name": "校验类型", "code": "VC01"},
                              headers=auth_headers).json()["data"]["id"]
    product_id = client.post(f"{API}/inventory/products", json={
        "name": "校验商品", "brand_id": brand_id, "category_id": category_id,
        "purchase_price": 100.00, "sale_price": 150.00, "unit": "台",
    }, headers=auth_headers).json()["data"]["id"]
    client.post(f"{API}/inventory/inventory/stock-in", json={
        "product_id": product_id, "warehouse_id": 1, "quantity": 6,
    }, headers=auth_headers)
    customer_id = client.post(f"{API}/sales/customers", json={"name": "校验客户", "phone": "13800138099"},
                              headers=auth_headers).json()["data"]["id"]
    return {"product_id": product_id, "customer_id": customer_id}


def _stock(test_db, product_id):
    test_db.expire_all()
    rows = test_db.query(Inventory).filter(Inventory.product_id == product_id).all()
    return sum((r.quantity or 0) + (r.gift_quantity or 0) for r in rows)


def _order_count(test_db):
    test_db.expire_all()
    return test_db.query(SalesOrder).count()


class TestOversell:

    def test_same_product_split_across_lines_cannot_exceed_stock(self, client, auth_headers, test_db, sale_setup):
        pid = sale_setup["product_id"]
        resp = client.post(f"{API}/sales/orders", json={
            "customer_id": sale_setup["customer_id"],
            "items": [
                {"product_id": pid, "quantity": 5, "unit_price": 150},
                {"product_id": pid, "quantity": 5, "unit_price": 150},
            ],
        }, headers=auth_headers)
        assert resp.status_code == 400
        assert "库存不足" in resp.json()["detail"]
        assert _stock(test_db, pid) == 6
        assert _order_count(test_db) == 0

    def test_same_product_split_within_stock_succeeds(self, client, auth_headers, test_db, sale_setup):
        pid = sale_setup["product_id"]
        resp = client.post(f"{API}/sales/orders", json={
            "customer_id": sale_setup["customer_id"],
            "items": [
                {"product_id": pid, "quantity": 3, "unit_price": 150},
                {"product_id": pid, "quantity": 3, "unit_price": 140},
            ],
        }, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["data"]["final_amount"] == 870.0
        assert _stock(test_db, pid) == 0


class TestSalesValidation:

    @pytest.mark.parametrize("label,overrides", [
        ("负数量", {"items": [{"quantity": -1}]}),
        ("零数量", {"items": [{"quantity": 0}]}),
        ("负单价", {"items": [{"unit_price": -150}]}),
        ("正负抵消", {"items": [{"quantity": 1}, {"quantity": -1}]}),
        ("空明细", {"items": []}),
        ("负优惠", {"discount_amount": -500}),
        ("负国补", {"subsidy_amount": -500}),
        ("负回收价", {"old_appliances": [{"category": "冰箱", "recycle_price": -200}]}),
    ])
    def test_rejects_invalid_order(self, client, auth_headers, test_db, sale_setup, label, overrides):
        pid = sale_setup["product_id"]
        base_item = {"product_id": pid, "quantity": 1, "unit_price": 150}
        payload = {"customer_id": sale_setup["customer_id"], "items": [dict(base_item)]}
        for key, value in overrides.items():
            if key == "items":
                payload["items"] = [{**base_item, **v} for v in value]
            else:
                payload[key] = value

        resp = client.post(f"{API}/sales/orders", json=payload, headers=auth_headers)

        assert resp.status_code == 422, label
        assert _stock(test_db, pid) == 6
        assert _order_count(test_db) == 0

    def test_zero_unit_price_allowed_for_giveaway(self, client, auth_headers, sale_setup):
        resp = client.post(f"{API}/sales/orders", json={
            "customer_id": sale_setup["customer_id"],
            "items": [{"product_id": sale_setup["product_id"], "quantity": 1, "unit_price": 0}],
        }, headers=auth_headers)
        assert resp.status_code == 200

    @pytest.mark.parametrize("amounts", [[-100], [0], [200, -100]])
    def test_rejects_non_positive_payment(self, client, auth_headers, sale_setup, amounts):
        order_id = client.post(f"{API}/sales/orders", json={
            "customer_id": sale_setup["customer_id"],
            "items": [{"product_id": sale_setup["product_id"], "quantity": 2, "unit_price": 150}],
        }, headers=auth_headers).json()["data"]["id"]

        resp = client.post(f"{API}/sales/orders/{order_id}/payments",
                           json=[{"payment_method": "现金", "amount": a} for a in amounts],
                           headers=auth_headers)

        assert resp.status_code == 422
        payments = client.get(f"{API}/sales/orders/{order_id}/payments", headers=auth_headers).json()["data"]
        assert payments["payments"] == []


# ==================== 按文件名删除备份 ====================
class TestDeleteBackupByFilename:

    def test_deletes_exactly_the_named_file(self, client, auth_headers, backup_env):
        _, backup_dir, _ = backup_env
        backup_dir.mkdir(exist_ok=True)
        for name in ("a.db", "b.db", "c.db"):
            (backup_dir / name).write_bytes(name.encode())

        resp = client.delete(f"{API}/backup/b.db", headers=auth_headers)

        assert resp.status_code == 200
        assert sorted(p.name for p in backup_dir.glob("*.db")) == ["a.db", "c.db"]

    def test_missing_file_returns_404(self, client, auth_headers, backup_env):
        resp = client.delete(f"{API}/backup/not_exist.db", headers=auth_headers)
        assert resp.status_code == 404

    @pytest.mark.parametrize("filename", ["..%5Coutside.db", "outside.txt"])
    def test_rejects_unsafe_filename(self, client, auth_headers, backup_env, filename):
        tmp_path, _, _ = backup_env
        (tmp_path / "outside.db").write_bytes(b"keep")
        (tmp_path / "backups").mkdir(exist_ok=True)
        resp = client.delete(f"{API}/backup/{filename}", headers=auth_headers)
        assert resp.status_code == 400
        assert (tmp_path / "outside.db").exists()
