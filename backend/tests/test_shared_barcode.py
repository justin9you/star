"""多个商品共用一个条形码：扫码要能看出来，录入时要提醒"""
from decimal import Decimal

import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.product import Product

API = "/api/v1/inventory/products"


@pytest.fixture
def add(test_db):
    brand, category = Brand(name="格力"), Category(name="空调")
    test_db.add_all([brand, category])
    test_db.commit()

    def _add(name, barcode, status=True):
        product = Product(name=name, barcode=barcode, brand_id=brand.id, category_id=category.id, status=status,
                          purchase_price=Decimal("100"), sale_price=Decimal("200"))
        test_db.add(product)
        test_db.commit()
        return product
    return _add


@pytest.fixture
def scan(client, auth_headers):
    return lambda code: client.get(f"{API}/scan/{code}", headers=auth_headers).json()["data"]


def test_scan_reports_how_many_products_on_sale_share_the_code(add, scan):
    add("单冷", "690001")
    assert scan("690001")["same_code_count"] == 1
    add("冷暖", "690001")
    add("老款", "690001", status=False)
    assert scan("690001")["same_code_count"] == 2


def test_scan_prefers_the_only_product_on_sale(add, scan):
    add("老款", "690001", status=False)
    add("新款", "690001")
    data = scan("690001")
    assert (data["name"], data["same_code_count"]) == ("新款", 1)


def test_scan_finds_disabled_product_when_none_is_on_sale(add, scan):
    add("老款", "690001", status=False)
    data = scan("690001")
    assert (data["is_active"], data["same_code_count"]) == (False, 1)


def test_saving_a_shared_barcode_succeeds_and_names_the_other_products(client, auth_headers, add, test_db):
    other = add("单冷", "690001")
    body = {"name": "冷暖", "brand_id": other.brand_id, "category_id": other.category_id,
            "purchase_price": 100, "sale_price": 200, "barcode": "690001"}
    created = client.post(API, json=body, headers=auth_headers).json()["data"]
    assert created["barcode_shared_with"] == ["单冷"]

    update = lambda **data: client.put(f"{API}/{created['id']}", json=data, headers=auth_headers).json()["data"]
    assert update(barcode="690002")["barcode_shared_with"] == []
    assert update(barcode="690001")["barcode_shared_with"] == ["单冷"]
    assert update(barcode="")["barcode_shared_with"] == []


def test_products_without_barcode_are_not_reported_as_shared(client, auth_headers, add):
    other = add("单冷", None)
    body = {"name": "冷暖", "brand_id": other.brand_id, "category_id": other.category_id,
            "purchase_price": 100, "sale_price": 200}
    assert client.post(API, json=body, headers=auth_headers).json()["data"]["barcode_shared_with"] == []
