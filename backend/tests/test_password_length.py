"""bcrypt 只处理前 72 字节：超长密码要拒绝，不能悄悄截断"""
import pytest

from app.services.auth import get_password_hash, verify_password

URL = "/api/v1/auth/change-password"


def _change(client, auth_headers, new_password):
    return client.post(URL, json={"old_password": "testpass123", "new_password": new_password}, headers=auth_headers)


@pytest.mark.parametrize("password", ["密" * 25, "a" * 73, "a" * 71 + "密"])
def test_too_long_password_is_rejected(client, test_db, test_user, auth_headers, password):
    resp = _change(client, auth_headers, password)
    assert resp.status_code == 400
    assert "太长" in resp.json()["detail"]
    test_db.refresh(test_user)
    assert verify_password("testpass123", test_user.hashed_password)


@pytest.mark.parametrize("password", ["密" * 24, "a" * 72])
def test_longest_allowed_password_works(client, auth_headers, password):
    assert _change(client, auth_headers, password).status_code == 200
    resp = client.post("/api/v1/auth/login", data={"username": "testuser", "password": password})
    assert resp.status_code == 200


def test_hashing_never_truncates_silently():
    with pytest.raises(ValueError, match="太长"):
        get_password_hash("密" * 25)
