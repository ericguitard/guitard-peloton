from calendar import monthrange
import copy
from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collector"))
from challenges import sync_active_challenges


def fixture(year=2027, month=1, discipline="Cycling", value=63.4, goal=241.3, joined=True):
    return {"challenge_summary": {"id": format(year * 100 + month, "032x"),
            "title": f"{datetime(year, month, 1):%B} {year} {discipline} Challenge", "status": "current",
            "start_time": f"{year}-{month:02}-01T00:00:00Z",
            "end_time": f"{year + (month == 12)}-{month % 12 + 1:02}-01T00:00:00Z"},
            "progress": {"has_joined": joined, "metric_value": value,
                         "metric_display_value": str(value), "metric_display_unit": "km"},
            "challenge_detail": {"tiers": [{"metric_value": goal, "metric_display_value": str(goal),
                                           "metric_display_unit": "km", "has_reward": True, "title": "Gold"}]}}


def collect(items, details=None, now=None):
    details = details or {item["challenge_summary"]["id"]: item for item in items}
    return sync_active_challenges({"challenges": items}, lambda cid: copy.deepcopy(details[cid]), now)


class MonthlyTests(unittest.TestCase):
    def test_every_month_of_future_years_without_id_or_year_allowlist(self):
        for year in (2027, 2028, 2036, 2100):
            for month in range(1, 13):
                with self.subTest(year=year, month=month):
                    item = fixture(year, month)
                    result = collect([item], now=datetime(year, month, 15, tzinfo=timezone.utc))
                    self.assertEqual(len(result), 1)
                    self.assertEqual(result[0]["title"], item["challenge_summary"]["title"])
                    self.assertEqual((result[0]["value"], result[0]["tiers"][-1]["value"]), (63.4, 241.3))

    def test_unknown_new_challenge_type_and_zero_progress(self):
        result = collect([fixture(discipline="New Discipline", value=0, goal=3500)], now=datetime(2027, 1, 15, tzinfo=timezone.utc))
        self.assertEqual((result[0]["value"], result[0]["tiers"][-1]["value"]), (0, 3500))

    def test_fresh_detail_controls_goals_and_credited_progress(self):
        item = fixture()
        detail = copy.deepcopy(item)
        detail["progress"]["metric_value"] = 80.7
        detail["progress"]["metric_display_value"] = "80.7"
        detail["challenge_detail"]["tiers"][0]["metric_value"] = 300
        detail["challenge_detail"]["tiers"][0]["metric_display_value"] = "300"
        result = collect([item], {item["challenge_summary"]["id"]: detail}, datetime(2027, 1, 15, tzinfo=timezone.utc))
        self.assertEqual((result[0]["value"], result[0]["display_value"], result[0]["tiers"][-1]["value"]), (80.7, "80.7", 300))

    def test_unjoined_in_catalogue_never_fetched(self):
        get = Mock()
        self.assertEqual(sync_active_challenges({"challenges": [fixture(joined=False)]}, get), [])
        get.assert_not_called()

    def test_unjoined_in_detail_hidden_even_if_catalogue_says_joined(self):
        item = fixture()
        detail = fixture(joined=False)
        self.assertEqual(collect([item], {item["challenge_summary"]["id"]: detail}, datetime(2027, 1, 15, tzinfo=timezone.utc)), [])

    def test_missing_or_string_membership_cannot_show(self):
        for value in (None, "true", 1):
            item = fixture()
            item["progress"]["has_joined"] = value
            self.assertEqual(collect([item]), [])

    def test_rollover_removes_old_and_discovers_new_month(self):
        dec, jan = fixture(2027, 12), fixture(2028, 1)
        now = datetime(2028, 1, 1, tzinfo=timezone.utc)
        self.assertEqual([c["title"] for c in collect([dec, jan], now=now)], [jan["challenge_summary"]["title"]])
        self.assertEqual(collect([], now=now), [], "No stale cards when membership catalogue changes")

    def test_completed_expired_and_upcoming_hidden(self):
        now = datetime(2027, 1, 15, tzinfo=timezone.utc)
        for item in (fixture(value=241.3), fixture(2026, 12), fixture(2027, 2)):
            self.assertEqual(collect([item], now=now), [])

    def test_duplicates_fetched_once_and_no_private_fields_published(self):
        item = fixture()
        item["participants"] = [{"email": "private@example.test"}]
        get = Mock(return_value=item)
        result = sync_active_challenges({"challenges": [item, item]}, get, datetime(2027, 1, 15, tzinfo=timezone.utc))
        self.assertEqual(len(result), 1)
        get.assert_called_once()
        self.assertNotIn("participants", result[0])

    def test_invalid_goals_or_progress_or_response_mismatch_fail(self):
        item = fixture()
        for kind in ("goal", "progress", "id"):
            detail = copy.deepcopy(item)
            if kind == "goal": detail["challenge_detail"]["tiers"] = []
            if kind == "progress": detail["progress"]["metric_value"] = None
            if kind == "id": detail["challenge_summary"]["id"] = "a" * 32
            with self.assertRaises(ValueError):
                collect([item], {item["challenge_summary"]["id"]: detail}, datetime(2027, 1, 15, tzinfo=timezone.utc))

    def test_camel_case_and_highest_reward_tier(self):
        item = fixture(value=2, goal=15)
        item["challenge_detail"]["tiers"] += [{"metric_value": 5, "has_reward": True}, {"metric_value": 100, "has_reward": False}]
        names = {"challenge_summary": "challengeSummary", "challenge_detail": "challengeDetail", "has_joined": "hasJoined",
                 "metric_value": "metricValue", "metric_display_value": "metricDisplayValue", "metric_display_unit": "metricDisplayUnit",
                 "has_reward": "hasReward", "start_time": "startTime", "end_time": "endTime"}
        def convert(x):
            if isinstance(x, dict): return {names.get(k, k): convert(v) for k, v in x.items()}
            if isinstance(x, list): return [convert(v) for v in x]
            return x
        camel = convert(item)
        result = sync_active_challenges({"challenges": [camel]}, lambda cid: camel, datetime(2027, 1, 15, tzinfo=timezone.utc))
        self.assertEqual([t["value"] for t in result[0]["tiers"]], [5, 15])


if __name__ == "__main__": unittest.main()
