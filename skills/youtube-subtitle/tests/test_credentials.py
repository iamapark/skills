import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import credentials
import review_subtitles as review


def completed(returncode, stdout=""):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr="")


class LoadApiKeyTests(unittest.TestCase):
    def test_environment_wins_without_touching_keychain(self):
        with patch.dict(os.environ, {"TYPESAFE_API_KEY": " env-key \n"}), \
                patch.object(credentials, "keychain_api_key") as keychain:
            self.assertEqual(credentials.load_api_key(), ("env-key", "environment"))
        keychain.assert_not_called()

    def test_falls_back_to_keychain_when_environment_is_empty(self):
        with patch.dict(os.environ, {"TYPESAFE_API_KEY": "  "}), \
                patch.object(credentials, "keychain_api_key", return_value="kc-key"):
            self.assertEqual(credentials.load_api_key(), ("kc-key", "keychain"))

    def test_neither_source_returns_empty(self):
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(credentials, "keychain_api_key", return_value=""):
            self.assertEqual(credentials.load_api_key(), ("", None))


class KeychainLookupTests(unittest.TestCase):
    def setUp(self):
        which = patch.object(credentials.shutil, "which", return_value="/usr/bin/security")
        which.start()
        self.addCleanup(which.stop)

    def test_queries_the_documented_item_and_strips_newline(self):
        with patch.object(credentials.subprocess, "run", return_value=completed(0, "kc-key\n")) as run:
            self.assertEqual(credentials.keychain_api_key(), "kc-key")
        argv = run.call_args.args[0]
        self.assertEqual(argv, ["/usr/bin/security", "find-generic-password",
                                "-s", "typesafe.ai", "-a", "youtube-subtitle", "-w"])

    def test_missing_item_or_failure_means_no_key(self):
        cases = {"not found": completed(44), "timeout": subprocess.TimeoutExpired("security", 30),
                 "os error": OSError("boom")}
        for name, outcome in cases.items():
            with self.subTest(name), patch.object(credentials.subprocess, "run") as run:
                if isinstance(outcome, BaseException):
                    run.side_effect = outcome
                else:
                    run.return_value = outcome
                self.assertEqual(credentials.keychain_api_key(), "")

    def test_no_security_binary_skips_lookup(self):
        with patch.object(credentials.shutil, "which", return_value=None), \
                patch.object(credentials.subprocess, "run") as run:
            self.assertEqual(credentials.keychain_api_key(), "")
        run.assert_not_called()


class ReviewUsesKeychainTests(unittest.TestCase):
    def test_review_runs_with_keychain_key_when_environment_is_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            sent, tr = out / "s.sentences.json", out / "translations.json"
            sent.write_text(json.dumps([{"id": 1, "start": 0, "end": 3, "en": "Hello."}]), encoding="utf-8")
            tr.write_text(json.dumps({"1": "안녕하세요."}), encoding="utf-8")
            answer = {"type": "choice", "choice": "clear", "confidence": 0.95,
                      "probabilities": {"clear": 1.0, "issue": 0.0, "uncertain": 0.0}}
            value = {"model": "jev-test", "answers": {d: answer for d in review.DIMENSIONS},
                     "usage": {"input_tokens": 1, "output_tokens": 1}}
            with patch.dict(os.environ, {}, clear=True), \
                    patch.object(credentials, "keychain_api_key", return_value="kc-key"), \
                    patch.object(review, "call_jev", return_value=value) as call, \
                    contextlib.redirect_stdout(io.StringIO()):
                code = review.main([str(sent), str(tr), str(out), "s"])
            self.assertEqual(code, 0)
            self.assertEqual(call.call_args.args[1], "kc-key")


if __name__ == "__main__":
    unittest.main()
