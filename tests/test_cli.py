import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

ROOT = Path(__file__).resolve().parents[1]
TEXT = "Packing list\nCafé ☕\nTrain ticket"


class OllamaFixture(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(200)
        self.end_headers()
        proposal = {"action": "create_note", "text": TEXT}
        self.wfile.write(json.dumps({"done": True, "response": json.dumps(proposal)}).encode())

    def log_message(self, *args):
        pass


class CliTests(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), OllamaFixture)
        thread = Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def cli(self, cwd, args, answer="", **env):
        result = subprocess.run([sys.executable, "-m", "assistant", *args], cwd=cwd,
                                env={**os.environ, "PYTHONPATH": str(ROOT), "PYTHONUTF8": "1",
                                     "OLLAMA_PORT": str(self.server.server_port), **env},
                                encoding="utf-8", input=answer, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_preview_decline_and_save(self):
        with TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            (cwd / ".env").write_text("OLLAMA_PORT=0\n", encoding="utf-8")
            for args, answer in [([], ""), (["--save"], "n\n"), (["--save"], "y\n")]:
                out = self.cli(cwd, [*args, "write a note"], answer, PROVIDER="ollama")
                self.assertIn("Preview (ollama)", out)
                if answer != "y\n":
                    self.assertFalse((cwd / "notes").exists())
            saved, = (cwd / "notes").glob("*.txt")
            self.assertEqual(saved.read_text(encoding="utf-8"), TEXT)

    @unittest.skipUnless(os.name == "nt" and os.getenv("TEST_LIVE_NOTEPAD") == "1", "opt-in Windows GUI")
    def test_live_notepad(self):
        out = self.cli(ROOT, ["--desktop", "Open Notepad, write a packing list and save it."], PROVIDER="ollama")
        path = Path(out.split("Verified saved note: ")[1].strip())
        self.assertEqual(path.parent, ROOT / "notes")
        self.assertEqual(path.read_text(encoding="utf-8"), TEXT)
