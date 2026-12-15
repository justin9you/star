"""回归测试：日报金额按 Decimal 精确累加，不出现 0.30000000000000004"""
from datetime import date
from decimal import Decimal

import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.customer import Customer
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.services import inventory as inventory_service
from app.services import report as report_service
from app.services import sales as sales_service


@pytest.fixture
def two_orders(test_db):
    """两单：实付 0.10 / 0.20，国补 0.10 / 0.20，各全额收款"""
    brand, cat, wh = Brand(name="B", code="B1"), Category(name="C", code="C1"), Warehouse(name="主仓", type="主仓")
    customer = Customer(name="客户", phone="13800000000")
    test_db.add_all([brand, cat, wh, customer])
    test_db.commit()
    product = Product(name="P", brand_id=brand.id, category_id=cat.id,
                      purchase_price=Decimal("0.05"), sale_price=Decimal("1"), unit="个")
    test_db.add(product)
    test_db.commit()
    inventory_service.stock_in(test_db, product.id, wh.id, 10, reason="期初")

    for price, subsidy in (("0.20", "0.10"), ("0.40", "0.20")):
        order = sales_service.create_order(
            test_db, customer.id,
            [{"product_id": product.id, "quantity": 1, "unit_price": Decimal(price)}],
            subsidy_amount=Decimal(subsidy),
        )
        sales_service.add_payment(test_db, order.id, [{"payment_method": "现金", "amount": order.final_amount}])
    return test_db


def test_daily_sales_amounts_are_exact(two_orders):
    stats = report_service.get_daily_sales(two_orders, date.today())

    assert stats["total_orders"] == 2
    assert stats["total_amount"] == Decimal("0.30")
    assert stats["subsidy_amount"] == Decimal("0.30")
    assert stats["paid_amount"] == Decimal("0.30")
    for key in ("total_amount", "subsidy_amount", "paid_amount"):
        assert str(stats[key]) in ("0.30", "0.3"), f"{key} = {stats[key]}"


def test_daily_sales_api_returns_exact_amounts(client, auth_headers, two_orders):
    data = client.get("/api/v1/report/daily-sales", headers=auth_headers).json()["data"]

    for key in ("total_amount", "subsidy_amount", "paid_amount"):
        assert str(data[key]) in ("0.30", "0.3", "0.30000"), f"{key} = {data[key]}"
