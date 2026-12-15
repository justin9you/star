"""回归测试：进货单日期筛选包含结束日当天、新建商品保存条形码"""
from datetime import datetime

import pytest

from app.models.purchase_order import PurchaseOrder

API = "/api/v1"


# ==================== 进货单日期筛选 ====================
@pytest.fixture
def purchase_orders(test_db):
    """三张进货单：前一天深夜、当天下午、后一天凌晨"""
    orders = [
        PurchaseOrder(order_no="PO-BEFORE", created_at=datetime(2026, 3, 9, 23, 59, 59)),
        PurchaseOrder(order_no="PO-ON-DAY", created_at=datetime(2026, 3, 10, 15, 30)),
        PurchaseOrder(order_no="PO-AFTER", created_at=datetime(2026, 3, 11, 0, 0, 0)),
    ]
    test_db.add_all(orders)
    test_db.commit()


def _order_nos(resp):
    assert resp.status_code == 200, resp.json()
    return {o["order_no"] for o in resp.json()["items"]}


class TestPurchaseDateFilter:

    def test_same_start_and_end_day_includes_orders_on_that_day(self, client, auth_headers, purchase_orders):
        resp = client.get(f"{API}/purchase/orders?start_date=2026-03-10&end_date=2026-03-10", headers=auth_headers)
        assert _order_nos(resp) == {"PO-ON-DAY"}

    def test_end_date_is_inclusive_whole_day(self, client, auth_headers, purchase_orders):
        resp = client.get(f"{API}/purchase/orders?start_date=2026-03-09&end_date=2026-03-10", headers=auth_headers)
        assert _order_nos(resp) == {"PO-BEFORE", "PO-ON-DAY"}

    def test_invalid_date_rejected(self, client, auth_headers, purchase_orders):
        resp = client.get(f"{API}/purchase/orders?start_date=not-a-date", headers=auth_headers)
        assert resp.status_code == 422


# ==================== 新建商品条形码 ====================
class TestProductBarcode:

    @pytest.fixture(autouse=True)
    def brand_category(self, client, auth_headers):
        self.brand_id = client.post(f"{API}/inventory/brands", json={"name": "条码品牌", "code": "BC01"},
                                    headers=auth_headers).json()["data"]["id"]
        self.category_id = client.post(f"{API}/inventory/categories", json={"name": "条码类型", "code": "BC01"},
                                       headers=auth_headers).json()["data"]["id"]

    def test_create_product_saves_barcode_and_can_scan(self, client, auth_headers):
        resp = client.post(f"{API}/inventory/products", json={
            "name": "带条码商品", "brand_id": self.brand_id, "category_id": self.category_id,
            "purchase_price": 100, "sale_price": 150, "barcode": "6901234567892",
        }, headers=auth_headers)
        assert resp.status_code == 200
        product_id = resp.json()["data"]["id"]

        detail = client.get(f"{API}/inventory/products/{product_id}", headers=auth_headers).json()["data"]
        assert detail["barcode"] == "6901234567892"

        scan = client.get(f"{API}/inventory/products/scan/6901234567892", headers=auth_headers)
        assert scan.status_code == 200
        assert scan.json()["data"]["id"] == product_id
