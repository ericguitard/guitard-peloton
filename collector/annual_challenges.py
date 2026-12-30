"""Joined Annual challenges, including completed years (no credentials or I/O)."""
import math
import re
from datetime import datetime, timezone


class AnnualSyncError(ValueError):
    pass


def field(obj, snake, camel):
    return obj.get(snake, obj.get(camel)) if isinstance(obj, dict) else None


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def annual_year(item):
    summary = field(item, "challenge_summary", "challengeSummary") or {}
    match = re.fullmatch(r"The\s+Annual\s+([2-9]\d{3})", str(summary.get("title", "")).strip(), re.I)
    return match.group(1) if match else None


def date(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=parsed.tzinfo or timezone.utc).astimezone(timezone.utc).isoformat()
    raise AnnualSyncError("Annual challenge dates unavailable; keeping the previous report.")


def parse_annual(item):
    year = annual_year(item)
    progress = item.get("progress") or {}
    if not year or field(progress, "has_joined", "hasJoined") is not True:
        return None
    summary = field(item, "challenge_summary", "challengeSummary") or {}
    detail = field(item, "challenge_detail", "challengeDetail") or {}
    cid = summary.get("id", "")
    value = field(progress, "metric_value", "metricValue")
    tiers = []
    for tier in detail.get("tiers", []):
        target = field(tier, "metric_value", "metricValue")
        if number(target) and target > 0 and field(tier, "has_reward", "hasReward") is True:
            tiers.append({"value": target, "title": str(tier.get("title") or "Goal")[:100],
                          "display_value": str(field(tier, "metric_display_value", "metricDisplayValue") or target)[:100],
                          "display_unit": str(field(tier, "metric_display_unit", "metricDisplayUnit") or "min")[:100]})
    tiers.sort(key=lambda tier: tier["value"])
    if not re.fullmatch(r"[0-9a-f]{32}", str(cid)) or not number(value) or not tiers:
        raise AnnualSyncError("Annual challenge goals or progress unavailable; keeping the previous report.")
    start = date(field(summary, "start_time", "startTime"))
    end = date(field(summary, "end_time", "endTime"))
    if datetime.fromisoformat(end) <= datetime.fromisoformat(start):
        raise AnnualSyncError("Annual challenge dates invalid; keeping the previous report.")
    return {"id": cid, "title": str(summary["title"])[:300], "year": year, "joined": True,
            "value": value, "goal": tiers[-1]["value"], "tiers": tiers,
            "start": start, "end": end,
            "display_unit": str(field(progress, "metric_display_unit", "metricDisplayUnit") or "min")[:100]}


def sync_annual(catalogue, previous, get_detail):
    """Discover current/future joined years and refresh previously discovered IDs.

    Detail responses are authoritative; do not infer progress from rounded CSV
    lengths, assume a future goal, or discard a year when its active card expires.
    The caller caches get_detail so each challenge is fetched only once.
    """
    ids = set()
    for record in previous.values() if isinstance(previous, dict) else []:
        if isinstance(record, dict) and record.get("joined") is True and re.fullmatch(r"[0-9a-f]{32}", str(record.get("id", ""))):
            ids.add(record["id"])
    for item in catalogue["challenges"]:
        summary = field(item, "challenge_summary", "challengeSummary") or {}
        if annual_year(item) and field(item.get("progress"), "has_joined", "hasJoined") is True:
            cid = summary.get("id", "")
            if not re.fullmatch(r"[0-9a-f]{32}", str(cid)):
                raise AnnualSyncError("Annual challenge ID unavailable; keeping the previous report.")
            ids.add(cid)
    result = {}
    for cid in sorted(ids):
        detail = get_detail(cid)
        summary = field(detail, "challenge_summary", "challengeSummary") or {}
        if summary.get("id") != cid or (field(detail.get("progress"), "has_joined", "hasJoined") is True and not annual_year(detail)):
            raise AnnualSyncError("Annual challenge response mismatch; keeping the previous report.")
        record = parse_annual(detail)
        if record:
            if record["year"] in result:
                raise AnnualSyncError("Duplicate Annual challenges; keeping the previous report.")
            result[record["year"]] = record
    return result
