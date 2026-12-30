import copy
from datetime import datetime, timezone
from pathlib import Path
import sys
import tempfile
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
        self.assertEqual([(b["name"], b["year"]) for b in result if b["year"] == "2027"], [("Future Event 2027", "2027")])
        self.assertEqual(result[0]["source_url"], IMAGE)
        self.assertTrue(result[0]["image"].startswith("data:image/png;base64,"))
        self.assertNotIn("count", result[0])

    def test_calendar_rollover_discovers_future_years_without_changing_baseline(self):
        baseline = copy.deepcopy(self.seed)
        for calendar_year, event_year in [(2026, 2027), (2027, 2028), (2028, 2029), (2035, 2036), (2099, 2100)]:
            with self.subTest(calendar_year=calendar_year, event_year=event_year):
                name = f"New Year Event {event_year}"
                html = section(name) + self.html
                result = badges.sync_catalogue(self.achievements, [], self.seed,
                    download=lambda u, limit: html.encode() if u == badges.CATALOGUE_URL else PNG,
                    now=datetime(calendar_year, 12, 30, tzinfo=timezone.utc))
                card = next(b for b in result if b["name"] == name)
                self.assertEqual(card["year"], str(event_year))
                self.assertTrue(card["image"].startswith("data:image/png;base64,"))
        self.assertEqual(self.seed, baseline)

    def test_undated_new_badges_inherit_their_future_catalogue_year(self):
        html = section("New Year Event 2027") + section("New Undated Event") + self.html
        result = badges.sync_catalogue(self.achievements, [], self.seed,
            download=lambda u, limit: html.encode() if u == badges.CATALOGUE_URL else PNG, now=NOW)
        self.assertEqual(next(b for b in result if b["name"] == "New Undated Event")["year"], "2027")

    def test_future_year_from_peloton_is_discovered_before_public_listing(self):
        for year in [2027, 2028, 2035, 2100]:
            with self.subTest(year=year):
                name = f"New Peloton Event {year}"
                achievements = {"categories": [{"name": "Special Events", "achievements": [
                    {"count": 0, "template": {"name": name, "image_url": API_IMAGE}}]}]}
                result = badges.sync_catalogue(achievements, [], self.seed, download=self.download,
                    now=datetime(year, 1, 1, tzinfo=timezone.utc))
                card = next(b for b in result if b["name"] == name)
                self.assertEqual(card["year"], str(year))
                self.assertEqual(card["source_url"], API_IMAGE)

    def test_discovered_year_is_retained_after_calendar_rollover(self):
        previous = [{"name": "Future Event 2100", "year": "2100", "source_url": IMAGE,
                     "image": badges.raster_data_url(PNG)}]
        result = badges.sync_catalogue(self.achievements, previous, self.seed, download=self.download,
            now=datetime(2101, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(next(b for b in result if b["name"] == "Future Event 2100")["year"], "2100")

    def test_peloton_can_discover_event_before_public_catalogue(self):
        self.achievements["categories"][0]["achievements"] = [
            {"count": 0, "template": {"name": "New Event 2027", "image_url": API_IMAGE}}]
        self.assertEqual(self.sync()[0]["source_url"], API_IMAGE)

    def test_peloton_artwork_takes_priority(self):
        self.html = section("New Event 2027") + self.html
        self.achievements["categories"][0]["achievements"] = [
            {"count": 1, "template": {"name": "New Event 2027", "image_url": API_IMAGE}}]
        result = self.sync()
        self.assertEqual(len(result), 11)
        self.assertEqual(result[0]["source_url"], API_IMAGE)

    def test_existing_alias_and_optional_year_do_not_duplicate(self):
        self.seed += [{"name": "Top 10 2026", "year": "2026"}, {"name": "Made for Canada", "year": "2020"}]
        self.html = section("Peloton’s 2026 Countdowns") + self.html + section("Made for Canada 2020")
        self.achievements["categories"][0]["achievements"] = [
            {"count": 1, "template": {"name": "Made for Canada 2020"}}]
        result = self.sync()
        self.assertEqual(len(result), 12)
        self.assertEqual(len([b for b in result if b["name"] == "Top 10 2026"]), 1)
        self.assertEqual(len([b for b in result if b["name"] == "Made for Canada"]), 1)

    def test_same_url_artwork_is_refreshed_and_removed_section_is_retained(self):
        self.html = section("New Event 2027") + self.html
        first = self.sync()
        self.html = self.html.replace(section("New Event 2027"), "")
        with patch.object(self, "download", side_effect=lambda u, limit: self.html.encode() if u == badges.CATALOGUE_URL else PNG + b"new pixels"):
            second = self.sync(first)
        self.assertEqual([(b["name"], b["year"]) for b in second], [(b["name"], b["year"]) for b in first])
        self.assertNotEqual(second[0]["image"], first[0]["image"])

    def test_historical_earned_event_uses_event_year(self):
        self.achievements["categories"][0]["achievements"] = [
            {"count": 1, "template": {"name": "Old Event 2022", "image_url": API_IMAGE}}]
        result = self.sync()
        self.assertEqual(next(b for b in result if b["name"] == "Old Event 2022")["year"], "2022")

    def test_original_badges_across_all_years_are_refreshed(self):
        for year in ["2018", "2022"]:
            name = "Existing event " + year
            self.seed.append({"name": name, "year": year})
            self.html += section(name)
        result = self.sync()
        self.assertEqual(len(result), len(self.seed))
        self.assertEqual({b["year"] for b in result}, {"2018", "2022", "2026"})
        self.assertTrue(all(b["image"] for b in result))

    def test_failed_refresh_does_not_reuse_stale_artwork(self):
        first = self.sync()
        original = copy.deepcopy(first)
        def unavailable(url, limit):
            if url == badges.CATALOGUE_URL:
                return self.html.encode()
            raise badges.BadgeSyncError("Unavailable")
        with patch.object(self, "download", side_effect=unavailable):
            with self.assertRaises(badges.BadgeSyncError):
                self.sync(first)
        self.assertEqual(first, original)

    def test_unavailable_peloton_image_can_use_matching_public_copy(self):
        name = self.seed[0]["name"]
        self.achievements["categories"][0]["achievements"] = [
            {"count": 1, "template": {"name": name, "image_url": API_IMAGE}}]
        def fallback(url, limit):
            if url == badges.CATALOGUE_URL:
                return self.html.encode()
            if url == API_IMAGE:
                raise badges.BadgeSyncError("Unavailable")
            return PNG
        result = badges.sync_catalogue(self.achievements, [], self.seed,
                                       download=fallback, now=NOW)
        self.assertEqual(next(b for b in result if b["name"] == name)["source_url"], IMAGE)

    def test_parser_handles_description_variants_and_distinct_listening_parties(self):
        html = self.html + section("Pride 2026").replace("Awarded for a class", "Earned for celebrating")
        html += section("Homecoming 2021").replace("Awarded for a class", "Take a live class")
        html += section("Listening Party").replace("Awarded for a class", "Awarded for All for One 2023")
        names = [b["name"] for b in badges.parse_catalogue(html, "2026")]
        self.assertIn("Pride 2026", names)
        self.assertIn("Homecoming 2021", names)
        self.assertIn("Listening Party (All for One 2023)", names)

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

    def test_gif_badge_is_recognized_by_bytes_not_filename(self):
        self.assertTrue(badges.raster_data_url(b"GIF89a" + b"fixture").startswith("data:image/gif;base64,"))

    def test_artwork_files_use_content_hashes_and_preserve_previous_versions(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "docs/data/peloton_data.json"
            first = {"special_event_badges": [{"image": badges.raster_data_url(PNG)}]}
            badges.materialize_artwork(first, output)
            old_path = first["special_event_badges"][0]["image"]
            self.assertRegex(old_path, r"^badges/synced/[a-f0-9]{64}\.png$")
            self.assertEqual((output.parent.parent / old_path).read_bytes(), PNG)
            second = {"special_event_badges": [{"image": badges.raster_data_url(PNG + b"new pixels")}]}
            badges.materialize_artwork(second, output)
            self.assertNotEqual(second["special_event_badges"][0]["image"], old_path)
            self.assertTrue((output.parent.parent / old_path).exists())

    def test_staging_rejects_mislabeled_or_active_images(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "docs/data/peloton_data.json"
            data = {"special_event_badges": [{"image": "data:image/png;base64,R0lGODlh"}]}
            with self.assertRaises(badges.BadgeSyncError):
                badges.materialize_artwork(data, output)
            self.assertFalse((output.parent.parent / "badges/synced").exists())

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
            self.assertEqual(opener.open.call_args.args[0].get_header("Cache-control"), "no-cache")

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
