"""重置登录密码的命令行工具：只改密码，不动其他数据"""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import reset_password as tool
from app.database import Base
from app.models.operation_log import OperationLog
from app.models.user import User
from app.models.warehouse import Warehouse
from app.services.auth import get_password_hash, verify_password

LOGIN = "/api/v1/auth/login"


def _login(client, password):
    return client.post(LOGIN, data={"username": "testuser", "password": password})


class TestResetPassword:

    def test_new_password_works_and_old_one_does_not(self, client, test_db, test_user):
        tool.reset_password(test_db, "testuser", "new-pass-1")
        assert _login(client, "new-pass-1").status_code == 200
        assert _login(client, "testpass123").status_code == 401

    def test_existing_logins_are_revoked(self, client, test_db, auth_headers):
        url = "/api/v1/inventory/brands"
        assert client.get(url, headers=auth_headers).status_code == 200
        tool.reset_password(test_db, "testuser", "new-pass-1")
        assert client.get(url, headers=auth_headers).status_code == 401

    def test_is_logged_without_the_password(self, test_db, test_user):
        tool.reset_password(test_db, "testuser", "new-pass-1")
        log = test_db.query(OperationLog).filter_by(operation_type="重置密码").one()
        assert log.user_id == test_user.id
        assert "new-pass-1" not in log.operation_detail

    def test_unknown_user_is_rejected(self, test_db, test_user):
        with pytest.raises(ValueError, match="testuser"):
            tool.reset_password(test_db, "nobody", "new-pass-1")

    @pytest.mark.parametrize("password", ["", "12345", "密" * 25])
    def test_bad_password_is_rejected(self, test_db, test_user, password):
        with pytest.raises(ValueError):
            tool.reset_password(test_db, "testuser", password)
        test_db.refresh(test_user)
        assert verify_password("testpass123", test_user.hashed_password)


class TestCommandLine:

    @pytest.fixture
    def shop_db(self, tmp_path, monkeypatch):
        path = tmp_path / "shop.db"
        engine = create_engine(f"sqlite:///{path}")
        Base.metadata.create_all(engine)
        session_factory = sessionmaker(bind=engine)
        with session_factory() as db:
            db.add_all([User(username="boss", hashed_password=get_password_hash("old-pass")), Warehouse(name="主仓", type="普通仓库")])
            db.commit()
        monkeypatch.setattr(tool, "DATABASE_PATH", path)
        monkeypatch.setattr(tool, "SessionLocal", session_factory)
        yield session_factory
        engine.dispose()

    @staticmethod
    def _type(monkeypatch, *answers):
        replies = iter(answers)
        monkeypatch.setattr(tool, "getpass", lambda prompt: next(replies))

    @staticmethod
    def _password_is(session_factory, password):
        with session_factory() as db:
            return verify_password(password, db.query(User).one().hashed_password)

    def test_resets_and_keeps_other_data(self, shop_db, monkeypatch):
        self._type(monkeypatch, "new-pass-1", "new-pass-1")
        assert tool.main(["boss"]) == 0
        assert self._password_is(shop_db, "new-pass-1")
        with shop_db() as db:
            assert db.query(Warehouse).one().name == "主仓"

    def test_mismatched_confirmation_changes_nothing(self, shop_db, monkeypatch):
        self._type(monkeypatch, "new-pass-1", "new-pass-2")
        assert tool.main(["boss"]) == 1
        assert self._password_is(shop_db, "old-pass")

    def test_missing_database_is_not_created(self, tmp_path, monkeypatch):
        path = tmp_path / "missing.db"
        monkeypatch.setattr(tool, "DATABASE_PATH", path)
        assert tool.main(["boss"]) == 1
        assert not path.exists()
