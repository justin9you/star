"""Pytest configuration and fixtures"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models.user import User
from app.models.brand import Brand
from app.models.category import Category
from app.models.product import Product
from app.models.warehouse import Warehouse
from app.models.inventory import Inventory
from app.models.customer import Customer
from app.models.sales_order import SalesOrder, SalesOrderItem
from app.models.old_appliance import OldAppliance
from app.models.operation_log import OperationLog
from app.services.auth import get_password_hash


# 使用 StaticPool 确保所有连接使用同一个内存数据库
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function")
def test_db():
    """Create tables and return session"""
    # 创建所有表
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        # 清理所有表
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def client(test_db):
    """Create test client with overridden database"""
    def override_get_db():
        try:
            yield test_db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def test_user(test_db):
    """Create a test user"""
    user = User(
        username="testuser",
        hashed_password=get_password_hash("testpass123")
    )
    test_db.add(user)
    test_db.commit()
    test_db.refresh(user)

    # 创建默认仓库（ID=1）用于销售订单
    default_wh = Warehouse(id=1, name="默认仓库", type="普通仓库")
    test_db.add(default_wh)
    test_db.commit()

    return user


@pytest.fixture
def auth_token(client, test_user):
    """Get authentication token"""
    response = client.post("/api/v1/auth/login", data={
        "username": "testuser",
        "password": "testpass123"
    })
    return response.json()["access_token"]


@pytest.fixture
def auth_headers(auth_token):
    """Get authentication headers"""
    return {"Authorization": f"Bearer {auth_token}"}


# ==================== 备份相关夹具 ====================
@pytest.fixture
def backup_env(tmp_path, monkeypatch):
    """把备份目录和数据库路径指向临时目录，避免碰真实数据"""
    from app.config import settings

    backup_dir = tmp_path / "backups"
    db_path = tmp_path / "data" / "app.db"
    db_path.parent.mkdir()
    db_path.write_bytes(b"ORIGINAL_DB")
    monkeypatch.setattr(settings, "BACKUP_DIR", str(backup_dir))
    monkeypatch.setattr(settings, "DATABASE_PATH", str(db_path))
    return tmp_path, backup_dir, db_path


def make_sqlite_backup(path, tables=None, users=1):
    """生成一个 SQLite 备份文件：默认含核心表和 1 个用户"""
    import sqlite3

    if tables is None:
        tables = ["users", "products", "inventory", "warehouses", "sales_orders", "sales_order_items"]
    conn = sqlite3.connect(path)
    try:
        for t in tables:
            conn.execute(f"CREATE TABLE {t} (id INTEGER PRIMARY KEY)")
        if "users" in tables:
            conn.executemany("INSERT INTO users (id) VALUES (?)", [(i + 1,) for i in range(users)])
        conn.commit()
    finally:
        conn.close()
    return path


@pytest.fixture
def make_backup():
    """返回 make_sqlite_backup，测试模块不必 import conftest"""
    return make_sqlite_backup


@pytest.fixture
def valid_backup_bytes(tmp_path):
    return make_sqlite_backup(tmp_path / "valid_src.db").read_bytes()
