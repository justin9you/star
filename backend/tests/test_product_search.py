"""回归测试：商品搜索支持名称、二维码、条形码、规格"""
from decimal import Decimal

import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.product import Product

API = "/api/v1/inventory/products"


@pytest.fixture
def products(test_db):
    """冰箱有条形码且已停用；空调没有条形码"""
    brand, cat = Brand(name="B", code="B1"), Category(name="C", code="C1")
    test_db.add_all([brand, cat])
    test_db.commit()
    common = dict(brand_id=brand.id, category_id=cat.id, unit="台",
                  purchase_price=Decimal("100"), sale_price=Decimal("150"))
    test_db.add_all([
        Product(name="冰箱", qr_code="P000101", barcode="6901234567892", spec="BCD-200", status=False, **common),
        Product(name="空调", qr_code="P000102", barcode=None, spec="KFR-35", status=True, **common),
    ])
    test_db.commit()


def _search(client, auth_headers, **params):
    resp = client.get(API, params=params, headers=auth_headers)
    assert resp.status_code == 200, resp.json()
    data = resp.json()
    assert data["total"] == len(data["items"])
    return {p["name"] for p in data["items"]}


@pytest.mark.parametrize("keyword,expected", [
    ("6901234567892", {"冰箱"}),   # 完整条形码
    ("4567892", {"冰箱"}),         # 条形码片段
    ("空调", {"空调"}),            # 名称
    ("P000102", {"空调"}),         # 二维码
    ("BCD-200", {"冰箱"}),         # 规格
    ("0000000000000", set()),      # 不存在的条形码
])
def test_search_by_keyword(client, auth_headers, products, keyword, expected):
    assert _search(client, auth_headers, keyword=keyword) == expected


def test_barcode_search_still_respects_only_active(client, auth_headers, products):
    assert _search(client, auth_headers, keyword="6901234567892", only_active=True) == set()
