"""以旧换新：旧电器抵扣价从客户实付里扣"""
from datetime import date
from decimal import Decimal

import pytest

from app.models.brand import Brand
from app.models.category import Category
from app.models.customer import Customer
from app.models.inventory import Inventory
from app.models.old_appliance import OldAppliance
from app.models.product import Product
from app.models.sales_order import SalesOrder
from app.services import report as report_service

ORDERS = "/api/v1/sales/orders"


@pytest.fixture
def shop(test_db, test_user):
    """主仓有 5 台空调，进价 100、卖价 200"""
    brand, category = Brand(name="格力"), Category(name="空调")
    customer = Customer(name="张三", phone="13800000000")
    test_db.add_all([brand, category, customer])
    test_db.flush()
    product = Product(name="挂机", brand_id=brand.id, category_id=category.id,
                      purchase_price=Decimal("100"), sale_price=Decimal("200"))
    test_db.add(product)
    test_db.flush()
    test_db.add(Inventory(product_id=product.id, warehouse_id=1, quantity=5))
    test_db.commit()
    return {"customer_id": customer.id, "product_id": product.id}


@pytest.fixture
def create(client, auth_headers, shop):
    def _create(*old_prices, **amounts):
        return client.post(ORDERS, headers=auth_headers, json={
            "customer_id": shop["customer_id"],
            "items": [{"product_id": shop["product_id"], "quantity": 1, "unit_price": 200}],
            "old_appliances": [{"category": "旧冰箱", "recycle_price": p} for p in old_prices],
            **amounts,
        })
    return _create


@pytest.fixture
def detail(client, auth_headers):
    return lambda order_id, suffix="": client.get(
        f"{ORDERS}/{order_id}{suffix}", headers=auth_headers).json()["data"]


def test_trade_in_is_deducted_together_with_discount_and_subsidy(create, detail, client, auth_headers):
    resp = create(30, 20.5, discount_amount=10, subsidy_amount=40)
    assert resp.status_code == 200
    order_id = resp.json()["data"]["id"]
    expected = {"total_amount": 200, "discount_amount": 10, "subsidy_amount": 40,
                "trade_in_amount": 50.5, "final_amount": 99.5}

    listed = client.get(ORDERS, headers=auth_headers).json()["items"][0]
    for data in (detail(order_id), detail(order_id, "/print"), listed):
        assert {k: data[k] for k in expected} == expected


def test_receipt_data_includes_the_old_appliance_remark(client, auth_headers, shop, detail):
    order_id = client.post(ORDERS, headers=auth_headers, json={
        "customer_id": shop["customer_id"],
        "items": [{"product_id": shop["product_id"], "quantity": 1, "unit_price": 200}],
        "old_appliances": [{"category": "旧冰箱", "recycle_price": 30, "remark": "海尔 8成新"}],
    }).json()["data"]["id"]
    assert detail(order_id, "/print")["old_appliances"][0]["remark"] == "海尔 8成新"


def test_order_is_paid_after_collecting_the_deducted_amount(create, detail, client, auth_headers, test_db):
    order_id = create(50).json()["data"]["id"]
    pay = lambda amount: client.post(f"{ORDERS}/{order_id}/payments", headers=auth_headers,
                                     json=[{"payment_method": "现金", "amount": amount}])
    assert pay(200).status_code == 400
    test_db.rollback()  # 测试里各请求共用会话；正式运行时请求结束即丢弃未提交的内容
    assert pay(150).status_code == 200
    assert detail(order_id)["payment_status"] == "已付款"


def test_deductions_over_total_are_rejected_and_nothing_saved(create, test_db):
    resp = create(150, discount_amount=51)
    assert resp.status_code == 400
    assert "抵扣" in resp.json()["detail"]
    assert test_db.query(SalesOrder).count() == 0
    assert test_db.query(OldAppliance).count() == 0
    assert test_db.query(Inventory).one().quantity == 5


def test_fully_covered_order_needs_no_payment(create, detail):
    """收款金额必须大于 0，实付为 0 的单如果记成未付款就永远结不了"""
    data = detail(create(200).json()["data"]["id"])
    assert data["final_amount"] == 0
    assert data["payment_status"] == "已付款"


def test_trade_in_lowers_profit_like_a_discount_but_subsidy_does_not(create, test_db):
    """抵扣是让利，从毛利里减；国补会返给店里，仍算收入"""
    create(50, discount_amount=10, subsidy_amount=40)
    stats = report_service.get_profit_stats(test_db, date.today(), date.today())
    assert (stats["revenue"], stats["cost"], stats["gross_profit"]) == (140, 100, 40)


def test_orders_made_before_this_rule_keep_their_amounts(create, detail, test_db):
    order_id = create(50).json()["data"]["id"]
    order = test_db.get(SalesOrder, order_id)
    order.trade_in_amount, order.final_amount = None, Decimal("200")
    test_db.commit()

    data = detail(order_id)
    assert (data["trade_in_amount"], data["final_amount"]) == (0, 200)
    stats = report_service.get_profit_stats(test_db, date.today(), date.today())
    assert stats["revenue"] == 200
