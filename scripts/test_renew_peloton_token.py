import contextlib
import io
import os
import tempfile
import unittest
from unittest.mock import patch

import renew_peloton_token as renewal


class RenewalTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.env = patch.dict(os.environ, {
            "PELOTON_TOKEN": "old-access", "PELOTON_REFRESH_TOKEN": "old-refresh",
            "PELOTON_CLIENT_ID": "test-client-id", "GH_TOKEN": "synthetic-writer",
            "GITHUB_ENV": self.directory.name + "/environment",
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_rotation_is_saved_before_validation_and_access_publication(self):
        events = []
        def request(url, **options):
            if url == renewal.TOKEN_URL:
                events.append("exchange")
                return {"access_token": "new-access", "refresh_token": "new-refresh"}
            events.append("profile")
            return {"id": "synthetic"}
        def persist(name, value, **options):
            events.append(name)
        with patch.object(renewal, "request_json", side_effect=request), patch.object(renewal, "persist_secret", side_effect=persist), patch.object(renewal, "mask"):
            self.assertEqual(renewal.renew(force=True), "renewed")
        self.assertEqual(events, ["profile", "exchange", "PELOTON_REFRESH_TOKEN", "profile", "PELOTON_TOKEN", "PELOTON_TOKEN"])

    def test_missing_setup_preserves_working_manual_updates(self):
        with patch.dict(os.environ, {"PELOTON_REFRESH_TOKEN": ""}), patch.object(renewal, "request_json", return_value={"id": "synthetic"}), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(renewal.renew(), "setup_required")
            with self.assertRaises(renewal.RenewalError):
                renewal.renew(force=True)

    def test_save_failure_does_not_repeat_refresh_grant(self):
        with patch.object(renewal, "request_json", side_effect=[None, {"access_token": "new-access", "refresh_token": "new-refresh"}]) as request, patch.object(renewal, "persist_secret", side_effect=renewal.RenewalError("safe failure")), patch.object(renewal, "mask"):
            with self.assertRaises(renewal.RenewalError): renewal.renew()
            self.assertEqual(request.call_count, 2)

    def test_rejected_grant_does_not_overwrite_credentials(self):
        with patch.object(renewal, "request_json", side_effect=[None, renewal.RenewalError("rejected")]), patch.object(renewal, "persist_secret") as persist:
            with self.assertRaises(renewal.RenewalError): renewal.renew()
            persist.assert_not_called()

    def test_credential_format_cannot_inject_environment_or_commands(self):
        for value in [None, "", "token\nBAD=value", "token\rvalue", "token with space"]:
            with self.assertRaises(renewal.RenewalError): renewal.validate_token(value)

    def test_writer_retries_do_not_expose_values_in_command_arguments(self):
        result = type("Result", (), {"returncode": 1})()
        with patch.object(renewal.subprocess, "run", return_value=result) as run, patch.object(renewal.time, "sleep"):
            with self.assertRaises(renewal.RenewalError): renewal.persist_secret("PELOTON_TOKEN", "synthetic-secret")
        self.assertEqual(run.call_count, 3)
        self.assertNotIn("synthetic-secret", run.call_args.args[0])
        self.assertEqual(run.call_args.kwargs["input"], "synthetic-secret")


if __name__ == "__main__":
    unittest.main()
