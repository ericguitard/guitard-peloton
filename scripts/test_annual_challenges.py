import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "collector"))
from annual_challenges import AnnualSyncError, parse_annual, sync_annual


def fixture(year=2027, value=60, goal=25000, joined=True):
    return {"challenge_summary": {"id": format(year, "032x"), "title": f"The Annual {year}",
            "status": "current", "start_time": f"{year}-01-01T00:00:00Z", "end_time": f"{year + 1}-01-01T00:00:00Z"},
            "progress": {"has_joined": joined, "metric_value": value, "metric_display_unit": "min"},
            "challenge_detail": {"tiers": [{"metric_value": 1000, "has_reward": True},
                {"metric_value": goal, "has_reward": True}, {"metric_value": 99999, "has_reward": False}]}}


class AnnualTests(unittest.TestCase):
    def test_future_goals_and_zero_progress(self):
        for year in (2027, 2028, 2100):
            r = parse_annual(fixture(year, 0, 35000))
            self.assertEqual((r["year"], r["value"], r["goal"]), (str(year), 0, 35000))

    def test_completed_and_expired_retained(self):
        item = fixture(2026, 20290, 20000)
        item["challenge_summary"]["status"] = "past"
        self.assertEqual(parse_annual(item)["value"], 20290)

    def test_only_joined_annuals(self):
        self.assertIsNone(parse_annual(fixture(joined=False)))
        item = fixture()
        item["challenge_summary"]["title"] = "January Activity 2027"
        self.assertIsNone(parse_annual(item))

    def test_camel_case(self):
        item = fixture()
        changes = {"challenge_summary": "challengeSummary", "challenge_detail": "challengeDetail",
                   "has_joined": "hasJoined", "metric_value": "metricValue", "has_reward": "hasReward",
                   "start_time": "startTime", "end_time": "endTime", "metric_display_unit": "metricDisplayUnit"}
        def convert(x):
            if isinstance(x, dict): return {changes.get(k, k): convert(v) for k, v in x.items()}
            if isinstance(x, list): return [convert(v) for v in x]
            return x
        self.assertEqual(parse_annual(convert(item))["goal"], 25000)

    def test_bad_payload_cannot_publish_false_progress(self):
        for field, value in (("metric_value", None), ("metric_value", True), ("metric_value", float("nan"))):
            item = fixture()
            item["progress"][field] = value
            with self.assertRaises(AnnualSyncError): parse_annual(item)
        item = fixture()
        item["challenge_detail"]["tiers"] = []
        with self.assertRaises(AnnualSyncError): parse_annual(item)

    def test_rollover_refreshes_known_years_and_new_goals(self):
        old = fixture(2026, 20290, 20000)
        new = fixture(2027, 0, 25000)
        previous = {"2026": parse_annual(old)}
        get = Mock(side_effect=lambda cid: {old["challenge_summary"]["id"]: old, new["challenge_summary"]["id"]: new}[cid])
        result = sync_annual({"challenges": [new]}, previous, get)
        self.assertEqual(set(result), {"2026", "2027"})
        self.assertEqual(get.call_count, 2)
        old["progress"]["metric_value"] = 20300
        new["challenge_detail"]["tiers"][1]["metric_value"] = 30000
        refreshed = sync_annual({"challenges": [new]}, result, get)
        self.assertEqual(refreshed["2026"]["value"], 20300)
        self.assertEqual(refreshed["2027"]["goal"], 30000)

    def test_unjoined_removed_and_invalid_saved_ids_not_requested(self):
        item = fixture()
        previous = {"2027": parse_annual(item), "2028": {"id": "../../private", "joined": True}}
        item["progress"]["has_joined"] = False
        get = Mock(return_value=item)
        self.assertEqual(sync_annual({"challenges": []}, previous, get), {})
        get.assert_called_once_with(item["challenge_summary"]["id"])

    def test_fetch_failure_propagates_instead_of_stale_success(self):
        with self.assertRaises(ConnectionError):
            sync_annual({"challenges": [fixture()]}, {}, Mock(side_effect=ConnectionError))


if __name__ == "__main__": unittest.main()
