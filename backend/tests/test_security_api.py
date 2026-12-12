"""Regression tests for the normal administrative publication workflow."""
import base64
import io
import os
import secrets
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import bcrypt
from fastapi.testclient import TestClient
from PIL import Image

import main
from core import config, media, security, security_headers
from routers import admin
from services import config_repo, runtime_state, telemetry


class AdminWorkflowTests(unittest.TestCase):
    def setUp(self):
        data = self.enterContext(tempfile.TemporaryDirectory())
        self.password = secrets.token_urlsafe(12)
        self.settings = replace(
            config.settings, env="test", is_production=False, data_dir=Path(data),
            template_dir=Path(__file__).resolve().parents[1] / "data",
            admin_user="test-editor", admin_password_hash=bcrypt.hashpw(
                self.password.encode(), bcrypt.gensalt(rounds=4)).decode(),
            allowed_origins=["https://portfolio.invalid"], jwt_secret=secrets.token_hex(32),
            turnstile_secret_key=None, turnstile_site_key=None, gemini_api_key=None,
            ollama_url=None, active_interpreter_default="json_only",
        )
        for module in (main, media, security, admin, security_headers, config_repo, runtime_state, telemetry):
            self.enterContext(patch.object(module, "settings", self.settings))
        self.client = self.enterContext(TestClient(main.app, base_url="https://portfolio.invalid"))

    def login(self):
        self.assertEqual(self.client.post("/api/admin/login", json={
            "username": self.settings.admin_user, "password": self.password
        }).status_code, 200)

    def test_requires_complete_production_config(self):
        with patch.dict(os.environ, {"ENV": "production", "JWT_SECRET": secrets.token_hex(32),
                                     "ALLOWED_ORIGINS": "https://portfolio.invalid",
                                     "TURNSTILE_SITE_KEY": "", "TURNSTILE_SECRET_KEY": ""}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "TURNSTILE"):
                config._load_settings()

    def test_session_lifecycle_and_cookie(self):
        self.assertEqual(self.client.get("/api/admin/logs").status_code, 401)
        self.login()
        self.assertEqual(self.client.get("/api/admin/logs?limit=1&offset=0").json()["total"], 0)
        self.assertEqual(self.client.get("/api/admin/interpreter").json()["available"], ["json_only"])
        self.assertEqual(self.client.get("/api/health/ready").status_code, 200)
        self.assertEqual(self.client.post("/api/admin/logout").status_code, 200)
        self.assertEqual(self.client.get("/api/admin/stats").status_code, 401)
        with security._sessions() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 0)

    def test_production_login_requires_verified_site_and_marks_cookie_secure(self):
        production = replace(self.settings, is_production=True, turnstile_secret_key="fixture-secret",
                             turnstile_site_key="fixture-site")
        payload = {"username": self.settings.admin_user, "password": self.password}
        with patch.object(admin, "settings", production), patch.object(admin.httpx, "post") as siteverify:
            self.assertEqual(self.client.post("/api/admin/login", json=payload).status_code, 400)
            siteverify.assert_not_called()
            payload["turnstile_token"] = "fixture-response"
            siteverify.return_value.json.return_value = {"success": True, "hostname": "portfolio.invalid"}
            response = self.client.post("/api/admin/login", json=payload)
            self.assertEqual(response.status_code, 200)
            cookie = response.headers["set-cookie"]
            for flag in ("HttpOnly", "Secure", "Path=/api/admin", "SameSite=lax"):
                self.assertIn(flag, cookie)

    def test_staging_does_not_overwrite_previous_media_and_preserves_published_file(self):
        self.login()
        img = io.BytesIO()
        Image.new("RGB", (4, 4), "blue").save(img, format="PNG")
        payload = {"category": "badge", "filename": "badge.png",
                   "content_base64": base64.b64encode(img.getvalue()).decode()}
        first = self.client.post("/api/admin/upload-file", json=payload)
        self.assertEqual(first.status_code, 200, first.text)
        url = first.json()["url"]
        current = self.client.get("/api/admin/config?filename=portfolio.json")
        doc = current.json()
        doc["pt"]["cert"]["items"][0]["badge_url"] = url
        update = {"filename": "portfolio.json", "content": doc}
        self.assertEqual(self.client.post("/api/admin/config", json=update).status_code, 428)
        revision = current.headers["etag"]
        saved = self.client.post("/api/admin/config", headers={"If-Match": revision}, json=update)
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertNotEqual(revision, saved.headers["etag"])
        self.assertEqual(self.client.post("/api/admin/config", headers={"If-Match": revision}, json=update).status_code, 412)
        second = self.client.post("/api/admin/upload-file", json={**payload, "old_url": url})
        self.assertNotEqual(second.json()["url"], url)
        self.assertEqual(self.client.post("/api/admin/delete-file", json={"url": url}).status_code, 409)
        self.assertEqual(self.client.head(url).headers["content-type"], "image/png")
        self.assertEqual(self.client.get(url).content, img.getvalue())
        self.assertEqual(self.client.post("/api/admin/delete-file", json={"url": second.json()["url"]}).status_code, 200)
        self.assertEqual(self.client.head(second.json()["url"]).status_code, 404)

    def test_rejects_inconsistent_image_and_missing_published_reference(self):
        self.login()
        upload = self.client.post("/api/admin/upload-file", json={
            "category": "image", "filename": "badge.webp", "content_base64": "bm90LWEtcGljdHVyZQ==",
        })
        self.assertEqual(upload.status_code, 422)
        current = self.client.get("/api/admin/config?filename=portfolio.json")
        doc = current.json()
        doc["pt"]["hero"]["resumeUrl"] = "/api/uploads/resumes/missing.pdf"
        refused = self.client.post("/api/admin/config", headers={"If-Match": current.headers["etag"]},
                                   json={"filename": "portfolio.json", "content": doc})
        self.assertEqual(refused.status_code, 422)
        self.assertEqual(self.client.get("/api/admin/config?filename=portfolio.json").headers["etag"], current.headers["etag"])

    def test_static_svg_badges_round_trip_through_the_publishing_endpoints(self):
        from xml.etree import ElementTree
        self.login()
        badges = Path(__file__).resolve().parents[2] / "frontend/public/images/badges"
        for name in ("iso27001", "itil4", "python-fastapi", "scrum-agile"):
            sample = badges / f"{name}.svg"
            content = base64.b64encode(sample.read_bytes()).decode()
            sent = self.client.post("/api/admin/upload-file", json={
                "category": "badge", "filename": sample.name, "content_base64": content,
            })
            self.assertEqual(sent.status_code, 200, sent.text)
            response = self.client.get(sent.json()["url"])
            self.assertEqual(response.headers["content-type"], "image/svg+xml")
            self.assertIn("sandbox", response.headers["content-security-policy"])
            expected = ElementTree.parse(sample).getroot()
            actual = ElementTree.fromstring(response.content)
            self.assertEqual([(e.tag, e.attrib) for e in expected.iter()],
                             [(e.tag, e.attrib) for e in actual.iter()])

    def test_svg_profile_reports_unsupported_visual_features(self):
        from core.svg import static_svg
        with self.assertRaises(ValueError):
            static_svg(b'<svg xmlns="http://www.w3.org/2000/svg"><video /></svg>')
