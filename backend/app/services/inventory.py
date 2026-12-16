from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.models.brand import Brand
from app.models.category import Category
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.models.inventory import Inventory
from app.services.log import log_operation
from app.utils.clock import local_now


# ==================== 品牌管理 ====================

def create_brand(db: Session, name: str, code: str, remark: Optional[str] = None, user_id: int = 1) -> Brand:
    existing = db.query(Brand).filter(Brand.name == name).first()
    if existing:
        raise ValueError(f"品牌名称已存在: {name}")
    existing_code = db.query(Brand).filter(Brand.code == code).first()
    if existing_code:
        raise ValueError(f"品牌编码已存在: {code}")

    brand = Brand(name=name, code=code, remark=remark)
    db.add(brand)
    db.commit()
    db.refresh(brand)

    log_operation(db, user_id, "创建品牌", f"创建品牌: {name}", after_data={"id": brand.id, "name": name, "code": code})
    return brand


def get_brands(db: Session, page: int = 1, page_size: int = 20, keyword: Optional[str] = None) -> tuple[list[Brand], int]:
    query = db.query(Brand)
    if keyword:
        query = query.filter(or_(Brand.name.contains(keyword), Brand.code.contains(keyword)))
    total = query.count()
    brands = query.order_by(Brand.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return brands, total


def get_brand(db: Session, brand_id: int) -> Optional[Brand]:
    return db.query(Brand).filter(Brand.id == brand_id).first()


def update_brand(db: Session, brand_id: int, name: Optional[str] = None, code: Optional[str] = None,
                 status: Optional[bool] = None, remark: Optional[str] = None, user_id: int = 1) -> Brand:
    brand = get_brand(db, brand_id)
    if not brand:
        raise ValueError("品牌不存在")

    before = {"name": brand.name, "code": brand.code, "status": brand.status, "remark": brand.remark}

    if name is not None:
        existing = db.query(Brand).filter(Brand.name == name, Brand.id != brand_id).first()
        if existing:
            raise ValueError(f"品牌名称已存在: {name}")
        brand.name = name
    if code is not None:
        existing_code = db.query(Brand).filter(Brand.code == code, Brand.id != brand_id).first()
        if existing_code:
            raise ValueError(f"品牌编码已存在: {code}")
        brand.code = code
    if status is not None:
        brand.status = status
    if remark is not None:
        brand.remark = remark

    brand.updated_at = local_now()
    db.commit()
    db.refresh(brand)

    after = {"name": brand.name, "code": brand.code, "status": brand.status, "remark": brand.remark}
    log_operation(db, user_id, "更新品牌", f"更新品牌: {brand.name}", before_data=before, after_data=after)
    return brand


def delete_brand(db: Session, brand_id: int, user_id: int = 1) -> None:
    brand = get_brand(db, brand_id)
    if not brand:
        raise ValueError("品牌不存在")

    product_count = db.query(Product).filter(Product.brand_id == brand_id).count()
    if product_count > 0:
        raise ValueError(f"该品牌下有 {product_count} 个商品，无法删除")

    log_operation(db, user_id, "删除品牌", f"删除品牌: {brand.name}", before_data={"id": brand.id, "name": brand.name})
    db.delete(brand)
    db.commit()


# ==================== 电器类型管理 ====================

def create_category(db: Session, name: str, code: str, parent_id: Optional[int] = None,
                    sort: int = 0, user_id: int = 1) -> Category:
    existing = db.query(Category).filter(Category.code == code).first()
    if existing:
        raise ValueError(f"类型编码已存在: {code}")

    category = Category(name=name, code=code, parent_id=parent_id, sort=sort)
    db.add(category)
    db.commit()
    db.refresh(category)

    log_operation(db, user_id, "创建类型", f"创建类型: {name}", after_data={"id": category.id, "name": name, "code": code})
    return category


def get_categories(db: Session, page: int = 1, page_size: int = 100,
                   parent_id: Optional[int] = None) -> tuple[list[Category], int]:
    query = db.query(Category)
    if parent_id is not None:
        query = query.filter(Category.parent_id == parent_id)
    total = query.count()
    categories = query.order_by(Category.sort, Category.id).offset((page - 1) * page_size).limit(page_size).all()
    return categories, total


def get_category_tree(db: Session) -> list[dict]:
    categories = db.query(Category).filter(Category.status == True).order_by(Category.sort, Category.id).all()
    category_map = {}
    for cat in categories:
        category_map[cat.id] = {
            "id": cat.id, "name": cat.name, "code": cat.code,
            "parent_id": cat.parent_id, "sort": cat.sort, "children": []
        }
    tree = []
    for cat in categories:
        node = category_map[cat.id]
        if cat.parent_id and cat.parent_id in category_map:
            category_map[cat.parent_id]["children"].append(node)
        else:
            tree.append(node)
    return tree


def get_category(db: Session, category_id: int) -> Optional[Category]:
    return db.query(Category).filter(Category.id == category_id).first()


# 区分「没传父级」（不改）和「父级传了空」（改为顶级分类）
UNCHANGED = object()


def _check_category_parent(db: Session, category_id: int, parent_id: int) -> None:
    """父级必须存在，且不能是自己或自己的下级，否则会形成循环、从分类树里消失"""
    visited = set()
    current = parent_id
    while current is not None and current not in visited:
        if current == category_id:
            raise ValueError("父级类型不能是自己或自己的下级")
        visited.add(current)
        ancestor = get_category(db, current)
        if not ancestor:
            raise ValueError("父级类型不存在")
        current = ancestor.parent_id


def update_category(db: Session, category_id: int, name: Optional[str] = None, code: Optional[str] = None,
                    parent_id: Optional[int] = UNCHANGED, sort: Optional[int] = None,
                    status: Optional[bool] = None, user_id: int = 1) -> Category:
    category = get_category(db, category_id)
    if not category:
        raise ValueError("类型不存在")
    if parent_id is not UNCHANGED and parent_id is not None:
        _check_category_parent(db, category_id, parent_id)

    if name is not None:
        category.name = name
    if code is not None:
        existing = db.query(Category).filter(Category.code == code, Category.id != category_id).first()
        if existing:
            raise ValueError(f"类型编码已存在: {code}")
        category.code = code
    if parent_id is not UNCHANGED:
        category.parent_id = parent_id
    if sort is not None:
        category.sort = sort
    if status is not None:
        category.status = status

    category.updated_at = local_now()
    db.commit()
    db.refresh(category)

    log_operation(db, user_id, "更新类型", f"更新类型: {category.name}")
    return category


def delete_category(db: Session, category_id: int, user_id: int = 1) -> None:
    category = get_category(db, category_id)
    if not category:
        raise ValueError("类型不存在")

    children = db.query(Category).filter(Category.parent_id == category_id).count()
    if children > 0:
        raise ValueError("该类型下有子类型，无法删除")

    product_count = db.query(Product).filter(Product.category_id == category_id).count()
    if product_count > 0:
        raise ValueError(f"该类型下有 {product_count} 个商品，无法删除")

    log_operation(db, user_id, "删除类型", f"删除类型: {category.name}")
    db.delete(category)
    db.commit()


# ==================== 仓库管理 ====================

def create_warehouse(db: Session, name: str, type: str = "主仓", address: Optional[str] = None,
                     manager: Optional[str] = None, phone: Optional[str] = None, user_id: int = 1,
                     commit: bool = True) -> Warehouse:
    """创建仓库；commit=False 时不提交事务，供开单等编排函数在同一事务内统一提交"""
    existing = db.query(Warehouse).filter(Warehouse.name == name).first()
    if existing:
        raise ValueError(f"仓库名称已存在: {name}")

    warehouse = Warehouse(name=name, type=type, address=address, manager=manager, phone=phone)
    db.add(warehouse)
    if commit:
        db.commit()
        db.refresh(warehouse)
    else:
        db.flush()

    log_operation(db, user_id, "创建仓库", f"创建仓库: {name}",
                  after_data={"id": warehouse.id, "name": name, "type": type}, commit=commit)
    return warehouse


def get_warehouses(db: Session, page: int = 1, page_size: int = 20,
                   warehouse_type: Optional[str] = None) -> tuple[list[Warehouse], int]:
    query = db.query(Warehouse)
    if warehouse_type:
        query = query.filter(Warehouse.type == warehouse_type)
    total = query.count()
    warehouses = query.order_by(Warehouse.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return warehouses, total


def get_warehouse(db: Session, warehouse_id: int) -> Optional[Warehouse]:
    return db.query(Warehouse).filter(Warehouse.id == warehouse_id).first()


OLD_WAREHOUSE_TYPE = "旧货专用仓"


def get_or_create_old_warehouse(db: Session, user_id: int = 1) -> Warehouse:
    """取旧货专用仓，没有则新建；只 flush 不提交，由调用方统一提交"""
    warehouse = db.query(Warehouse).filter(Warehouse.type == OLD_WAREHOUSE_TYPE, Warehouse.status == True).first()
    if warehouse:
        return warehouse

    same_name = db.query(Warehouse).filter(Warehouse.name == OLD_WAREHOUSE_TYPE).first()
    if same_name and same_name.type == OLD_WAREHOUSE_TYPE:
        raise ValueError("「旧货专用仓」已禁用，请先在仓库管理中启用，再开以旧换新的单")
    if same_name:
        raise ValueError(f"仓库「旧货专用仓」的类型是「{same_name.type}」，请先在仓库管理中把类型改为旧货专用仓")
    return create_warehouse(db, OLD_WAREHOUSE_TYPE, type=OLD_WAREHOUSE_TYPE, user_id=user_id, commit=False)


def update_warehouse(db: Session, warehouse_id: int, name: Optional[str] = None, type: Optional[str] = None,
                     address: Optional[str] = None, manager: Optional[str] = None,
                     phone: Optional[str] = None, status: Optional[bool] = None, user_id: int = 1) -> Warehouse:
    warehouse = get_warehouse(db, warehouse_id)
    if not warehouse:
        raise ValueError("仓库不存在")

    if name is not None:
        existing = db.query(Warehouse).filter(Warehouse.name == name, Warehouse.id != warehouse_id).first()
        if existing:
            raise ValueError(f"仓库名称已存在: {name}")
        warehouse.name = name
    if type is not None:
        warehouse.type = type
    if address is not None:
        warehouse.address = address
    if manager is not None:
        warehouse.manager = manager
    if phone is not None:
        warehouse.phone = phone
    if status is not None:
        warehouse.status = status

    warehouse.updated_at = local_now()
    db.commit()
    db.refresh(warehouse)

    log_operation(db, user_id, "更新仓库", f"更新仓库: {warehouse.name}")
    return warehouse


def delete_warehouse(db: Session, warehouse_id: int, user_id: int = 1) -> None:
    warehouse = get_warehouse(db, warehouse_id)
    if not warehouse:
        raise ValueError("仓库不存在")

    if _has_stock(db, Inventory.warehouse_id == warehouse_id):
        raise ValueError("该仓库还有库存（含搭送库存），无法删除")
    if _warehouse_has_history(db, warehouse_id):
        raise ValueError("该仓库已有进货、出入库或旧电器记录，不能删除，请改为禁用")

    # 只剩数量为 0 的空库存行，随仓库一起删除，否则 ORM 会把其外键置空而违反非空约束
    for inv in list(warehouse.inventory_items):
        db.delete(inv)
    log_operation(db, user_id, "删除仓库", f"删除仓库: {warehouse.name}", commit=False)
    db.delete(warehouse)
    db.commit()


def _has_stock(db: Session, condition) -> bool:
    return db.query(Inventory).filter(
        condition, or_(Inventory.quantity > 0, Inventory.gift_quantity > 0)
    ).first() is not None


def _warehouse_has_history(db: Session, warehouse_id: int) -> bool:
    from app.models.old_appliance import OldAppliance
    from app.models.purchase_order import PurchaseOrder
    from app.models.stock_ledger import StockLedger

    return any(
        db.query(model.id).filter(model.warehouse_id == warehouse_id).first() is not None
        for model in (StockLedger, PurchaseOrder, OldAppliance)
    )


def _product_has_history(db: Session, product_id: int) -> bool:
    from app.models.purchase_order import PurchaseOrderItem
    from app.models.sales_order import SalesOrderItem
    from app.models.stock_ledger import StockLedger

    return any(
        db.query(model.id).filter(model.product_id == product_id).first() is not None
        for model in (SalesOrderItem, PurchaseOrderItem, StockLedger)
    )


# ==================== 商品管理 ====================

def _clean_code(code: Optional[str]) -> Optional[str]:
    """扫码枪录入的编码：去掉首尾空白，空内容视为没填"""
    return (code or "").strip() or None


def _resolve_qr_code(db: Session, product_id: int, qr_code: Optional[str]) -> str:
    """没填二维码时用商品编号生成；二维码全局唯一，被别的商品占用时说明是哪一个"""
    entered = _clean_code(qr_code)
    code = entered or f"P{product_id:06d}"
    owner = db.query(Product).filter(Product.qr_code == code, Product.id != product_id).first()
    if not owner:
        return code
    if entered:
        raise ValueError(f"二维码 {code} 已被商品「{owner.name}」使用")
    raise ValueError(f"自动生成的二维码 {code} 已被商品「{owner.name}」使用，请手动填写二维码")


def create_product(db: Session, name: str, brand_id: int, category_id: int,
                   purchase_price, sale_price, unit: str = "台",
                   spec: Optional[str] = None, remark: Optional[str] = None, user_id: int = 1,
                   barcode: Optional[str] = None, qr_code: Optional[str] = None) -> Product:
    brand = get_brand(db, brand_id)
    if not brand:
        raise ValueError("品牌不存在")
    category = get_category(db, category_id)
    if not category:
        raise ValueError("类型不存在")

    product = Product(
        name=name, brand_id=brand_id, category_id=category_id,
        spec=spec, purchase_price=purchase_price, sale_price=sale_price,
        unit=unit, remark=remark, barcode=_clean_code(barcode)
    )
    db.add(product)
    db.flush()  # 先取得编号，自动生成二维码时要用
    try:
        product.qr_code = _resolve_qr_code(db, product.id, qr_code)
    except ValueError:
        db.rollback()
        raise

    log_operation(db, user_id, "创建商品", f"创建商品: {name}",
                  after_data={"id": product.id, "name": name, "qr_code": product.qr_code}, commit=False)
    db.commit()
    db.refresh(product)
    return product


def get_products(db: Session, page: int = 1, page_size: int = 20,
                 brand_id: Optional[int] = None, category_id: Optional[int] = None,
                 keyword: Optional[str] = None, only_active: bool = False) -> tuple[list[Product], int]:
    query = db.query(Product)
    if brand_id:
        query = query.filter(Product.brand_id == brand_id)
    if category_id:
        query = query.filter(Product.category_id == category_id)
    if only_active:
        # 兼容老数据：status 为 NULL 视为上架
        query = query.filter(or_(Product.status == True, Product.status.is_(None)))
    if keyword:
        query = query.filter(or_(
            Product.name.contains(keyword),
            Product.qr_code.contains(keyword),
            Product.barcode.contains(keyword),
            Product.spec.contains(keyword)
        ))
    total = query.count()
    products = query.order_by(Product.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return products, total


def get_product(db: Session, product_id: int) -> Optional[Product]:
    return db.query(Product).filter(Product.id == product_id).first()


def get_product_by_qr(db: Session, qr_code: str) -> Optional[Product]:
    return db.query(Product).filter(Product.qr_code == qr_code).first()


def get_product_by_barcode(db: Session, barcode: str) -> Optional[Product]:
    return db.query(Product).filter(Product.barcode == barcode).first()


def get_barcode_sharers(db: Session, product: Product) -> list[str]:
    """和这个商品用同一条形码的其他商品名称，用于录入时提醒"""
    if not product.barcode:
        return []
    others = db.query(Product.name).filter(
        Product.barcode == product.barcode, Product.id != product.id
    ).order_by(Product.id).all()
    return [name for (name,) in others]


def is_product_active(product: Product) -> bool:
    """是否上架；老数据 status 为 NULL 视为上架，与 get_products(only_active=True) 口径一致"""
    return product.status is not False


def ensure_purchasable(product: Product) -> None:
    """已停用的商品不能进货；作废订单退回库存不受限制，所以不放在 stock_in 里检查"""
    if not is_product_active(product):
        raise ValueError(f"商品 {product.name} 已停用，不能进货；如需进货，请先在商品管理里上架")


def get_sellable_stock(db: Session, product_id: int) -> int:
    """可售库存：所有仓库的正常库存 + 搭送库存，扫码与开单共用同一口径"""
    records = db.query(Inventory).filter(Inventory.product_id == product_id).all()
    return sum((inv.quantity or 0) + (inv.gift_quantity or 0) for inv in records)


def get_product_by_code(db: Session, code: str) -> Optional[dict]:
    """根据二维码或条形码查询商品，返回商品信息和库存

    条形码允许重复（厂家同系列可能共用），优先返回在售的；
    same_code_count > 1 时前端不能直接加这一个，要让用户选。
    """
    matches = db.query(Product).filter(
        or_(Product.qr_code == code, Product.barcode == code)
    ).order_by(Product.id).all()
    if not matches:
        return None

    candidates = [p for p in matches if is_product_active(p)] or matches
    product = candidates[0]

    total_quantity = get_sellable_stock(db, product.id)

    brand = get_brand(db, product.brand_id)
    category = get_category(db, product.category_id)

    return {
        "id": product.id,
        "name": product.name,
        "brand_id": product.brand_id,
        "category_id": product.category_id,
        "brand_name": brand.name if brand else "未知",
        "category_name": category.name if category else "未知",
        "spec": product.spec,
        "purchase_price": float(product.purchase_price),
        "sale_price": float(product.sale_price),
        "unit": product.unit,
        "qr_code": product.qr_code,
        "barcode": product.barcode,
        "total_stock": total_quantity,
        "has_stock": total_quantity > 0,
        "is_active": is_product_active(product),
        "same_code_count": len(candidates)
    }


def update_product(db: Session, product_id: int, user_id: int = 1, **kwargs) -> Product:
    product = get_product(db, product_id)
    if not product:
        raise ValueError("商品不存在")

    if "brand_id" in kwargs and kwargs["brand_id"] is not None:
        if not get_brand(db, kwargs["brand_id"]):
            raise ValueError("品牌不存在")
    if "category_id" in kwargs and kwargs["category_id"] is not None:
        if not get_category(db, kwargs["category_id"]):
            raise ValueError("类型不存在")
    qr_code = kwargs.pop("qr_code", None)
    new_qr_code = product.qr_code if qr_code is None else _resolve_qr_code(db, product_id, qr_code)
    barcode = kwargs.pop("barcode", None)

    for key, value in kwargs.items():
        if value is not None and hasattr(product, key):
            setattr(product, key, value)
    product.qr_code = new_qr_code
    if barcode is not None:
        product.barcode = _clean_code(barcode)

    product.updated_at = local_now()
    db.commit()
    db.refresh(product)

    log_operation(db, user_id, "更新商品", f"更新商品: {product.name}")
    return product


def delete_product(db: Session, product_id: int, user_id: int = 1) -> None:
    product = get_product(db, product_id)
    if not product:
        raise ValueError("商品不存在")

    if _has_stock(db, Inventory.product_id == product_id):
        raise ValueError("该商品还有库存（含搭送库存），无法删除")
    if _product_has_history(db, product_id):
        raise ValueError("该商品已有销售或进货记录，不能删除，请改为停用")

    # 只剩数量为 0 的空库存行，随商品一起删除，否则 ORM 会把其外键置空而违反非空约束
    for inv in list(product.inventory_items):
        db.delete(inv)
    log_operation(db, user_id, "删除商品", f"删除商品: {product.name}", commit=False)
    db.delete(product)
    db.commit()


# ==================== 库存管理 ====================

def get_or_create_inventory(db: Session, product_id: int, warehouse_id: int,
                            min_quantity: int = 10, commit: bool = True) -> Inventory:
    inv = db.query(Inventory).filter(
        Inventory.product_id == product_id,
        Inventory.warehouse_id == warehouse_id
    ).first()

    if not inv:
        inv = Inventory(product_id=product_id, warehouse_id=warehouse_id, quantity=0, min_quantity=min_quantity)
        db.add(inv)
        if commit:
            db.commit()
            db.refresh(inv)
        else:
            db.flush()
    return inv


def stock_in(db: Session, product_id: int, warehouse_id: int, quantity: int,
             purchase_price=None, user_id: int = 1, is_gift: bool = False,
             reason: str = "采购入库", commit: bool = True) -> Inventory:
    """入库操作，支持搭送库存

    commit=False 时不提交事务，供 create_order/进货等编排函数在同一事务内统一
    提交，保证库存变更与订单写入的原子性。
    """
    if quantity <= 0:
        raise ValueError("入库数量必须大于0")

    product = get_product(db, product_id)
    if not product:
        raise ValueError("商品不存在")
    warehouse = get_warehouse(db, warehouse_id)
    if not warehouse:
        raise ValueError("仓库不存在")

    inv = get_or_create_inventory(db, product_id, warehouse_id, commit=commit)
    before_quantity = inv.quantity
    before_gift = inv.gift_quantity

    if is_gift:
        inv.gift_quantity = (inv.gift_quantity or 0) + quantity
    else:
        inv.quantity += quantity

    inv.updated_at = local_now()

    # 非搭送项更新商品进货价
    if purchase_price is not None and not is_gift:
        product.purchase_price = purchase_price

    log_operation(db, user_id, reason,
                  f"商品 {product.name} 入库 {quantity}{'(搭送)' if is_gift else ''} 到 {warehouse.name}",
                  before_data={"quantity": before_quantity, "gift_quantity": before_gift},
                  after_data={"quantity": inv.quantity, "gift_quantity": inv.gift_quantity, "warehouse": warehouse.name},
                  commit=False)
    if commit:
        db.commit()
        db.refresh(inv)
    return inv


def stock_out(db: Session, product_id: int, warehouse_id: int, quantity: int,
              user_id: int = 1, reason: str = "销售出库",
              commit: bool = True) -> Inventory:
    """销售出库：优先消耗搭送库存，再扣正常库存

    commit=False 时不提交事务，供编排函数在同一事务内统一提交，保证原子性。
    撤销进货入库请用 reverse_stock_in，它按入库时的库存池原路扣回。
    """
    if quantity <= 0:
        raise ValueError("出库数量必须大于0")

    inv = db.query(Inventory).filter(
        Inventory.product_id == product_id,
        Inventory.warehouse_id == warehouse_id
    ).first()

    if not inv:
        raise ValueError("库存记录不存在")

    before_quantity = inv.quantity
    before_gift = inv.gift_quantity

    total_available = inv.quantity + (inv.gift_quantity or 0)
    if total_available < quantity:
        raise ValueError(f"库存不足: 当前总库存 {total_available}，需要 {quantity}")

    consume_gift = min(inv.gift_quantity or 0, quantity)
    inv.gift_quantity = (inv.gift_quantity or 0) - consume_gift
    inv.quantity -= quantity - consume_gift

    inv.updated_at = local_now()
    if commit:
        db.commit()
        db.refresh(inv)
    else:
        db.flush()

    product = get_product(db, product_id)
    warehouse = get_warehouse(db, warehouse_id)
    log_operation(db, user_id, reason,
                  f"商品 {product.name if product else product_id} 从 {warehouse.name if warehouse else warehouse_id} 出库 {quantity}",
                  before_data={"quantity": before_quantity, "gift_quantity": before_gift},
                  after_data={"quantity": inv.quantity, "gift_quantity": inv.gift_quantity},
                  commit=commit)
    return inv


def reverse_stock_in(db: Session, product_id: int, warehouse_id: int, quantity: int,
                     is_gift: bool, user_id: int = 1, reason: str = "撤销入库",
                     commit: bool = True) -> Inventory:
    """撤销一笔入库（如作废进货单）：先扣回入库时所在的库存池，不够再从另一个池补

    正常入库扣正常库存，搭送入库扣搭送库存；若该池已被销售消耗，只要总库存够，
    差额从另一个池扣，避免总量足够却无法作废。
    """
    if quantity <= 0:
        raise ValueError("出库数量必须大于0")

    inv = db.query(Inventory).filter(
        Inventory.product_id == product_id,
        Inventory.warehouse_id == warehouse_id
    ).first()
    if not inv:
        raise ValueError("库存记录不存在")

    normal = inv.quantity or 0
    gift = inv.gift_quantity or 0
    if normal + gift < quantity:
        raise ValueError(f"库存不足: 当前总库存 {normal + gift}，需要扣回 {quantity}")

    own, other = (gift, normal) if is_gift else (normal, gift)
    from_own = min(own, quantity)
    own, other = own - from_own, other - (quantity - from_own)
    new_normal, new_gift = (other, own) if is_gift else (own, other)

    before = {"quantity": normal, "gift_quantity": gift}
    inv.quantity, inv.gift_quantity = new_normal, new_gift
    inv.updated_at = local_now()
    if commit:
        db.commit()
        db.refresh(inv)
    else:
        db.flush()

    product = get_product(db, product_id)
    warehouse = get_warehouse(db, warehouse_id)
    log_operation(db, user_id, reason,
                  f"商品 {product.name if product else product_id} 从 {warehouse.name if warehouse else warehouse_id} "
                  f"扣回{'搭送' if is_gift else ''}入库 {quantity}",
                  before_data=before,
                  after_data={"quantity": new_normal, "gift_quantity": new_gift},
                  commit=commit)
    return inv


def get_inventory_list(db: Session, page: int = 1, page_size: int = 20,
                       product_id: Optional[int] = None, warehouse_id: Optional[int] = None,
                       keyword: Optional[str] = None, low_stock_only: bool = False) -> tuple[list[dict], int]:
    """库存列表查询"""
    query = db.query(Inventory)

    if product_id:
        query = query.filter(Inventory.product_id == product_id)
    if warehouse_id:
        query = query.filter(Inventory.warehouse_id == warehouse_id)
    if keyword:
        query = query.join(Product).filter(or_(
            Product.name.contains(keyword),
            Product.qr_code.contains(keyword)
        ))
    if low_stock_only:
        query = query.filter(Inventory.quantity <= Inventory.min_quantity)

    total = query.count()
    items = query.order_by(Inventory.id.desc()).offset((page - 1) * page_size).limit(page_size).all()

    result = []
    for item in items:
        product = get_product(db, item.product_id)
        warehouse = get_warehouse(db, item.warehouse_id)

        # 获取品牌和类型信息
        brand_name = ""
        category_name = ""
        if product:
            brand = get_brand(db, product.brand_id)
            category = get_category(db, product.category_id)
            brand_name = brand.name if brand else ""
            category_name = category.name if category else ""

        result.append({
            "id": item.id,
            "product_id": item.product_id,
            "warehouse_id": item.warehouse_id,
            "quantity": item.quantity,
            "gift_quantity": item.gift_quantity,
            "min_quantity": item.min_quantity,
            "product_name": product.name if product else "未知",
            "brand_name": brand_name,
            "category_name": category_name,
            "warehouse_name": warehouse.name if warehouse else "未知",
            "is_low_stock": item.quantity <= item.min_quantity,
            "updated_at": item.updated_at.isoformat() if item.updated_at else None
        })

    return result, total


def get_low_stock_list(db: Session) -> list[dict]:
    """获取低库存预警列表"""
    items = db.query(Inventory).filter(Inventory.quantity <= Inventory.min_quantity).all()
    result = []
    for item in items:
        product = get_product(db, item.product_id)
        warehouse = get_warehouse(db, item.warehouse_id)
        result.append({
            "id": item.id,
            "product_id": item.product_id,
            "warehouse_id": item.warehouse_id,
            "quantity": item.quantity,
            "min_quantity": item.min_quantity,
            "product_name": product.name if product else "未知",
            "warehouse_name": warehouse.name if warehouse else "未知",
            "is_low_stock": True
        })
    return result