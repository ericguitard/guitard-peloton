import unittest
import urllib.error
from unittest.mock import Mock

from wait_pages_artifact import ArtifactError, wait_for_artifact


class PagesArtifactTests(unittest.TestCase):
    def test_waits_for_the_exact_upload_after_metadata_delay(self):
        fetch = Mock(side_effect=[[], [{"name": "old-attempt", "id": 1}], [{"name": "current-attempt", "id": 2, "expired": False}]])
        pause = Mock()
        wait_for_artifact(fetch, "current-attempt", "2", attempts=3, pause=pause)
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual(pause.call_count, 2)

    def test_old_attempts_and_expired_uploads_cannot_satisfy_the_check(self):
        fetch = Mock(return_value=[{"name": "old", "id": 1}, {"name": "current", "id": 2, "expired": True}])
        with self.assertRaisesRegex(ArtifactError, "timeout"):
            wait_for_artifact(fetch, "current", 2, attempts=2, pause=Mock())

    def test_duplicate_names_and_wrong_ids_fail_closed(self):
        for records in [[{"name": "current", "id": 2}, {"name": "current", "id": 3}], [{"name": "current", "id": 3}]]:
            with self.assertRaises(ArtifactError):
                wait_for_artifact(lambda: records, "current", 2, pause=Mock())

    def test_missing_upload_identity_fails_before_network_access(self):
        fetch = Mock()
        with self.assertRaises(ArtifactError):
            wait_for_artifact(fetch, "current", "", pause=Mock())
        fetch.assert_not_called()

    def test_transient_server_failure_is_retried(self):
        error = urllib.error.HTTPError("https://api.github.com", 503, "unavailable", {}, None)
        fetch = Mock(side_effect=[error, [{"name": "current", "id": 2}]])
        wait_for_artifact(fetch, "current", 2, attempts=2, pause=Mock())
        self.assertEqual(fetch.call_count, 2)

    def test_permission_failure_is_reported_without_upstream_content(self):
        error = urllib.error.HTTPError("https://api.github.com", 403, "private upstream diagnostic", {}, None)
        with self.assertRaisesRegex(ArtifactError, "Actions read") as result:
            wait_for_artifact(Mock(side_effect=error), "current", 2, pause=Mock())
        self.assertNotIn("private upstream", str(result.exception))


if __name__ == "__main__":
    unittest.main()
