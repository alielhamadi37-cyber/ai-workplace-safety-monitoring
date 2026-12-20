import unittest

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


class AdminLoginTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.settings = get_settings()

    def login(self, username, password):
        return self.client.post("/auth/login", json={"username": username, "password": password})

    def test_login_with_admin_credentials_returns_token(self):
        response = self.login(self.settings.admin_username, self.settings.admin_password)
        self.assertEqual(response.status_code, 200)
        token = response.json()["access_token"]

        me = self.client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["username"], self.settings.admin_username)

    def test_wrong_password_is_rejected(self):
        response = self.login(self.settings.admin_username, "wrong-password")
        self.assertEqual(response.status_code, 401)

    def test_me_requires_a_valid_token(self):
        self.assertEqual(self.client.get("/auth/me").status_code, 401)
        bad = self.client.get("/auth/me", headers={"Authorization": "Bearer abc.def"})
        self.assertEqual(bad.status_code, 401)

    def test_tampered_token_is_rejected(self):
        token = self.login(self.settings.admin_username, self.settings.admin_password).json()["access_token"]
        payload, signature = token.split(".", 1)
        tampered = f"{payload}x.{signature}"
        response = self.client.get("/auth/me", headers={"Authorization": f"Bearer {tampered}"})
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
