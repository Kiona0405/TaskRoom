import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pod_hooks


@unittest.skipUnless(shutil.which("codex"), "Codex CLI required")
class TestInstallSkill(unittest.TestCase):
    def test_consent_and_repeat_install(self):
        with tempfile.TemporaryDirectory() as home, patch.dict(
            os.environ, HOME=home, CODEX_HOME=str(Path(home) / ".codex")
        ):
            config = Path(home) / ".codex"
            config.mkdir()
            unrelated = {"hooks": [{"type": "command", "command": "true"}]}
            (config / "hooks.json").write_text(json.dumps({"hooks": {"Stop": [unrelated]}}))
            for answer in ("", "n", "y", "yes"):
                result = subprocess.run(["make", "install-skill"], input=answer + "\n",
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                for event in pod_hooks.EVENTS:
                    self.assertIn(event, result.stdout)
                self.assertIn("codex_hook.py", result.stdout)
                with pod_hooks.codex_api() as call:
                    listing = call("hooks/list", {"cwds": [home]})["data"][0]["hooks"]
                user = [h for h in listing if h["source"] == "user"]
                self.assertEqual(len(user), 6)
                for hook in user:
                    approved = answer in ("y", "yes") and hook["command"] != "true"
                    self.assertEqual(hook["trustStatus"], "trusted" if approved else "untrusted")
                    if approved:
                        self.assertTrue(hook["enabled"])
