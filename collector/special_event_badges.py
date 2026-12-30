"""Discover public event artwork; Peloton alone determines earned status.

Public downloads deliberately use a separate, unauthenticated HTTP client.
Only small raster images from the catalogue or Peloton's image stores are read.
"""
import base64
import json
import re
import unicodedata
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
import urllib.error
import urllib.request

CATALOGUE_URL = "https://www.pelobuddy.com/list-peloton-badges/"
PUBLIC_USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
ALIASES = {"top102026": "pelotons2026countdowns", "oopsbritneyweek": "oopswediditagain",
           "championscollection": "champions2021", "summerbreaksuperbadge2022": "summerbreaksuperbadge",
           "listeningpartyallforone2023": "afolisteningparty", "blackhistorymonth2023": "blackhistorymonth",
           "alextoussaintsridetogreatnessparticipation": "atsrtgparticipation"}


class BadgeSyncError(Exception):
    """Diagnostics never contain response bodies, headers or credentials."""


def key(name):
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    value = re.sub(r"[^a-z0-9]", "", text.replace("&", "and"))
    return ALIASES.get(value, value)


def image_url_allowed(url):
    try:
        p = urlsplit(url)
        if p.scheme != "https" or p.username or p.password or p.port not in (None, 443) or p.query or p.fragment:
            return False
        if p.hostname == "www.pelobuddy.com":
            return p.path.startswith("/wp-content/uploads/badges/img/")
        if p.hostname in ("images.onepeloton.com", "images.prod.onepeloton.com"):
            return True
        if p.hostname == "s3.amazonaws.com":
            return p.path.startswith("/peloton-achievement-images-prod/")
        return p.hostname == "peloton-achievement-images-prod.s3.amazonaws.com"
    except (TypeError, ValueError):
        return False


def public_bytes(url, limit):
    if url != CATALOGUE_URL and not image_url_allowed(url):
        raise BadgeSyncError("Badge artwork source is unsupported; previous report retained.")
    try:
        # No Session shared with Peloton; no cookies or Authorization header.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None

        request = urllib.request.Request(url, headers={"User-Agent": PUBLIC_USER_AGENT, "Referer": CATALOGUE_URL})
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=20) as response:
            if response.status != 200:
                raise BadgeSyncError("Badge catalogue or artwork was unavailable; try Update again.")
            data = response.read(limit + 1)
            if len(data) > limit:
                raise BadgeSyncError("Badge response exceeded the safe size limit.")
            return data
    except (OSError, urllib.error.URLError):
        raise BadgeSyncError("Badge catalogue or artwork could not be reached; try Update again.") from None


