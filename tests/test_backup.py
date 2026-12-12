import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from ops.backup import transfer


class BackupTest(unittest.TestCase):
    def test_restore_and_integrity(self):
        with tempfile.TemporaryDirectory() as workspace:
            base = Path(workspace)
            data, snapshot, restored = (base / name for name in ("data", "snapshot", "restored"))
            uploads = data / "uploads" / "resumes"
            uploads.mkdir(parents=True)
            (uploads / "resume.pdf").write_bytes(b"fixture")
            for name in ("portfolio.json", "portfolio_data.json", "runtime_state.json"):
                (data / name).write_text(json.dumps({"sample": name}), encoding="utf-8")
            (data / "portfolio.json").write_text(json.dumps({
                "pt": {"hero": {"resumeUrl": "/api/uploads/resumes/resume.pdf"}}
            }), encoding="utf-8")
            db = sqlite3.connect(data / "telemetry.sqlite3")
            db.executescript("CREATE TABLE views(n); INSERT INTO views VALUES(7);"
                             "CREATE TABLE requests(bucket BLOB); INSERT INTO requests VALUES(X'01');")
            db.close()
            (data / "sessions.sqlite3").write_bytes(b"private")
            transfer("create", data, snapshot)
            transfer("restore", snapshot, restored)
            self.assertEqual((restored / "uploads/resumes/resume.pdf").read_bytes(), b"fixture")
            self.assertFalse((restored / "sessions.sqlite3").exists())
            db = sqlite3.connect(restored / "telemetry.sqlite3")
            try:
                self.assertEqual(db.execute("SELECT n FROM views").fetchone(), (7,))
                self.assertEqual(db.execute("SELECT count(*) FROM requests").fetchone(), (0,))
            finally:
                db.close()
            (snapshot / "uploads/resumes/resume.pdf").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                transfer("restore", snapshot, base / "rejected")
            self.assertFalse((base / "rejected").exists())
            (uploads / "resume.pdf").unlink()
            with self.assertRaisesRegex(ValueError, "Anexo publicado ausente"):
                transfer("create", data, base / "incomplete")
