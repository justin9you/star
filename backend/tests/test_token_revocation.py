"""回归测试：修改密码后，之前签发的 token 立即失效"""
from app.services.auth import create_access_token

API = "/api/v1/auth"


def _login(client, password):
    resp = client.post(f"{API}/login", data={"username": "testuser", "password": password})
    assert resp.status_code == 200, resp.json()
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _change_password(client, headers, old, new):
    resp = client.post(f"{API}/change-password", json={"old_password": old, "new_password": new}, headers=headers)
    assert resp.status_code == 200, resp.json()


def test_old_tokens_rejected_after_password_change(client, test_user):
    session_a = _login(client, "testpass123")
    session_b = _login(client, "testpass123")  # 另一台设备上的登录

    _change_password(client, session_a, "testpass123", "newpass456")

    assert client.get(f"{API}/me", headers=session_a).status_code == 401
    assert client.get(f"{API}/me", headers=session_b).status_code == 401
    assert client.get("/api/v1/inventory/products", headers=session_b).status_code == 401


def test_new_login_works_after_password_change(client, test_user):
    _change_password(client, _login(client, "testpass123"), "testpass123", "newpass456")

    fresh = _login(client, "newpass456")

    assert client.get(f"{API}/me", headers=fresh).status_code == 200


def test_token_still_valid_when_password_unchanged(client, test_user):
    headers = _login(client, "testpass123")
    assert client.get(f"{API}/me", headers=headers).status_code == 200
    assert client.get(f"{API}/me", headers=headers).status_code == 200


def test_token_without_password_fingerprint_rejected(client, test_user):
    """只带用户名、不带密码指纹的 token（旧版本签发或伪造）不再被接受"""
    legacy = create_access_token({"sub": "testuser"})

    assert client.get(f"{API}/me", headers={"Authorization": f"Bearer {legacy}"}).status_code == 401
