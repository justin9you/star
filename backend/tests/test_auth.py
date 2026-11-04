"""Tests for authentication endpoints"""
import pytest


class TestAuthLogin:
    """登录接口测试"""

    def test_login_success(self, client, test_user):
        """正确密码登录成功"""
        response = client.post("/api/v1/auth/login", data={
            "username": "testuser",
            "password": "testpass123"
        })
        assert response.status_code == 200
        data = response.json()
        # 登录接口直接返回 Token 模型
        assert "access_token" in data
        assert data["token_type"] == "bearer"

    def test_login_wrong_password(self, client, test_user):
        """错误密码登录失败"""
        response = client.post("/api/v1/auth/login", data={
            "username": "testuser",
            "password": "wrongpassword"
        })
        assert response.status_code == 401

    def test_login_nonexistent_user(self, client):
        """不存在用户登录失败"""
        response = client.post("/api/v1/auth/login", data={
            "username": "nonexistent",
            "password": "anypassword"
        })
        assert response.status_code == 401


class TestAuthMe:
    """获取当前用户信息测试"""

    def test_me_authenticated(self, client, auth_headers):
        """已认证用户获取信息"""
        response = client.get("/api/v1/auth/me", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["username"] == "testuser"

    def test_me_unauthenticated(self, client):
        """未认证用户拒绝访问"""
        response = client.get("/api/v1/auth/me")
        assert response.status_code == 401


class TestChangePassword:
    """修改密码接口测试"""

    def test_change_password_success(self, client, test_user, auth_headers):
        """原密码正确、新密码合法时修改成功，旧密码失效、新密码可登录"""
        response = client.post(
            "/api/v1/auth/change-password",
            json={"old_password": "testpass123", "new_password": "newpass456"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.json()["success"] is True

        old_login = client.post("/api/v1/auth/login", data={
            "username": "testuser",
            "password": "testpass123"
        })
        assert old_login.status_code == 401

        new_login = client.post("/api/v1/auth/login", data={
            "username": "testuser",
            "password": "newpass456"
        })
        assert new_login.status_code == 200

    def test_change_password_wrong_old_password(self, client, test_user, auth_headers):
        """原密码错误时拒绝修改"""
        response = client.post(
            "/api/v1/auth/change-password",
            json={"old_password": "wrongpassword", "new_password": "newpass456"},
            headers=auth_headers,
        )
        assert response.status_code == 400
        assert "原密码不正确" in response.json()["detail"]

    def test_change_password_same_as_old(self, client, test_user, auth_headers):
        """新密码与原密码相同时拒绝修改"""
        response = client.post(
            "/api/v1/auth/change-password",
            json={"old_password": "testpass123", "new_password": "testpass123"},
            headers=auth_headers,
        )
        assert response.status_code == 400
        assert "不能与原密码相同" in response.json()["detail"]

    def test_change_password_new_password_too_short(self, client, test_user, auth_headers):
        """新密码短于 6 位时参数校验失败"""
        response = client.post(
            "/api/v1/auth/change-password",
            json={"old_password": "testpass123", "new_password": "123"},
            headers=auth_headers,
        )
        assert response.status_code == 422

    def test_change_password_unauthenticated(self, client, test_user):
        """未登录用户不能修改密码"""
        response = client.post(
            "/api/v1/auth/change-password",
            json={"old_password": "testpass123", "new_password": "newpass456"},
        )
        assert response.status_code == 401