def raster_data_url(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        mime = "image/webp"
    else:
        raise BadgeSyncError("Badge artwork was not a supported raster image.")
    return "data:" + mime + ";base64," + base64.b64encode(data).decode()


class CatalogueParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.frames, self.rows, self.heading = [], [], None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div":
            self.frames.append({"image": None})
        elif tag == "img" and self.frames:
            url = urljoin(CATALOGUE_URL, attrs.get("src", ""))
            if image_url_allowed(url):
                self.frames[-1]["image"] = url
        elif tag == "h4":
            self.heading = {"text": [], "image": self.frames[-1]["image"] if self.frames else None}

    def handle_data(self, data):
        if self.heading is not None:
            self.heading["text"].append(data)

    def handle_endtag(self, tag):
        if tag == "h4" and self.heading is not None:
            heading = self.heading
            self.heading = None
            text = " ".join("".join(heading["text"]).split())
            name = re.split(r"\s+[–—-]\s+Awarded\b", text, flags=re.I)[0].strip()
            if heading["image"] and name and name != text and len(name) <= 200:
                self.rows.append({"name": name, "source_url": heading["image"]})
        if tag == "div" and self.frames:
            self.frames.pop()


def parse_catalogue(html, year):
    parser = CatalogueParser()
    parser.feed(html)
    if len(parser.rows) < 10:
        raise BadgeSyncError("Badge catalogue layout changed; previous report retained.")
    # The source is ordered newest first. Undated event names inherit the
    # surrounding catalogue year, never the date the member earned an old badge.
    result = []
    for row in parser.rows:
        years = re.findall(r"\b(20\d{2})\b", row["name"])
        if years:
            year = years[-1]
        result.append(dict(row, year=str(year)))
    return result


def seed_catalogue(report):
    match = re.search(r"const BADGES0 = (\[.*?\]);", report)
    if not match:
        raise BadgeSyncError("The baseline badge catalogue could not be read.")
    return [{"name": b["n"], "year": str(b["y"])} for b in json.loads(match[1])]


def sync_catalogue(achievements, previous, seed, *, download=public_bytes, now=None):
    categories = achievements.get("categories")
    if not isinstance(categories, list) or not any(
            re.search(r"special|event", str(c.get("name", "")), re.I) for c in categories if isinstance(c, dict)):
        raise BadgeSyncError("Peloton special-event achievements were unavailable; previous report retained.")
    year = str((now or datetime.now(timezone.utc)).year)
    public = parse_catalogue(download(CATALOGUE_URL, 4_000_000).decode("utf-8"), year)
    if any(int(b["year"]) > int(year) + 1 for b in public):
        raise BadgeSyncError("A catalogue year was outside the expected range.")
    baseline = {(variant, b["year"]) for b in seed
                for variant in (key(b["name"]), key(b["name"] + b["year"]))}
    latest_seed_year = max(int(b["year"]) for b in seed)
    known_years = {variant: b["year"] for b in reversed(seed + public)
                   for variant in (key(b["name"]), key(b["name"] + b["year"]))}
    candidates = {(key(b["name"]), b["year"]): b for b in public if int(b["year"]) >= latest_seed_year}
    # Keep historical discovered entries when the public list removes a section.
    for b in previous:
        if isinstance(b, dict) and isinstance(b.get("name"), str) and re.fullmatch(r"20\d{2}", str(b.get("year", ""))):
            candidates.setdefault((key(b["name"]), b["year"]), b)
    for category in categories:
        if not isinstance(category, dict) or not re.search(r"special|event", str(category.get("name", "")), re.I):
            continue
        for achievement in category.get("achievements", []):
            count = achievement.get("count")
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise BadgeSyncError("Peloton event counts were incomplete; previous report retained.")
            template = achievement.get("template", {})
            name = template.get("name")
            if not isinstance(name, str) or not name.strip() or len(name) > 200:
                continue
            years = re.findall(r"\b(20\d{2})\b", name)
            badge_year = years[-1] if years else known_years.get(key(name), year)
            if int(badge_year) > int(year) + 1:
                raise BadgeSyncError("A badge year was outside the expected range.")
            identity = (key(name), badge_year)
            image = template.get("image_url", "")
            # Peloton artwork takes priority where it uses a recognized store.
            if image_url_allowed(image):
                candidates[identity] = {"name": name, "year": badge_year, "source_url": image}
            elif identity not in candidates and identity not in baseline:
                raise BadgeSyncError("A new Peloton event has no supported artwork source yet.")
    cache = {b.get("source_url"): b.get("image", "") for b in previous if isinstance(b, dict)}
    if len(candidates) > 1000:
        raise BadgeSyncError("The event catalogue exceeded the expected size; previous report retained.")
    result, total_image_bytes = [], 0
    for identity, badge in candidates.items():
        if identity in baseline:
            continue  # Existing artwork/sprites stay in the baseline report.
        url = badge.get("source_url", "")
        if not image_url_allowed(url):
            raise BadgeSyncError("A new special event has no supported artwork source yet.")
        image = cache.get(url, "")
        if not re.fullmatch(r"data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/]+=*", image):
            image = raster_data_url(download(url, 2_000_000))
        total_image_bytes += len(image)
        if total_image_bytes > 20_000_000:
            raise BadgeSyncError("The event artwork exceeded the safe total size limit.")
        result.append({"name": badge["name"], "year": badge["year"], "source_url": url, "image": image})
    if len(result) > 400:
        raise BadgeSyncError("The event catalogue exceeded the expected size; previous report retained.")
    return sorted(result, key=lambda b: b["year"], reverse=True)
