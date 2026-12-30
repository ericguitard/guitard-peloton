import copy
from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collector"))
import special_event_badges as badges

PNG = b"\x89PNG\r\n\x1a\nfixture"
IMAGE = "https://www.pelobuddy.com/wp-content/uploads/badges/img/new.png"
API_IMAGE = "https://s3.amazonaws.com/peloton-achievement-images-prod/new"
NOW = datetime(2026, 12, 30, tzinfo=timezone.utc)


def section(name, image=IMAGE):
    return f'<div><img src="{image}"><p></p><h4>{name} – Awarded for a class.</h4><span>Details</span></div>'


class SpecialEventTests(unittest.TestCase):
    def setUp(self):
        self.seed = [{"name": f"Existing {i} 2026", "year": "2026"} for i in range(10)]
        self.html = "".join(section(b["name"]) for b in self.seed)
        self.achievements = {"categories": [{"name": "Special Events", "achievements": []}]}

    def download(self, url, limit):
        return self.html.encode() if url == badges.CATALOGUE_URL else PNG

    def sync(self, previous=None):
        return badges.sync_catalogue(self.achievements, previous or [], self.seed,
                                     download=self.download, now=NOW)

    def test_discovers_unearned_badge_and_its_associated_image(self):
        self.html = section("Future <b>Event</b> 2027") + self.html
        result = self.sync()
        self.assertEqual([(b["name"], b["year"]) for b in result], [("Future Event 2027", "2027")])
        self.assertEqual(result[0]["source_url"], IMAGE)
        self.assertTrue(result[0]["image"].startswith("data:image/png;base64,"))
        self.assertNotIn("count", result[0])

    def test_peloton_can_discover_event_before_public_catalogue(self):
        self.achievements["categories"][0]["achievements"] = [
            {"count": 0, "template": {"name": "New Event 2027", "image_url": API_IMAGE}}]
        self.assertEqual(self.sync()[0]["source_url"], API_IMAGE)

    def test_peloton_artwork_takes_priority(self):
        self.html = section("New Event 2027") + self.html
        self.achievements["categories"][0]["achievements"] = [
            {"count": 1, "template": {"name": "New Event 2027", "image_url": API_IMAGE}}]
        result = self.sync()
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["source_url"], API_IMAGE)

    def test_existing_alias_and_optional_year_do_not_duplicate(self):
        self.seed += [{"name": "Top 10 2026", "year": "2026"}, {"name": "Made for Canada", "year": "2020"}]
        self.html = section("Peloton’s 2026 Countdowns") + self.html
        self.achievements["categories"][0]["achievements"] = [
            {"count": 1, "template": {"name": "Made for Canada 2020"}}]
        self.assertEqual(self.sync(), [])

    def test_artwork_cache_avoids_repeated_download_and_survives_removed_section(self):
        self.html = section("New Event 2027") + self.html
        first = self.sync()
        self.html = self.html.replace(section("New Event 2027"), "")
        with patch.object(self, "download", side_effect=lambda u, limit: self.html.encode() if u == badges.CATALOGUE_URL else self.fail("cached image downloaded")):
            self.assertEqual(self.sync(first), first)

    def test_historical_earned_event_uses_event_year(self):
        self.achievements["categories"][0]["achievements"] = [
            {"count": 1, "template": {"name": "Old Event 2022", "image_url": API_IMAGE}}]
        self.assertEqual(self.sync()[0]["year"], "2022")

    def test_public_layout_failure_retains_previous_in_memory(self):
        previous = [{"name": "Retained 2026", "year": "2026", "source_url": IMAGE, "image": badges.raster_data_url(PNG)}]
        original = copy.deepcopy(previous)
        self.html = "<h4>Unexpected layout</h4>"
        with self.assertRaises(badges.BadgeSyncError):
            self.sync(previous)
        self.assertEqual(previous, original)

    def test_missing_peloton_category_fails_instead_of_marking_all_unearned(self):
        self.achievements = {"categories": []}
        with self.assertRaises(badges.BadgeSyncError):
            self.sync()

    def test_unsafe_urls_and_active_images_are_rejected(self):
        for url in ["http://www.pelobuddy.com/a.png", "https://127.0.0.1/a", "https://www.pelobuddy.com.evil.test/a", API_IMAGE + "?token=private", "https://user:password@images.onepeloton.com/a"]:
            self.assertFalse(badges.image_url_allowed(url))
        with self.assertRaises(badges.BadgeSyncError):
            badges.raster_data_url(b'<svg onload="alert(1)"></svg>')

    def test_public_client_never_forwards_authorization_or_follows_redirects(self):
        response = MagicMock(status=302)
        response.__enter__.return_value = response
        opener = MagicMock()
        opener.open.return_value = response
        with patch.object(badges.urllib.request, "build_opener", return_value=opener) as build:
            with self.assertRaises(badges.BadgeSyncError):
                badges.public_bytes(API_IMAGE, 100)
            handler = build.call_args.args[0]
            self.assertIsNone(handler.redirect_request(None, None, 302, None, None, API_IMAGE))
            self.assertFalse(opener.open.call_args.args[0].has_header("Authorization"))

    def test_public_client_enforces_size_limit(self):
        response = MagicMock(status=200)
        response.__enter__.return_value = response
        response.read.return_value = b"too large"
        opener = MagicMock()
        opener.open.return_value = response
        with patch.object(badges.urllib.request, "build_opener", return_value=opener):
            with self.assertRaises(badges.BadgeSyncError):
                badges.public_bytes(API_IMAGE, 2)


if __name__ == "__main__":
    unittest.main()
