import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from backend.main import create_app
from backend.settings import Settings


class HealthTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(
            _env_file=None,
            postgres_password="test@secret:/password",
            cors_origins=["http://localhost:5173"],
            model_weights_path="var/test-missing-model.pt",
        )
        self.client = self.enterContext(TestClient(create_app(self.settings)))

    def test_ready_database_does_not_imply_ready_model(self):
        with patch("backend.database.Engine.connect") as connect:
            connect.return_value.__enter__.return_value.scalar.return_value = 1
            response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "model_not_ready")
        self.assertEqual(response.json()["health"], {
            "status": "degraded", "database": "ready", "model": "not_ready",
        })
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_database_error_does_not_leak_connection_details(self):
        with patch("backend.database.Engine.connect", side_effect=OperationalError(
            "SELECT 1", None, Exception(self.settings.postgres_password.get_secret_value()),
        )):
            response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "storage_unavailable")
        self.assertEqual(response.json()["health"]["database"], "not_ready")
        self.assertNotIn(self.settings.postgres_password.get_secret_value(), response.text)

    def test_cors_allows_only_configured_origin(self):
        for origin, expected in (("http://localhost:5173", "http://localhost:5173"),
                                 ("https://localhost:5173", None)):
            with self.subTest(origin=origin):
                headers = {"Origin": origin, "Access-Control-Request-Method": "GET"}
                response = self.client.options("/api/health", headers=headers)
                self.assertEqual(response.status_code, 200 if expected else 400)
                self.assertEqual(response.headers.get("access-control-allow-origin"), expected)
                self.assertNotIn("access-control-allow-credentials", response.headers)

    def test_rejects_wildcard_origin_and_placeholder_password(self):
        with self.assertRaises(ValidationError):
            Settings(_env_file=None, postgres_password="test-secret", cors_origins=["*"])
        with self.assertRaises(ValidationError):
            Settings(_env_file=None, postgres_password="replace_with_local_password")
