import asyncio
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from fastapi import HTTPException

from schemas.portfolio import AllowedConfigFile
from services import config_repo, llm, runtime_state, telemetry


class StorageChatTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.settings = SimpleNamespace(
            data_dir=self.root, template_dir=Path(__file__).resolve().parents[1] / "data",
            jwt_secret="unit-test-only", active_interpreter_default="json_only",
            gemini_api_key=None, gemini_model=None, ollama_url=None, ollama_model="llama3",
        )
        for module in (config_repo, llm, runtime_state, telemetry):
            self.enterContext(patch.object(module, "settings", self.settings))

    def test_legacy_migration_resumes_after_interrupted_cleanup_without_raw_data(self):
        now = datetime.now(timezone.utc)
        row = {"timestamp": now.isoformat(), "response_time_ms": 12, "source": "local_json",
               "user_prompt": "test@example.invalid", "ai_response": "unpublished text",
               "client_ip": "192.0.2.17", "trace_id": str(uuid4())}
        path = self.root / "chat_logs.jsonl"
        expired = dict(row, timestamp=(now - timedelta(days=95)).isoformat())
        path.write_text("\n".join([json.dumps(row), "corrupted", json.dumps(expired)]), encoding="utf-8")
        with patch.object(Path, "unlink", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                telemetry.initialize()
        self.assertTrue(path.exists())
        telemetry.initialize()
        telemetry.initialize()
        self.assertFalse(path.exists())
        self.assertEqual(telemetry.count_chats(), 1)
        saved = telemetry.recent_chats()
        self.assertEqual(saved[0]["trace_id"], row["trace_id"])
        self.assertEqual(set(saved[0]), {"timestamp", "source", "response_time_ms", "trace_id"})
        db_bytes = (self.root / "telemetry.sqlite3").read_bytes()
        for key in ("user_prompt", "ai_response", "client_ip"):
            self.assertNotIn(row[key].encode(), db_bytes)

    def test_purge_and_concurrent_writes_preserve_recent_records_and_totals(self):
        telemetry.initialize()
        with closing(sqlite3.connect(self.root / "telemetry.sqlite3")) as db, db:
            db.execute("INSERT INTO chats VALUES(NULL, '2000-01-01', 'expired', 'legacy', 60000)")
        with ThreadPoolExecutor(max_workers=5) as pool:
            events = [pool.submit(telemetry.record_chat, str(uuid4()), "local_json", 25) for _ in range(12)]
            purge = pool.submit(telemetry.purge)
            for done in events:
                done.result()
            self.assertEqual(purge.result()["chat_removed"], 1)
        telemetry.record_view(str(uuid4()), "/page/secret-name")
        stats = telemetry.dashboard_stats()
        self.assertEqual(stats["total_chats"], 12)
        self.assertEqual(stats["avg_response_ms"], 25)
        self.assertEqual(stats["p95_response_ms"], 25)
        self.assertEqual(stats["total_views"], 1)
        self.assertEqual(stats["recent_events"][0]["page_path"], "/other")

    def test_shared_sliding_quota(self):
        telemetry.initialize()
        with ThreadPoolExecutor(max_workers=5) as pool:
            allowed = list(pool.map(lambda _: telemetry.rate_limit("/login", "192.0.2.17", 3, 60), range(10)))
        self.assertEqual(allowed.count(True), 3)
        self.assertNotIn(b"192.0.2.17", (self.root / "telemetry.sqlite3").read_bytes())
        with patch.object(telemetry.time, "time", return_value=telemetry.time.time() + 61):
            self.assertTrue(telemetry.rate_limit("/login", "192.0.2.17", 3, 60))

    def test_revision_check_and_publish_are_atomic(self):
        file = AllowedConfigFile.PORTFOLIO
        content, revision = config_repo.read_versioned(file)
        def publish(label):
            next_content = json.loads(json.dumps(content))
            next_content["pt"]["hero"]["greeting"] = label
            try:
                _, new_revision = config_repo.write_config(file, next_content, "tester", revision)
                return new_revision
            except HTTPException as exc:
                self.assertEqual(exc.status_code, 412)
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(publish, ["first", "second"]))
        self.assertEqual(results.count(None), 1)
        self.assertIn(config_repo.read_versioned(file)[1], results)
        with self.assertRaises(HTTPException) as missing:
            config_repo.write_config(file, content, "tester", None)
        self.assertEqual(missing.exception.status_code, 428)

    def test_seed_readiness_and_missing_template(self):
        file = AllowedConfigFile.PORTFOLIO
        self.settings.template_dir = self.root
        with self.assertRaises(HTTPException) as missing:
            config_repo.read_config(file)
        self.assertEqual(missing.exception.status_code, 503)
        (self.root / file.value).write_text("{}", encoding="utf-8")
        with self.assertRaises(HTTPException) as invalid:
            config_repo.read_config(file)
        self.assertEqual(invalid.exception.status_code, 503)

    def test_read_and_publish_existing_portuguese_only_content(self):
        file = AllowedConfigFile.PORTFOLIO
        document, revision = config_repo.read_versioned(file)
        document.pop("en")
        _, new_revision = config_repo.write_config(file, document, "tester", revision)
        persisted, version = config_repo.read_versioned(file)
        self.assertNotIn("en", persisted)
        self.assertEqual(version, new_revision)

    def test_visible_suggestions_in_both_languages_use_published_facts(self):
        data = config_repo.read_config(AllowedConfigFile.PORTFOLIO)
        questions = {
            "pt": ["Quais são suas principais tecnologias?", "Fale sobre sua experiência com Governança e ITIL",
                   "Quais projetos você desenvolveu?", "Como entrar em contato com o Christian?"],
            "en": ["What are your main technologies?", "Tell me about your experience with governance and ITIL",
                   "Which projects have you built?", "How can I get in touch with Christian?"],
        }
        for lang, prompts in questions.items():
            technology, governance, projects, contact = (llm.local_answer(q, data, lang) for q in prompts)
            self.assertIn(data[lang]["skills"]["tags"][0], technology)
            self.assertIn("ITIL", governance)
            self.assertIn(data[lang]["proj"]["items"][-1]["name"], projects)
            self.assertIn(data["contact"]["linkedin"] + "\n", contact)
        self.assertIn("datas", llm.local_answer("Qual foi o seu projeto mais recente?", data, "pt"))
        data["en"]["proj"]["items"][0]["name"] = "A newly named project"
        self.assertIn("A newly named project", llm.local_answer("Which projects?", data, "en"))
        featured = data["en"]["proj"]["items"][0]
        targeted = llm.local_answer("Where is the GitHub link for A newly named project?", data, "en")
        self.assertIn(featured["link"], targeted.splitlines())
        self.assertNotIn(data["en"]["proj"]["items"][1]["name"], targeted)
        data.pop("en")
        answer = llm.local_answer("Which projects?", data, "en")
        self.assertIn("published in Portuguese", answer)
        self.assertIn(data["pt"]["proj"]["items"][0]["name"], answer)

    def test_disabled_and_failed_providers(self):
        self.assertEqual(runtime_state.available_providers(), ["json_only"])
        with self.assertRaises(ValueError):
            runtime_state.set_active_interpreter("gemini")
        self.settings.ollama_url = "http://model.invalid/api/generate"
        runtime_state.set_active_interpreter("ollama")
        self.assertEqual(runtime_state.get_active_interpreter(), "ollama")
        public = config_repo.read_config(AllowedConfigFile.PORTFOLIO)
        factual = config_repo.read_config(AllowedConfigFile.PORTFOLIO_DATA)
        mock_client = MagicMock()
        mock_client.__aenter__.return_value.post = AsyncMock(side_effect=TimeoutError())
        with patch.object(llm.httpx, "AsyncClient", return_value=mock_client):
            with self.assertRaises(llm.ProviderUnavailable):
                asyncio.run(llm.provider_answer("ollama", "More details", public, factual, "en"))

    def test_configured_gemini_uses_selected_model_and_public_context(self):
        from google.genai import Client

        self.settings.gemini_api_key = "fixture"
        self.settings.gemini_model = "fixture-model"
        public = config_repo.read_config(AllowedConfigFile.PORTFOLIO)
        factual = config_repo.read_config(AllowedConfigFile.PORTFOLIO_DATA)
        client = MagicMock(spec=Client)
        generate = AsyncMock(return_value=SimpleNamespace(text="An answer."))
        client.aio.__aenter__.return_value.models.generate_content = generate
        with patch("google.genai.Client", return_value=client):
            reply = asyncio.run(llm.provider_answer("gemini", "PostgreSQL", public, factual, "en"))
        self.assertEqual(reply, "An answer.")
        request = generate.await_args.kwargs
        self.assertEqual(request["model"], "fixture-model")
        self.assertIn("Answer in English", request["config"].system_instruction)
        self.assertIn("PostgreSQL", request["config"].system_instruction)
        client.close.assert_called_once()
