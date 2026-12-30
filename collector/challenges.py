"""Year-independent joined challenge discovery and normalization (no I/O)."""
import math
import re
from datetime import datetime, timezone


def challenge_field(obj, snake, camel):
    return obj.get(snake, obj.get(camel)) if isinstance(obj, dict) else None


def challenge_number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0)


def challenge_date(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    if isinstance(value, str) and value:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=parsed.tzinfo or timezone.utc).astimezone(timezone.utc).isoformat()
    return None


def parse_active_challenge(item, now=None):
    """Allowlist catalogue fields; never publish participants or account data."""
    summary = challenge_field(item, "challenge_summary", "challengeSummary") or {}
    detail = challenge_field(item, "challenge_detail", "challengeDetail") or {}
    progress = item.get("progress") or {}
    if challenge_field(progress, "has_joined", "hasJoined") is not True:
        return None
    cid = summary.get("id", "")
    if not isinstance(cid, str) or not re.fullmatch(r"[0-9a-f]{32}", cid):
        return None
    if summary.get("status") != "current":
        return None
    start = challenge_date(challenge_field(summary, "start_time", "startTime"))
    end = challenge_date(challenge_field(summary, "end_time", "endTime"))
    now = now or datetime.now(timezone.utc)
    if (start and datetime.fromisoformat(start) > now) or (end and datetime.fromisoformat(end) <= now):
        return None
    value = challenge_field(progress, "metric_value", "metricValue")
    display = challenge_field(progress, "metric_display_value", "metricDisplayValue")
    unit = challenge_field(progress, "metric_display_unit", "metricDisplayUnit")
    tiers = []
    for tier in detail.get("tiers", []):
        target = challenge_field(tier, "metric_value", "metricValue")
        if not challenge_number(target) or not target or not challenge_field(tier, "has_reward", "hasReward"):
            continue
        tiers.append({"value": target, "title": str(tier.get("title") or "Goal")[:100],
                      "display_value": str(challenge_field(tier, "metric_display_value", "metricDisplayValue") or target)[:100],
                      "display_unit": str(challenge_field(tier, "metric_display_unit", "metricDisplayUnit") or unit or "")[:100]})
    tiers.sort(key=lambda tier: tier["value"])
    current_tier = challenge_field(progress, "current_tier", "currentTier") or {}
    next_tier = challenge_field(progress, "next_tier", "nextTier")
    joined = challenge_field(progress, "has_joined", "hasJoined")
    completed = (challenge_number(value) and tiers and value >= tiers[-1]["value"]) or (
        joined is True and ("next_tier" in progress or "nextTier" in progress) and next_tier is None
        and challenge_field(current_tier, "has_reward", "hasReward") is True)
    if completed:
        return None
    return {"id": cid, "title": str(summary.get("title") or "Peloton challenge")[:300],
            "description": str(summary.get("description") or "")[:2000],
            "start": start, "end": end, "status": "current", "completed": False, "joined": True,
            "value": value if challenge_number(value) else None,
            "display_value": str(display)[:100] if display is not None else None,
            "display_unit": str(unit or "")[:100], "tiers": tiers}


def sync_active_challenges(catalogue, get_detail, now=None):
    """Rebuild from the fresh catalogue, never a fixed list of months or IDs.

    Both catalogue and detail must confirm membership. Detail supplies the actual
    reward tiers and credited metric; removed, expired and completed cards vanish
    on the next Update. No auto-enrollment or inferred workout totals.
    """
    result = []
    seen = set()
    for item in catalogue["challenges"]:
        summary = challenge_field(item, "challenge_summary", "challengeSummary") or {}
        cid = summary.get("id", "")
        if challenge_field(item.get("progress"), "has_joined", "hasJoined") is not True:
            continue
        if not isinstance(cid, str) or not re.fullmatch(r"[0-9a-f]{32}", cid) or cid in seen:
            continue
        seen.add(cid)
        detail = get_detail(cid)
        detail_summary = challenge_field(detail, "challenge_summary", "challengeSummary") or {}
        if detail_summary.get("id") != cid:
            raise ValueError("Challenge response mismatch; keeping the previous report.")
        challenge = parse_active_challenge(detail, now)
        if challenge is not None:
            if challenge["value"] is None or not challenge["tiers"]:
                raise ValueError("Challenge goals or progress unavailable; keeping the previous report.")
            result.append(challenge)
    return result
