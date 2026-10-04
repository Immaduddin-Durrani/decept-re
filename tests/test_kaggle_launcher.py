"""Credential isolation and failure-path tests; no real credentials or requests."""

import contextlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from decept_re.env import Credentials, SetupError, load_credentials
from decept_re.kaggle import launcher


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.credentials = Credentials("testaccount", "fake-project-token")

    def test_missing_credentials_do_not_fall_back(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"KAGGLE_API_TOKEN": "inherited-token"}):
                with self.assertRaises(SetupError):
                    load_credentials(Path(directory) / ".env")

    def test_empty_token_does_not_use_environment(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text("KAGGLE_USERNAME=testaccount\nKAGGLE_API_TOKEN=\n")
            with patch.dict(os.environ, {"KAGGLE_API_TOKEN": "inherited-token"}):
                with self.assertRaises(SetupError):
                    load_credentials(path)

    def test_bom_quotes_and_no_interpolation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text(
                'KAGGLE_USERNAME="testaccount"\nKAGGLE_API_TOKEN="${SECRET}"\n',
                encoding="utf-8-sig",
            )
            with patch.dict(os.environ, {"SECRET": "outside-secret"}):
                credentials = load_credentials(path)
            self.assertEqual(credentials.token, "${SECRET}")
            self.assertNotIn(credentials.token, repr(credentials))

    def test_child_environment_isolated_without_parent_changes(self):
        inherited = {
            "KAGGLE_KEY": "old-key",
            "KAGGLE_API_TOKEN": "old-token",
            "KAGGLE_CONFIG_DIR": "old-config",
            "KAGGLE_API_ENVIRONMENT": "TEST",
            "USERPROFILE": "old-home",
            "PYTHONPATH": "injected-code",
        }
        with patch.dict(os.environ, inherited):
            before = dict(os.environ)
            env = launcher.child_environment(self.credentials, "isolated-home")
            self.assertEqual(dict(os.environ), before)
        self.assertNotIn("KAGGLE_KEY", env)
        self.assertNotIn("PYTHONPATH", env)
        self.assertEqual(env["KAGGLE_API_TOKEN"], self.credentials.token)
        self.assertEqual(env["USERPROFILE"], "isolated-home")
        self.assertEqual(env["KAGGLE_CONFIG_DIR"], "isolated-home")
        self.assertEqual(env["KAGGLE_API_ENVIRONMENT"], "PROD")

    def identity_response(self, payload, status=200):
        session = Mock()
        response = Mock(status_code=status)
        response.json.return_value = payload
        session.post.return_value = response
        return session

    def verify(self, session):
        with patch.object(launcher.requests, "Session") as factory:
            factory.return_value.__enter__.return_value = session
            return launcher.verify_identity(self.credentials, 3)

    def test_identity_and_transport(self):
        session = self.identity_response({"active": True, "username": "testaccount"})
        self.assertEqual(self.verify(session), "testaccount")
        self.assertFalse(session.trust_env)
        kwargs = session.post.call_args.kwargs
        self.assertFalse(kwargs["allow_redirects"])
        self.assertEqual(kwargs["timeout"], 3)
        self.assertEqual(kwargs["json"], {"token": self.credentials.token})

    def test_wrong_account_rejected(self):
        with self.assertRaises(SetupError):
            self.verify(self.identity_response({"active": True, "username": "otheraccount"}))

    def test_inactive_and_malformed_responses_rejected(self):
        for payload in [
            {"active": False},
            [],
            {"active": True},
            {"active": "true", "username": "testaccount"},
        ]:
            with self.subTest(payload=payload), self.assertRaises(SetupError):
                self.verify(self.identity_response(payload))

    def test_provider_errors_hide_token(self):
        for status in [401, 403, 429, 500]:
            with self.assertRaises(SetupError) as error:
                self.verify(self.identity_response({}, status))
            self.assertNotIn(self.credentials.token, str(error.exception))
        session = self.identity_response({})
        session.post.side_effect = launcher.requests.Timeout(self.credentials.token)
        with self.assertRaises(SetupError) as error:
            self.verify(session)
        self.assertNotIn(self.credentials.token, str(error.exception))

    def test_wrong_account_never_starts_cli(self):
        with (
            patch.object(launcher, "load_credentials", return_value=self.credentials),
            patch.object(launcher, "verify_identity", side_effect=SetupError("Mismatch")),
            patch.object(launcher, "run_cli") as child,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(launcher.main(["--", "kernels", "list"]), 1)
            child.assert_not_called()

    def test_verify_only_never_starts_cli(self):
        with (
            patch.object(launcher, "load_credentials", return_value=self.credentials),
            patch.object(launcher, "verify_identity", return_value="testaccount"),
            patch.object(launcher, "run_cli") as child,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(launcher.main(["--verify-account"]), 0)
            child.assert_not_called()

    def test_gpu_writes_and_credential_commands_rejected_before_network(self):
        for command in [
            ["kernels", "push"],
            ["kernels", "run"],
            ["datasets", "create"],
            ["auth", "login"],
            ["config", "view"],
            ["kernels", "list", "--debug"],
        ]:
            with (
                patch.object(launcher, "verify_identity") as verify,
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(launcher.main(["--", *command]), 1)
                verify.assert_not_called()

    def test_cli_redaction_and_temp_cleanup(self):
        result = Mock(returncode=0, stdout=self.credentials.token, stderr=self.credentials.token)
        out, err = io.StringIO(), io.StringIO()
        with (
            patch.object(launcher.subprocess, "run", return_value=result) as run,
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            self.assertEqual(launcher.run_cli(self.credentials, ["--version"]), 0)
        self.assertEqual(out.getvalue(), "[REDACTED]")
        self.assertEqual(err.getvalue(), "[REDACTED]")
        self.assertFalse(Path(run.call_args.kwargs["env"]["USERPROFILE"]).exists())
        self.assertNotIn(self.credentials.token, run.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
