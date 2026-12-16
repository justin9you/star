"""回归测试：销售报表导出覆盖整个日期范围；非法报表类型与日期范围报 400"""
import io
from datetime import datetime
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from app.models.brand import Brand
from app.models.category import Category
from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.services import inventory as inventory_service
from app.services import report as report_service
from app.services import sales as sales_service

API = "/api/v1/report/export"


@pytest.fixture
def orders_on_two_days(test_db):
    """3 月 1 日一单 150，3 月 3 日一单 300；3 月 2 日无单"""
    brand, cat, wh = Brand(name="B", code="B1"), Category(name="C", code="C1"), Warehouse(name="主仓", type="主仓")
    customer = Customer(name="客户", phone="13800000000")
    test_db.add_all([brand, cat, wh, customer])
    test_db.commit()
    product = Product(name="P", brand_id=brand.id, category_id=cat.id,
                      purchase_price=Decimal("100"), sale_price=Decimal("150"), unit="台")
    test_db.add(product)
    test_db.commit()
    inventory_service.stock_in(test_db, product.id, wh.id, 10, reason="期初")

    for day, qty in ((1, 1), (3, 2)):
        order = sales_service.create_order(
            test_db, customer.id, [{"product_id": product.id, "quantity": qty, "unit_price": 150}])
        order.created_at = datetime(2026, 3, day, 10, 0)
    test_db.commit()
    return test_db


def _export(client, auth_headers, start, end, report_type="sales", fmt="xlsx"):
    return client.post(API, params={"report_type": report_type, "format": fmt},
                       json={"start_date": start, "end_date": end}, headers=auth_headers)


def _rows(resp):
    ws = load_workbook(io.BytesIO(resp.content)).active
    rows = list(ws.iter_rows(values_only=True))
    header = rows[0]
    return [dict(zip(header, r)) for r in rows[1:]]


class TestSalesExportRange:

    def test_exports_one_row_per_day_plus_total(self, client, auth_headers, orders_on_two_days):
        resp = _export(client, auth_headers, "2026-03-01", "2026-03-03")

        assert resp.status_code == 200
        rows = _rows(resp)
        assert [r["date"] for r in rows] == ["2026-03-01", "2026-03-02", "2026-03-03", "合计"]
        assert [Decimal(str(r["total_amount"])) for r in rows] == [
            Decimal("150"), Decimal("0"), Decimal("300"), Decimal("450")]
        assert [r["total_orders"] for r in rows] == [1, 0, 1, 2]
        assert [r["total_quantity"] for r in rows] == [1, 0, 2, 3]

    def test_single_day_export_unchanged(self, client, auth_headers, orders_on_two_days):
        rows = _rows(_export(client, auth_headers, "2026-03-03", "2026-03-03"))

        assert [r["date"] for r in rows] == ["2026-03-03"]
        assert Decimal(str(rows[0]["total_amount"])) == Decimal("300")

    def test_filename_covers_range(self, client, auth_headers, orders_on_two_days):
        resp = _export(client, auth_headers, "2026-03-01", "2026-03-03")

        assert "sales_2026-03-01_2026-03-03.xlsx" in resp.headers["content-disposition"]


class TestExportValidation:

    def test_unknown_report_type_rejected(self, client, auth_headers):
        resp = _export(client, auth_headers, "2026-03-01", "2026-03-01", report_type="nope")
        assert resp.status_code == 400

    def test_start_after_end_rejected(self, client, auth_headers):
        resp = _export(client, auth_headers, "2026-03-05", "2026-03-01")
        assert resp.status_code == 400

    def test_range_longer_than_a_year_rejected(self, client, auth_headers):
        resp = _export(client, auth_headers, "2024-01-01", "2026-03-01")
        assert resp.status_code == 400


@pytest.fixture
def stock_in_two_warehouses(test_db):
    """同一商品：主仓 10 台，分仓 4 台"""
    brand, cat = Brand(name="B", code="B1"), Category(name="C", code="C1")
    main, branch = Warehouse(name="主仓", type="主仓"), Warehouse(name="分仓", type="分仓")
    test_db.add_all([brand, cat, main, branch])
    test_db.commit()
    product = Product(name="P", brand_id=brand.id, category_id=cat.id,
                      purchase_price=Decimal("100"), sale_price=Decimal("150"), unit="台")
    test_db.add(product)
    test_db.commit()
    inventory_service.stock_in(test_db, product.id, main.id, 10, reason="期初")
    inventory_service.stock_in(test_db, product.id, branch.id, 4, reason="期初")
    return product, branch


class TestInventoryExport:

    def _export(self, client, auth_headers, **params):
        return client.post(API, params={"report_type": "inventory", **params},
                           json={"start_date": "2026-03-01", "end_date": "2026-03-01"}, headers=auth_headers)

    def test_exports_only_selected_warehouse(self, client, auth_headers, stock_in_two_warehouses):
        _, branch = stock_in_two_warehouses

        rows = _rows(self._export(client, auth_headers, warehouse_id=branch.id))

        assert [(r["warehouse_name"], r["quantity"]) for r in rows] == [("分仓", 4)]

    def test_exports_all_warehouses_by_default(self, client, auth_headers, stock_in_two_warehouses):
        rows = _rows(self._export(client, auth_headers))

        assert {r["warehouse_name"] for r in rows} == {"主仓", "分仓"}

    def test_report_is_not_truncated_at_1000_rows(self, test_db, stock_in_two_warehouses):
        product, _ = stock_in_two_warehouses
        test_db.add_all([Inventory(product_id=product.id, warehouse_id=1, quantity=1) for _ in range(1000)])
        test_db.commit()

        assert len(report_service.get_inventory_report(test_db)) == 1002
