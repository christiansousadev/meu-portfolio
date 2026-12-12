"""Build and exercise an isolated Docker stack with synthetic content and credentials."""
import base64
import http.cookiejar
import json
import os
import secrets
import socket
import subprocess
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def sample_pdf():
    stream = b"% sample content\n" * 70000
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] /Contents 4 0 R >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"endstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(b"xref\n0 5\n0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010} 00000 n \n".encode())
    pdf.extend(f"trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(pdf)


class PortfolioSmoke(unittest.TestCase):
    @classmethod
    def compose(cls, *args, capture=False):
        result = subprocess.run(
            ["docker", "compose", "-p", cls.project, "-f", str(ROOT / "tests/compose.smoke.yml"), *args],
            cwd=ROOT, env=cls.env, capture_output=capture, text=True, check=True,
        )
        return result.stdout

    @classmethod
    def setUpClass(cls):
        cls.project = "portfolio-test-" + uuid.uuid4().hex[:12]
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        cls.env = {**os.environ, "SMOKE_SECRET": secrets.token_hex(32),
                   "SMOKE_PASSWORD": secrets.token_urlsafe(24), "SMOKE_PORT": str(port),
                   "SMOKE_ORIGIN": f"http://127.0.0.1:{port}"}
        cls.addClassCleanup(cls.compose, "down", "--volumes", "--rmi", "local")
        cls.compose("up", "--build", "--wait", "--wait-timeout", "120", "-d")
        published = cls.compose("port", "frontend", "80", capture=True).strip()
        if published != f"127.0.0.1:{port}":
            raise RuntimeError(f"Publicação da porta de teste inesperada: {published!r}")
        cls.base = "http://" + published

    def setUp(self):
        self.http = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def request(self, path, data=None, headers=None, status=200, method=None):
        body = None if data is None else json.dumps(data).encode()
        req = urllib.request.Request(self.base + path, data=body, method=method,
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            response = self.http.open(req, timeout=15)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            content = response.read()
            self.assertEqual(response.status, status, f"{path} returned {response.status}")
            return content, response.headers

    def login(self):
        self.request("/api/admin/login", {"username": "teste@example.invalid",
                                         "password": self.env["SMOKE_PASSWORD"]})

    def test_nginx_and_publication(self):
        for path in ("/", "/admin/"):
            _, headers = self.request(path)
            self.assertIn("text/html", headers["Content-Type"])
            self.assertTrue(headers["Content-Security-Policy"])
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.request("/api/health/ready")
        for asset in ("theme-init.js", "images/logo-64.webp"):
            expected = (ROOT / "frontend/public" / asset).read_bytes()
            self.assertEqual(self.request("/" + asset)[0], expected)
        self.request("/missing-resume.pdf", status=404)
        self.request("/api/admin/stats", status=401)
        self.login()
        fixture = (ROOT / "frontend/public/images/logo-64.webp").read_bytes()
        body, _ = self.request("/api/admin/upload-file", {
            "category": "badge", "filename": "teste.webp",
            "content_base64": base64.b64encode(fixture).decode(),
        })
        badge = json.loads(body)["url"]
        content, headers = self.request(badge)
        self.assertEqual(content, fixture)
        self.assertEqual(headers.get_content_type(), "image/webp")

        # An ordinary document larger than the former 1 MiB Nginx limit.
        pdf = sample_pdf()
        body, _ = self.request("/api/admin/upload-file", {
            "category": "resume", "filename": "curriculo-teste.pdf",
            "content_base64": base64.b64encode(pdf).decode(),
        })
        resume = json.loads(body)["url"]
        self.assertEqual(self.request(resume)[0], pdf)
        self.assertEqual(self.request(resume, method="HEAD")[1].get_content_type(), "application/pdf")
        partial, partial_headers = self.request(resume, headers={"Range": "bytes=0-7"}, status=206)
        self.assertEqual(partial, pdf[:8])
        self.assertEqual(partial_headers["Content-Range"], f"bytes 0-7/{len(pdf)}")
        raw, original = self.request("/api/admin/config?filename=portfolio.json")
        config = json.loads(raw)
        config["pt"]["cert"]["items"][0]["badge_url"] = badge
        for lang in ("pt", "en"):
            config[lang]["hero"]["resumeUrl"] = resume
        update = {"filename": "portfolio.json", "content": config}
        _, saved = self.request("/api/admin/config", update, {"If-Match": original["ETag"]})
        self.assertNotEqual(original["ETag"], saved["ETag"])
        self.request("/api/admin/config", update, {"If-Match": original["ETag"]}, status=412)
        live = json.loads(self.request("/api/portfolio")[0])
        for lang in ("pt", "en"):
            published_resume = live[lang]["hero"]["resumeUrl"]
            self.assertEqual(published_resume, resume)
            self.assertEqual(self.request(published_resume)[1].get_content_type(), "application/pdf")
        self.request("/api/admin/logout", {})
        self.request("/api/admin/stats", status=401)

    def test_chat_privacy_and_locale(self):
        self.login()
        for lang, message in (("pt", "Qual foi o seu projeto mais recente?"),
                              ("en", "What are your main projects?")):
            body, _ = self.request("/api/chat", {"message": message, "lang": lang})
            answer = json.loads(body)
            self.assertTrue(answer["reply"])
            self.assertNotEqual(answer["source"], "local_fallback")
        self.request("/api/chat", {"message": "Consulta fictícia teste@example.invalid", "lang": "pt"})
        body, _ = self.request("/api/admin/logs")
        self.assertNotIn(b"teste@example.invalid", body)
        for row in json.loads(body)["logs"]:
            self.assertFalse({"user_prompt", "ai_response", "client_ip"} & set(row))

    def test_browser(self):
        from playwright.sync_api import expect, sync_playwright

        with sync_playwright() as runner:
            browser = runner.chromium.launch()
            page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
            page.route("**/*", lambda route: route.continue_() if
                       urlsplit(route.request.url).netloc == urlsplit(self.base).netloc else route.abort())
            page.goto(self.base)
            expect(page.locator("h1")).to_be_visible()
            for family in ("Instrument Sans", "JetBrains Mono"):
                self.assertTrue(page.evaluate(
                    """async family => (await document.fonts.load('500 16px "' + family + '"')).length > 0""",
                    family,
                ))
            for width in (1440, 320, 390):
                page.set_viewport_size({"width": width, "height": 844})
                self.assertLessEqual(page.locator("html").evaluate("el => el.scrollWidth"), width)
            theme = page.locator("html").get_attribute("data-theme")
            expected_theme = "light" if theme == "dark" else "dark"
            page.get_by_role("button", name="Abrir menu").click()
            page.locator(".mobile-drawer").get_by_role("button", name="Ativar tema", exact=False).click()
            page.reload()
            expect(page.locator("html")).to_have_attribute("data-theme", expected_theme)
            page.get_by_role("button", name="Abrir menu").click()
            page.locator(".mobile-drawer .lang-toggle").click()
            expect(page.locator("html")).to_have_attribute("lang", "en")
            page.reload()
            page.get_by_role("button", name="Open menu").click()
            page.locator(".mobile-drawer .lang-toggle").click()
            expect(page.locator("html")).to_have_attribute("lang", "pt-BR")
            contact = page.locator(".hero-actions button")
            contact.click()
            dialog = page.get_by_role("dialog")
            expect(dialog).to_be_visible()
            self.assertTrue(dialog.evaluate("(el) => el.contains(document.activeElement)"))
            page.keyboard.press("Escape")
            expect(dialog).to_have_count(0)
            expect(contact).to_be_focused()
            history = page.locator("#experience button[aria-expanded]")
            self.assertEqual(page.locator(".exp-row").count(), 5)
            history.click()
            expect(page.locator(".exp-row")).to_have_count(15)
            history.click()
            expect(page.locator(".exp-row")).to_have_count(5)
            page.locator(".project-detail-btn").first.click()
            expect(dialog).to_be_visible()
            self.assertTrue(dialog.evaluate("(el) => el.contains(document.activeElement)"))
            page.keyboard.press("Escape")
            expect(dialog).to_have_count(0)
            page.goto(self.base + "/admin/")
            page.locator("#admin-username").fill("teste@example.invalid")
            page.locator("#admin-password").fill(self.env["SMOKE_PASSWORD"])
            page.get_by_role("button", name="Entrar no console").click()
            expect(page.get_by_text("Telemetria & Logs", exact=True).first).to_be_visible()
            from editor_browser import exercise_editor
            exercise_editor(page)
            browser.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
