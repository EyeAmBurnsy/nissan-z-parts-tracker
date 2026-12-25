#!/usr/bin/env python3
"""
2025 Nissan Z Performance (RZ34 • 9AT) — Daily Parts & Deals Tracker
Runs daily at 8:00 AM Pacific Time via GitHub Actions (standard library only).

Features:
- Fetches live product catalogs from RZ34 aftermarket Shopify JSON feeds + JSON-LD watch URLs
- Filters out 6MT-only parts (clutches, flywheels, manual shift knobs/trim) and non-part merch
- Categorizes products into 8 clean sections (Intake, Exhaust, Exterior & Aero, Visual & Lighting,
  Interior, Suspension & Brakes, Cooling & Fueling, Tuning & Drivetrain)
- Tracks price history across runs, flagging NEW ARRIVALS, ACTIVE SALES, and PRICE DROPS
- Regenerates README.md (main review page), CHANGES.md, data/catalog.json, and data/catalog.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SOURCES_FILE = ROOT / "sources.json"
CATALOG_FILE = DATA_DIR / "catalog.json"
CSV_FILE = DATA_DIR / "catalog.csv"
CHANGES_FILE = DATA_DIR / "changes.json"
RUN_LOG_FILE = DATA_DIR / "run_log.json"
README_FILE = ROOT / "README.md"
CHANGES_MD_FILE = ROOT / "CHANGES.md"
VERSION_FILE = ROOT / "VERSION"
CHANGELOG_FILE = ROOT / "CHANGELOG.md"

PT_TZ = ZoneInfo("America/Los_Angeles")
NEW_BADGE_DAYS = 7
MAX_SHOPIFY_PAGES = 3
FETCH_DELAY_SEC = 0.35

CATEGORIES = [
    "Carbon Fiber",
    "Exhaust (3\" Cat-Back)",
    "Exterior & Aero",
    "Visual & Lighting",
    "Interior",
    "Suspension & Brakes",
    "Cooling & Fueling",
    "Tuning & Drivetrain",
]

CATEGORY_EMOJI = {
    "Carbon Fiber": "🖤",
    "Exhaust (3\" Cat-Back)": "🔊",
    "Exterior & Aero": "🏎️",
    "Visual & Lighting": "✨",
    "Interior": "🪑",
    "Suspension & Brakes": "🛞",
    "Cooling & Fueling": "❄️",
    "Tuning & Drivetrain": "⚡",
}

EXCLUDE_6MT_RE = re.compile(
    r"(?:\b(?:clutch|flywheel|slave cylinder|csc delete|throwout|short shifter|"
    r"manual only|6mt only|6-speed manual|manual trans|"
    r"carbon fiber driveshaft|carbon driveshaft|shift boot|shift knob)\b|\(manual\))",
    re.IGNORECASE,
)

EXCLUDE_INTAKES_RE = re.compile(
    r"\b(cold air intake|cold air|air intake|air intakes|short ram|ram air|"
    r"air cleaner|air filter|air filters|oe filter|drop-in filter|panel filter|"
    r"pro 5r|pro dry s|modular intake|modular intakes|performance intake|"
    r"intake conversion|intake kit|intake system|intake tube|intake pipe|"
    r"inlet duct|16576rzcai)\b",
    re.IGNORECASE,
)

EXCLUDE_DOWNPIPES_RE = re.compile(
    r"\b(downpipe|downpipes|down pipe|down pipes|upper dp|lower dp)\b",
    re.IGNORECASE,
)

EXCLUDE_MERCH_RE = re.compile(
    r"\b(t-shirt|t shirt|hoodie|sweatshirt|hat\b|beanie|key chain|keychain|"
    r"decal|sticker|gift card|license plate frame|care package|apparel|"
    r"poster|lanyard|tumbler|mug)\b",
    re.IGNORECASE,
)

EXHAUST_RE = re.compile(
    r"(exhaust|catback|cat-back|axleback|axle-back|midpipe|mid-pipe|"
    r"y-pipe|y-back|muffler|resonator|turn down|turndown)",
    re.IGNORECASE,
)

NON_CATBACK_EXHAUST_RE = re.compile(
    r"\b(axleback|axle-back|axle back|midpipe|mid-pipe|mid pipe|y-pipe|y pipe|"
    r"y-back|y back|muffler delete|turn down|turndown|dumps?\b|conversion kit|"
    r"exhaust tip|exhaust hanger|exhaust gasket|exhaust clamp)\b",
    re.IGNORECASE,
)

# Non-3" piping diameters (explicitly avoiding tip sizes like "5in OD tips" or "4.5in tip")
NON_3IN_PIPING_RE = re.compile(
    r"(?:(?<!\d)(?:2\.25|2\.5|2-1/2|3\.5|4(?:\.0)?)\s*(?:\"|\u201d|\u2033|in\.?\b|-?inch\b)(?!\s*(?:od\s*)?(?:dual\s*)?(?:slash|rolled|burnt|carbon|stainless|black|chrome|titanium|exhaust)?\s*tips?\b))"
    r"|\b(?:60(?:\.5)?|63(?:\.5)?|65|70|80|89|102)\s*mm\b",
    re.IGNORECASE,
)

THREE_INCH_PIPING_RE = re.compile(
    r"(?:(?<!\d)(?<!\.)3(?:\.0)?\s*(?:\"|\u201d|\u2033|in\.?\b|-?inch\b)(?!\s*(?:l\b|liter|od\s*tip|tip|tips))|\b76(?:\.2)?\s*mm\b)",
    re.IGNORECASE,
)

VERIFIED_3IN_CATBACK_RE = re.compile(
    r"(awe\s+(?:tuning\s+)?.*(?:touring|track)\s+edition\s+cat-?back|"
    r"valvetronic\s+designs\s+shuto|"
    r"isr\s+(?:performance\s+)?(?:exhaust\s+.*)?gt\s+single)",
    re.IGNORECASE,
)

CARBON_FIBER_RE = re.compile(
    r"(carbon fiber|dry carbon|forged carbon|carbon creations|seibon|"
    r"carbon\s+(hood|trunk|wing|spoiler|duckbill|lip|diffuser|skirt|fender|"
    r"mirror|steering|paddle|trim|cover|brace|grill|grille|air guide|engine|"
    r"radiator|inlet|panel|dash|door|shift|gauge|ac switch|pillar|roof))",
    re.IGNORECASE,
)

MENTIONS_RZ34_RE = re.compile(
    r"(202[2-7]\+?\s*(?:-|\s*to\s*)?\s*(?:202[3-7]\s*)?nissan\s*(?:400)?z|\brz34\b|\b400z\b|\bvr30ddtt\b|"
    r"nissan\s*z\s*\(?202[2-7]|23\+\s*nissan\s*z|nissan\s*z\s*magnetic|nissan\s*z\s*carbon|"
    r"nissan\s*z\s*steering|nissan\s*z\s*floor|nissan\s*z\s*seat|fairlady\s*z\s*rz34)",
    re.IGNORECASE,
)

OLD_NISSAN_ONLY_RE = re.compile(
    r"\b(370z|350z|300zx|gt-r|r35|frontier|altima|sentra|maxima|titan|rogue|pathfinder|qx50|qx55|qx60|qx80|q70|g37|g35|fx35|fx45)\b",
    re.IGNORECASE,
)

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def strip_html(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", str(html or "")).strip()


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")


def normalize_key(vendor: str, name: str) -> str:
    return f"{slugify(vendor)}::{slugify(name)}"


def get_version() -> str:
    if VERSION_FILE.exists():
        raw = VERSION_FILE.read_text(encoding="utf-8").strip()
        if raw:
            return raw if raw.startswith("v") else f"v{raw}"
    return "v1.0.0"


def get_recent_release_notes(max_versions: int = 3) -> list[str]:
    """Extract the top N versioned release sections from CHANGELOG.md for embedding in README.md."""
    if not CHANGELOG_FILE.exists():
        return []
    text = CHANGELOG_FILE.read_text(encoding="utf-8")
    sections = re.split(r"(?m)^(?=## \[v)", text)
    releases = [s.strip() for s in sections if s.strip().startswith("## [v")]
    out: list[str] = []
    for sec in releases[:max_versions]:
        # Remove trailing horizontal rules and demote headings by one level so they nest cleanly in README
        cleaned = re.sub(r"\n---\s*$", "", sec).strip()
        cleaned = re.sub(r"(?m)^### ", "#### ", cleaned)
        cleaned = re.sub(r"(?m)^## ", "### ", cleaned)
        out.append(cleaned)
    return out


def md_escape(text: str) -> str:
    return str(text or "").replace("|", "\\|").replace("\n", " ").strip()


def fmt_money(val: float | None) -> str:
    if val is None or val <= 0:
        return "—"
    return f"${val:,.2f}"


def days_between(date_a: str, date_b: str) -> int:
    try:
        da = datetime.strptime(date_a[:10], "%Y-%m-%d")
        db = datetime.strptime(date_b[:10], "%Y-%m-%d")
        return (db - da).days
    except Exception:
        return 999


def is_valid_3in_catback(title: str, product_type: str, tags: list[str], body_html: str = "") -> bool:
    tags_str = " ".join(str(t) for t in (tags or []))
    header = f"{title} {product_type} {tags_str}"
    body_text = strip_html(body_html)

    # Reject axle-backs, midpipes, y-pipes, conversion kits, muffler deletes, turn downs, etc.
    if NON_CATBACK_EXHAUST_RE.search(title) or NON_CATBACK_EXHAUST_RE.search(product_type):
        return False

    # Reject any non-3" piping explicitly stated in the title (e.g., 2.5", 4", 70mm, 3.5")
    if NON_3IN_PIPING_RE.search(title):
        return False

    # Verified known 3" RZ34 cat-back systems whose titles omit "3 inch"
    if VERIFIED_3IN_CATBACK_RE.search(title):
        return True

    # Reject if body explicitly specifies 2.5" / 70mm / 3.5" / 4" piping without 3"
    if re.search(r"\b(2\.5|2-1/2|3\.5|4\.0?)\s*(?:\"|\u201d|in\.?|inch)\s*(?:mandrel[- ]bent\s*)?(?:main\s*)?(?:piping|tubing|pipe|diameter)", body_text, re.I):
        return False
    if re.search(r"\b(60\.5|65|70|80)\s*mm\b", body_text, re.I) and not THREE_INCH_PIPING_RE.search(title):
        return False

    # Must be a cat-back / full exhaust system AND explicitly confirm 3-inch piping in title or description
    is_catback_or_full = bool(
        re.search(r"(cat-?back|dual\s+(?:exit\s+)?exhaust|single\s+(?:exit\s+)?exhaust|exhaust\s+system)", header, re.I)
    )
    has_3in = bool(THREE_INCH_PIPING_RE.search(title)) or bool(
        re.search(r"\b3(?:\.0)?\s*(?:\"|\u201d|in\.?|inch|-inch)\s*(?:mandrel[- ]bent\s*)?(?:t-?304\s*)?(?:stainless\s*)?(?:dual\s*)?(?:main\s*)?(?:piping|tubing|pipe|cat-?back|exhaust|diameter)", body_text, re.I)
    )
    return is_catback_or_full and has_3in


def is_compatible_9at(
    title: str,
    product_type: str,
    tags: list[str],
    filter_mode: str,
    default_category: str = "Auto-Detect",
    body_html: str = "",
) -> bool:
    tags_str = " ".join(str(t) for t in (tags or []))
    combined = f"{title} {product_type} {tags_str}"

    if EXCLUDE_6MT_RE.search(combined):
        return False
    if EXCLUDE_INTAKES_RE.search(combined):
        return False
    if EXCLUDE_DOWNPIPES_RE.search(combined):
        return False
    if EXCLUDE_MERCH_RE.search(title):
        return False

    # For any exhaust product, ONLY allow 3-inch cat-back exhausts
    is_exhaust = (
        default_category in ("Exhaust", "Exhaust (3\" Cat-Back)")
        or bool(EXHAUST_RE.search(title))
        or bool(EXHAUST_RE.search(product_type))
    )
    if is_exhaust and not is_valid_3in_catback(title, product_type, tags, body_html):
        return False

    if filter_mode == "keyword":
        mentions_new_z = bool(MENTIONS_RZ34_RE.search(title))
        old_only = bool(OLD_NISSAN_ONLY_RE.search(title)) and not bool(
            re.search(r"(\brz34\b|\b400z\b|\bvr30ddtt\b|202[3-7]\+?\s*nissan\s*z|23\+\s*nissan\s*z)", title, re.IGNORECASE)
        )
        if not mentions_new_z or old_only:
            return False

    return True


def resolve_category(default_category: str, title: str, product_type: str, tags: list[str]) -> str:
    text = f"{title} {product_type} {' '.join(str(t) for t in (tags or []))}".lower()

    # Route carbon fiber parts into Carbon Fiber (except exhausts that only have CF tips)
    if CARBON_FIBER_RE.search(title) and not EXHAUST_RE.search(title):
        return "Carbon Fiber"

    if default_category in ("Exhaust", "Exhaust (3\" Cat-Back)"):
        return "Exhaust (3\" Cat-Back)"

    if default_category and default_category != "Auto-Detect" and default_category in CATEGORIES:
        return default_category

    if EXHAUST_RE.search(text):
        return "Exhaust (3\" Cat-Back)"
    if re.search(
        r"(paddle shifter|steering wheel|floor mat|dash pad|gauge cluster|"
        r"ac switch|interior|seat bracket|seat cover|harness bar|door sill|"
        r"meter hood|pedal|armrest|console)",
        text,
    ):
        return "Interior"
    if re.search(
        r"(headlight|tail light|taillight|fog light|sidemarker|lighting|dress-up|"
        r"engine cover|radiator cover|radiator air guide|hardware kit|"
        r"titanium.*bolt|emblem|badge|door handle)",
        text,
    ):
        return "Visual & Lighting"
    if re.search(
        r"(coilover|lowering spring|sway bar|strut.*brace|strut bar|control arm|"
        r"camber|toe arm|wheel spacer|brake|rotor|caliper|bushing|subframe|"
        r"tie bar|w-brace|chassis brace|end link)",
        text,
    ):
        return "Suspension & Brakes"
    if re.search(
        r"(intercooler|heat exchanger|radiator(?!.*cover)|catch can|fuel pump|"
        r"injector|flex fuel|port injection|fuel filter|methanol|oil cooler|"
        r"trans cooler|fuel rail)",
        text,
    ):
        return "Cooling & Fueling"
    if re.search(
        r"(ecutek|tuner|tuning|jb4|trucontrol|hotbox|turbocharger|blow off|\bbov\b|"
        r"wastegate|throttle controller|differential cooler|motor mount|oil pan|"
        r"reflex\+|ignition coil|spark plug|sensor|camshaft|head gasket|valve spring)",
        text,
    ):
        return "Tuning & Drivetrain"
    return "Exterior & Aero"


def build_fitment_note(title: str, tags: list[str]) -> str:
    combined = f"{title} {' '.join(str(t) for t in (tags or []))}".lower()
    if re.search(r"(paddle|\(auto\)|\b9at\b|automatic)", combined):
        return "2023-2025 RZ34 • 9AT Automatic Specific"
    if "nismo only" in combined:
        return "Check Fitment (May be NISMO Trim Only)"
    if "backorder" in combined:
        return "2023-2025 RZ34 (9AT & 6MT) • Backorder"
    return "2023-2025 RZ34 (9AT & 6MT)"


def http_get(url: str, accept: str = "application/json", timeout: int = 20) -> tuple[int, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": accept,
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        raise RuntimeError(str(e)) from e


def fetch_shopify_collection(base_url: str) -> list[dict[str, Any]]:
    products: list[dict[str, Any]] = []
    for page in range(1, MAX_SHOPIFY_PAGES + 1):
        sep = "&" if "?" in base_url else "?"
        url = f"{base_url}{sep}page={page}"
        code, body = http_get(url, accept="application/json")
        if code != 200:
            if page == 1:
                raise RuntimeError(f"HTTP {code}")
            break
        data = json.loads(body)
        batch = data.get("products", [])
        if not batch:
            break
        products.extend(batch)
        if len(batch) < 250:
            break
        time.sleep(0.2)
    return products


def extract_shopify_prices(product: dict[str, Any]) -> dict[str, Any] | None:
    variants = product.get("variants") or []
    if not variants:
        return None
    avail = [v for v in variants if v.get("available") is not False]
    pool = avail if avail else variants
    best: dict[str, Any] | None = None
    for v in pool:
        try:
            price = float(v.get("price") or 0)
        except (TypeError, ValueError):
            price = 0.0
        try:
            cmp_price = float(v.get("compare_at_price") or 0)
        except (TypeError, ValueError):
            cmp_price = 0.0
        if price <= 0:
            continue
        if best is None or price < best["current_price"]:
            best = {
                "current_price": round(price, 2),
                "compare_at_price": round(cmp_price, 2),
                "in_stock": len(avail) > 0,
            }
    return best


def fetch_json_ld_price(url: str) -> float | None:
    code, html = http_get(url, accept="text/html,application/xhtml+xml")
    if code != 200 or not html:
        return None
    blocks = re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    for raw in blocks:
        try:
            obj = json.loads(raw.strip())
        except Exception:
            continue
        nodes = obj if isinstance(obj, list) else (obj.get("@graph") or [obj])
        for node in nodes:
            if not isinstance(node, dict):
                continue
            ntype = str(node.get("@type", "")).lower()
            if "product" in ntype and node.get("offers"):
                offers = node["offers"]
                offer = offers[0] if isinstance(offers, list) else offers
                if isinstance(offer, dict):
                    raw_p = offer.get("price") or offer.get("lowPrice")
                    try:
                        val = float(str(raw_p).replace(",", ""))
                        if val > 0:
                            return round(val, 2)
                    except (TypeError, ValueError):
                        pass
    return None


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_csv(items: list[dict[str, Any]]) -> None:
    fieldnames = [
        "category",
        "status",
        "name",
        "brand",
        "vendor",
        "current_price",
        "regular_price",
        "discount_amount",
        "discount_pct",
        "callout",
        "fitment",
        "first_seen",
        "last_checked",
        "url",
        "source_key",
    ]
    CSV_FILE.parent.mkdir(parents=True, exist_ok=True)
    with CSV_FILE.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for item in items:
            cur = float(item.get("current_price") or 0)
            reg = float(item.get("regular_price") or cur)
            disc_amt = round(reg - cur, 2) if reg > cur else 0.0
            disc_pct = round((disc_amt / reg) * 100, 1) if reg > cur and reg > 0 else 0.0
            writer.writerow(
                {
                    "category": item.get("category", ""),
                    "status": item.get("status", ""),
                    "name": item.get("name", ""),
                    "brand": item.get("brand", ""),
                    "vendor": item.get("vendor", ""),
                    "current_price": f"{cur:.2f}",
                    "regular_price": f"{reg:.2f}",
                    "discount_amount": f"{disc_amt:.2f}",
                    "discount_pct": f"{disc_pct:.1f}%",
                    "callout": item.get("callout", ""),
                    "fitment": item.get("fitment", ""),
                    "first_seen": item.get("first_seen", ""),
                    "last_checked": item.get("last_checked", ""),
                    "url": item.get("url", ""),
                    "source_key": item.get("source_key", ""),
                }
            )


def discount_metrics(item: dict[str, Any]) -> tuple[float, float]:
    cur = float(item.get("current_price") or 0)
    reg = float(item.get("regular_price") or cur)
    if reg > cur > 0:
        amt = round(reg - cur, 2)
        pct = (amt / reg) * 100.0
        return amt, pct
    return 0.0, 0.0


def anchor_slug(category: str) -> str:
    return re.sub(r"[^a-z0-9 -]", "", category.lower()).replace(" ", "-")


def render_readme(
    items: list[dict[str, Any]],
    changes: list[dict[str, Any]],
    source_statuses: list[dict[str, Any]],
    timestamp_pt: str,
) -> str:
    active_sales = [
        it for it in items if ("SALE" in it["status"] or "DROP" in it["status"])
    ]
    active_sales.sort(key=lambda x: (discount_metrics(x)[1], discount_metrics(x)[0]), reverse=True)

    new_items = [it for it in items if "NEW" in it["status"]]
    price_drops = [it for it in items if "DROP" in it["status"]]

    max_pct = max((discount_metrics(it)[1] for it in items), default=0.0)
    max_amt = max((discount_metrics(it)[0] for it in items), default=0.0)

    version = get_version()
    lines: list[str] = []
    lines.append(f"# 🏎️ 2025 Nissan Z Performance (9AT) — Daily Parts & Deals Tracker (`{version}`)")
    lines.append("")
    lines.append(
        "> Automated daily **8:00 AM Pacific** webcheck for **2025 Nissan Z Performance (RZ34 • 9-Speed Automatic)** "
        "aftermarket parts — categorized by type (including **Carbon Fiber** and **3\" Cat-Back Exhausts only**), filtered to exclude intakes, downpipes, non-3\"/non-catback exhausts, and 6MT-only parts, with **sales, discounts, and price drops called out**."
    )
    lines.append("")
    lines.append(
        f"**Version:** [`{version}`](CHANGELOG.md) · "
        f"**Last Updated:** `{timestamp_pt}` · "
        f"[🏷️ Release Notes](CHANGELOG.md) · "
        f"[📜 Deals & Price Log](CHANGES.md) · "
        f"[📊 Download CSV](data/catalog.csv) · "
        f"[⚙️ Tracked Vendors](sources.json)"
    )
    lines.append("")

    # Summary KPI table
    lines.append("| Total Tracked Parts | 🔥 Active Sales / Discounts | 🆕 New (Last 7d) | ⬇️ Price Drops | Best Discount | Top Savings |")
    lines.append("| :---: | :---: | :---: | :---: | :---: | :---: |")
    lines.append(
        f"| **{len(items)}** | **{len(active_sales)}** | **{len(new_items)}** | "
        f"**{len(price_drops)}** | **{max_pct:.0f}% OFF** | **{fmt_money(max_amt)}** |"
    )
    lines.append("")

    # Quick Category Jump Links
    nav_links = []
    for cat in CATEGORIES:
        cnt = sum(1 for it in items if it["category"] == cat)
        sale_cnt = sum(
            1 for it in items if it["category"] == cat and ("SALE" in it["status"] or "DROP" in it["status"])
        )
        badge = f" ({cnt} · 🔥{sale_cnt})" if sale_cnt else f" ({cnt})"
        nav_links.append(f"[{CATEGORY_EMOJI.get(cat, '')} {cat}{badge}](#{anchor_slug(CATEGORY_EMOJI.get(cat, '') + ' ' + cat)})")
    lines.append("**Jump to Category:** " + " · ".join(nav_links))
    lines.append("")

    # Recent Changes / Alerts (last 10)
    if changes:
        lines.append("## 🚨 Latest New Arrivals, Sales & Price Drops")
        lines.append("")
        lines.append("| Date | Event | Category | Product | Vendor | Price | Details |")
        lines.append("| :--- | :---: | :--- | :--- | :--- | ---: | :--- |")
        for ev in changes[:12]:
            name_link = f"[{md_escape(ev['name'])}]({ev['url']})" if ev.get("url") else md_escape(ev["name"])
            price_str = fmt_money(ev.get("new_price"))
            if ev.get("old_price") and float(ev["old_price"]) > float(ev.get("new_price") or 0):
                price_str = f"**{price_str}** ~~{fmt_money(ev['old_price'])}~~"
            lines.append(
                f"| {ev['date']} | {ev['event_type']} | {md_escape(ev['category'])} | "
                f"{name_link} | {md_escape(ev['vendor'])} | {price_str} | {md_escape(ev['details'])} |"
            )
        lines.append("")
        lines.append("_[View full history in CHANGES.md →](CHANGES.md)_")
        lines.append("")

    # Active Sales & Discounts Callout (Grouped by Category)
    lines.append("## 🔥 Active Sales, Discounts & Price Drops")
    lines.append("")
    if active_sales:
        deal_nav = []
        sales_by_cat: list[tuple[str, list[dict[str, Any]]]] = []
        for cat in CATEGORIES:
            cat_sales = [it for it in active_sales if it["category"] == cat]
            if not cat_sales:
                continue
            cat_sales.sort(
                key=lambda x: (
                    0 if "DROP" in x["status"] else 1,
                    -discount_metrics(x)[1],
                    -discount_metrics(x)[0],
                    x["name"].lower(),
                )
            )
            sales_by_cat.append((cat, cat_sales))
            emoji = CATEGORY_EMOJI.get(cat, "")
            heading_text = f"{emoji} {cat} Deals ({len(cat_sales)})"
            deal_nav.append(f"[{emoji} {cat} ({len(cat_sales)})](#{anchor_slug(heading_text)})")

        lines.append("**Jump to Deals:** " + " · ".join(deal_nav))
        lines.append("")

        for cat, cat_sales in sales_by_cat:
            emoji = CATEGORY_EMOJI.get(cat, "")
            lines.append(f"### {emoji} {cat} Deals ({len(cat_sales)})")
            lines.append("")
            lines.append("| Status | Product | Vendor | Sale Price | Regular | Savings | Callout |")
            lines.append("| :---: | :--- | :--- | ---: | ---: | :---: | :--- |")
            for it in cat_sales:
                amt, pct = discount_metrics(it)
                savings_str = f"**-{pct:.0f}%** ({fmt_money(amt)})" if amt > 0 else "On Sale"
                name_link = f"[{md_escape(it['name'])}]({it['url']})"
                lines.append(
                    f"| {it['status']} | {name_link} | "
                    f"{md_escape(it['vendor'])} | **{fmt_money(it['current_price'])}** | "
                    f"{fmt_money(it['regular_price'])} | {savings_str} | {md_escape(it['callout'])} |"
                )
            lines.append("")
    else:
        lines.append("_No active discounts detected on the latest check._")
        lines.append("")

    # Categorized Full Catalog
    lines.append("---")
    lines.append("")
    lines.append("## 📦 Full Categorized Catalog (2025 Nissan Z Performance • 9AT)")
    lines.append("")

    for cat in CATEGORIES:
        cat_items = [it for it in items if it["category"] == cat]
        emoji = CATEGORY_EMOJI.get(cat, "")
        lines.append(f"### {emoji} {cat}")
        lines.append("")
        if not cat_items:
            lines.append("_No products tracked in this category yet._")
            lines.append("")
            continue
        lines.append("| Status | Product | Brand / Vendor | Price | Regular | Discount / Callout | 9AT Fitment Notes | First Seen |")
        lines.append("| :---: | :--- | :--- | ---: | ---: | :--- | :--- | :---: |")
        for it in cat_items:
            amt, pct = discount_metrics(it)
            price_md = f"**{fmt_money(it['current_price'])}**" if amt > 0 else fmt_money(it["current_price"])
            reg_md = f"~~{fmt_money(it['regular_price'])}~~" if amt > 0 else fmt_money(it["regular_price"])
            brand_vendor = (
                md_escape(it["vendor"])
                if it["brand"].lower() == it["vendor"].lower()
                else f"{md_escape(it['brand'])} ({md_escape(it['vendor'])})"
            )
            name_link = f"[{md_escape(it['name'])}]({it['url']})"
            lines.append(
                f"| {it['status']} | {name_link} | {brand_vendor} | {price_md} | {reg_md} | "
                f"{md_escape(it['callout'])} | {md_escape(it['fitment'])} | {it['first_seen']} |"
            )
        lines.append("")

    # Tracker Updates & Release Notes Section
    recent_notes = get_recent_release_notes(max_versions=3)
    if recent_notes:
        lines.append("---")
        lines.append("")
        lines.append(f"## 🏷️ Updates & Release Notes (`{version}`)")
        lines.append("")
        lines.append(f"_Showing the latest {len(recent_notes)} releases. [View complete version history in CHANGELOG.md →](CHANGELOG.md)_")
        lines.append("")
        for note in recent_notes:
            lines.append(note)
            lines.append("")

    # Vendor Check Status Footer
    lines.append("---")
    lines.append("")
    lines.append("<details>")
    lines.append("<summary><strong>📡 Tracked Vendor Feed Status (Click to expand)</strong></summary>")
    lines.append("")
    lines.append("| Vendor | Feed Type | Default Category | Status | Items Checked |")
    lines.append("| :--- | :--- | :--- | :--- | :---: |")
    for st in source_statuses:
        lines.append(
            f"| {md_escape(st['vendor'])} | `{st['feed_type']}` | {md_escape(st['default_category'])} | "
            f"{md_escape(st['status'])} | {st['items']} |"
        )
    lines.append("")
    lines.append("</details>")
    lines.append("")
    return "\n".join(lines)


def render_changes_md(changes: list[dict[str, Any]], timestamp_pt: str) -> str:
    version = get_version()
    lines = [
        f"# 📜 2025 Nissan Z Performance (9AT) — Deals & New Arrivals Log (`{version}`)",
        "",
        f"_Tracker Version: [`{version}`](CHANGELOG.md) · Last updated: `{timestamp_pt}` · [← Back to Main Catalog](README.md) · [🏷️ Release Notes](CHANGELOG.md)_",
        "",
    ]
    if not changes:
        lines.append("_No events logged yet._")
        return "\n".join(lines) + "\n"

    lines.append("| Date | Event | Category | Product | Vendor | Old / Regular | New / Sale | Details |")
    lines.append("| :--- | :---: | :--- | :--- | :--- | ---: | ---: | :--- |")
    for ev in changes[:300]:
        name_link = f"[{md_escape(ev['name'])}]({ev['url']})" if ev.get("url") else md_escape(ev["name"])
        lines.append(
            f"| {ev['date']} | {ev['event_type']} | {md_escape(ev['category'])} | "
            f"{name_link} | {md_escape(ev['vendor'])} | {fmt_money(ev.get('old_price'))} | "
            f"**{fmt_money(ev.get('new_price'))}** | {md_escape(ev['details'])} |"
        )
    lines.append("")
    return "\n".join(lines)


def sort_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cat_order = {c: i for i, c in enumerate(CATEGORIES)}

    def key_fn(it: dict[str, Any]) -> tuple:
        c_idx = cat_order.get(it["category"], 99)
        is_drop = 0 if "DROP" in it["status"] else 1
        is_sale = 0 if "SALE" in it["status"] else 1
        is_new = 0 if "NEW" in it["status"] else 1
        _, pct = discount_metrics(it)
        return (c_idx, is_drop, is_sale, is_new, -round(pct, 2), it["name"].lower())

    return sorted(items, key=key_fn)


def main() -> int:
    parser = argparse.ArgumentParser(description="Daily 2025 Nissan Z Performance (9AT) webcheck")
    parser.add_argument(
        "--only-at-pt-hour",
        type=int,
        default=None,
        help="Only run if current Pacific Time hour is >= target hour and not yet run today (handles PST/PDT automatically).",
    )
    parser.add_argument(
        "--render-only",
        action="store_true",
        help="Skip live network fetches and only regenerate README.md, CHANGES.md, and catalog.csv from saved data.",
    )
    args = parser.parse_args()

    now_pt = datetime.now(PT_TZ)
    today_str = now_pt.strftime("%Y-%m-%d")
    timestamp_pt = now_pt.strftime("%Y-%m-%d %I:%M %p %Z")

    run_log: list[dict[str, Any]] = load_json(RUN_LOG_FILE, [])

    # DST-safe once-per-day guard for scheduled GitHub Actions runs
    if args.only_at_pt_hour is not None:
        already_ran_today = any(
            entry.get("date_pt") == today_str and entry.get("trigger") == "scheduled"
            for entry in run_log
        )
        if already_ran_today:
            print(f"Already completed scheduled check for {today_str} PT. Skipping duplicate DST slot.")
            return 0
        if now_pt.hour < args.only_at_pt_hour:
            print(
                f"Current PT time is {timestamp_pt} (before {args.only_at_pt_hour}:00 PT). "
                "Waiting for the next UTC cron slot."
            )
            return 0

    sources: list[dict[str, Any]] = load_json(SOURCES_FILE, [])
    catalog: list[dict[str, Any]] = load_json(CATALOG_FILE, [])
    changes: list[dict[str, Any]] = load_json(CHANGES_FILE, [])

    by_key: dict[str, dict[str, Any]] = {}
    by_norm: dict[str, dict[str, Any]] = {}
    for item in catalog:
        by_key[item["source_key"].lower()] = item
        by_norm[normalize_key(item["vendor"], item["name"])] = item

    source_statuses: list[dict[str, Any]] = []
    new_events: list[dict[str, Any]] = []
    products_scanned = 0
    new_products = 0
    price_drops = 0
    errors: list[str] = []

    if not args.render_only:
        for src in sources:
            if not src.get("enabled", True):
                continue
            vendor = src["vendor"]
            feed_type = src["feed_type"]
            default_cat = src.get("default_category", "Auto-Detect")
            url = src["url"]
            filter_mode = src.get("filter_mode", "collection")

            if feed_type == "shopify_json":
                try:
                    raw_products = fetch_shopify_collection(url)
                    parsed_origin = urllib.parse.urlparse(url)
                    origin = f"{parsed_origin.scheme}://{parsed_origin.netloc}"
                    kept = 0

                    for prod in raw_products:
                        title = str(prod.get("title") or "").strip()
                        handle = str(prod.get("handle") or "").strip()
                        ptype = str(prod.get("product_type") or "").strip()
                        tags = prod.get("tags") or []
                        if isinstance(tags, str):
                            tags = [t.strip() for t in tags.split(",")]
                        brand = str(prod.get("vendor") or vendor).strip()

                        body_html = str(prod.get("body_html") or "")
                        if not title or not is_compatible_9at(title, ptype, tags, filter_mode, default_cat, body_html):
                            continue

                        price_info = extract_shopify_prices(prod)
                        if not price_info:
                            continue

                        kept += 1
                        products_scanned += 1
                        cur_price = price_info["current_price"]
                        cmp_price = price_info["compare_at_price"]
                        in_stock = price_info["in_stock"]
                        prod_url = f"{origin}/products/{handle}"
                        skey = f"{slugify(vendor)}::{handle}"
                        nkey = normalize_key(vendor, title)
                        category = resolve_category(default_cat, title, ptype, tags)
                        fitment = build_fitment_note(title, tags)

                        existing = by_key.get(skey.lower())
                        if existing is None:
                            cand = by_norm.get(nkey)
                            if cand is not None and (
                                "/products/" not in cand.get("url", "")
                                or cand.get("url") == prod_url
                            ):
                                existing = cand

                        if existing is None:
                            is_sale = cmp_price > cur_price + 0.5
                            reg_price = cmp_price if is_sale else cur_price
                            diff = round(reg_price - cur_price, 2) if is_sale else 0.0
                            pct = round((diff / reg_price) * 100) if is_sale and reg_price > 0 else 0

                            if not in_stock:
                                status = "Backorder / Sold Out"
                                callout = "Out of Stock / Backorder"
                            elif is_sale:
                                status = "🆕 NEW + SALE"
                                callout = f"{pct}% OFF (-${diff:,.2f}) • New Discovery"
                            else:
                                status = "🆕 NEW"
                                callout = f"New Discovery ({today_str})"

                            rec = {
                                "category": category,
                                "status": status,
                                "name": title,
                                "brand": brand,
                                "vendor": vendor,
                                "current_price": cur_price,
                                "regular_price": reg_price,
                                "lowest_price": cur_price,
                                "callout": callout,
                                "fitment": fitment,
                                "first_seen": today_str,
                                "last_checked": today_str,
                                "url": prod_url,
                                "source_key": skey,
                                "price_history": [{"date": today_str, "price": cur_price}],
                            }
                            catalog.append(rec)
                            by_key[skey.lower()] = rec
                            by_norm[nkey] = rec
                            new_products += 1

                            new_events.append(
                                {
                                    "date": today_str,
                                    "event_type": "🆕 NEW + SALE" if is_sale else "🆕 NEW ARRIVAL",
                                    "category": category,
                                    "name": title,
                                    "vendor": vendor,
                                    "old_price": reg_price,
                                    "new_price": cur_price,
                                    "details": callout,
                                    "url": prod_url,
                                }
                            )
                        else:
                            prev_price = float(existing.get("current_price") or 0)
                            prev_reg = float(existing.get("regular_price") or prev_price)
                            was_on_sale = "SALE" in existing["status"] or "DROP" in existing["status"]

                            is_drop = prev_price > 0 and cur_price < prev_price - 0.99
                            is_shopify_sale = cmp_price > cur_price + 0.5

                            if is_drop:
                                reg_price = max(cmp_price, prev_reg, prev_price)
                                drop_amt = round(prev_price - cur_price, 2)
                                total_pct = round(((reg_price - cur_price) / reg_price) * 100) if reg_price > cur_price else 0
                                existing["status"] = "⬇️ PRICE DROP"
                                existing["callout"] = (
                                    f"PRICE DROP -${drop_amt:,.2f} (was ${prev_price:,.2f})"
                                    + (f" • {total_pct}% OFF" if total_pct > 0 else "")
                                )
                                price_drops += 1
                                new_events.append(
                                    {
                                        "date": today_str,
                                        "event_type": "⬇️ PRICE DROP",
                                        "category": existing["category"],
                                        "name": existing["name"],
                                        "vendor": vendor,
                                        "old_price": prev_price,
                                        "new_price": cur_price,
                                        "details": existing["callout"],
                                        "url": prod_url,
                                    }
                                )
                            elif is_shopify_sale:
                                reg_price = cmp_price
                                diff = round(reg_price - cur_price, 2)
                                pct = round((diff / reg_price) * 100)
                                existing["status"] = "🔥 ON SALE" if in_stock else "Backorder / Sold Out"
                                existing["callout"] = f"{pct}% OFF (-${diff:,.2f})" + ("" if in_stock else " • Backorder")
                                if not was_on_sale and in_stock:
                                    new_events.append(
                                        {
                                            "date": today_str,
                                            "event_type": "🔥 NEW SALE",
                                            "category": existing["category"],
                                            "name": existing["name"],
                                            "vendor": vendor,
                                            "old_price": reg_price,
                                            "new_price": cur_price,
                                            "details": existing["callout"],
                                            "url": prod_url,
                                        }
                                    )
                            elif not in_stock:
                                reg_price = max(cur_price, cmp_price)
                                existing["status"] = "Backorder / Sold Out"
                                existing["callout"] = "Out of Stock / Backorder"
                            else:
                                reg_price = cur_price
                                age = days_between(existing.get("first_seen", today_str), today_str)
                                existing["status"] = "🆕 NEW" if age <= NEW_BADGE_DAYS else "In Stock"
                                existing["callout"] = f"Added {existing['first_seen']}" if age <= NEW_BADGE_DAYS else "—"

                            existing["current_price"] = cur_price
                            existing["regular_price"] = reg_price
                            existing["lowest_price"] = min(float(existing.get("lowest_price") or cur_price), cur_price)
                            existing["last_checked"] = today_str
                            existing["url"] = prod_url
                            existing["source_key"] = skey
                            hist = existing.setdefault("price_history", [])
                            if not hist or hist[-1].get("price") != cur_price:
                                hist.append({"date": today_str, "price": cur_price})

                    source_statuses.append(
                        {
                            "vendor": vendor,
                            "feed_type": feed_type,
                            "default_category": default_cat,
                            "status": f"✅ OK ({today_str})",
                            "items": kept,
                        }
                    )
                except Exception as exc:
                    err_msg = f"{vendor} ({default_cat}): {exc}"
                    errors.append(err_msg)
                    source_statuses.append(
                        {
                            "vendor": vendor,
                            "feed_type": feed_type,
                            "default_category": default_cat,
                            "status": f"⚠️ Skipped ({str(exc)[:45]})",
                            "items": 0,
                        }
                    )
                time.sleep(FETCH_DELAY_SEC)

            elif feed_type == "json_ld_watch":
                vendor_items = [
                    it
                    for it in catalog
                    if it["vendor"].lower() == vendor.lower()
                    and "/collections/" not in it["url"]
                    and "-c-" not in it["url"]
                ]
                ok_count = 0
                for rec in vendor_items:
                    try:
                        live_price = fetch_json_ld_price(rec["url"])
                        if live_price and live_price > 0:
                            ok_count += 1
                            products_scanned += 1
                            prev_price = float(rec.get("current_price") or 0)
                            if prev_price > 0 and live_price < prev_price - 0.99:
                                drop_amt = round(prev_price - live_price, 2)
                                rec["regular_price"] = max(float(rec.get("regular_price") or prev_price), prev_price)
                                rec["current_price"] = live_price
                                rec["status"] = "⬇️ PRICE DROP"
                                rec["callout"] = f"PRICE DROP -${drop_amt:,.2f} (was ${prev_price:,.2f})"
                                price_drops += 1
                                new_events.append(
                                    {
                                        "date": today_str,
                                        "event_type": "⬇️ PRICE DROP",
                                        "category": rec["category"],
                                        "name": rec["name"],
                                        "vendor": vendor,
                                        "old_price": prev_price,
                                        "new_price": live_price,
                                        "details": rec["callout"],
                                        "url": rec["url"],
                                    }
                                )
                            else:
                                rec["current_price"] = live_price
                            rec["last_checked"] = today_str
                            hist = rec.setdefault("price_history", [])
                            if not hist or hist[-1].get("price") != live_price:
                                hist.append({"date": today_str, "price": live_price})
                    except Exception:
                        pass
                    time.sleep(0.25)

                source_statuses.append(
                    {
                        "vendor": vendor,
                        "feed_type": feed_type,
                        "default_category": default_cat,
                        "status": f"✅ OK ({ok_count}/{len(vendor_items)} live)" if ok_count else "📌 Kept saved prices",
                        "items": len(vendor_items),
                    }
                )
    else:
        for src in sources:
            if not src.get("enabled", True):
                continue
            source_statuses.append(
                {
                    "vendor": src["vendor"],
                    "feed_type": src["feed_type"],
                    "default_category": src.get("default_category", "Auto-Detect"),
                    "status": "📌 Baseline Seeded (Awaiting Live Run)",
                    "items": sum(1 for it in catalog if it["vendor"].lower() == src["vendor"].lower()),
                }
            )

    catalog = sort_items(catalog)
    if new_events:
        changes = new_events + changes

    active_sales_count = sum(1 for it in catalog if "SALE" in it["status"] or "DROP" in it["status"])

    run_entry = {
        "timestamp_pt": timestamp_pt,
        "date_pt": today_str,
        "trigger": "scheduled" if args.only_at_pt_hour is not None else ("render_only" if args.render_only else "manual"),
        "products_total": len(catalog),
        "products_scanned": products_scanned,
        "new_products": new_products,
        "active_sales": active_sales_count,
        "price_drops": price_drops,
        "errors": errors,
    }
    run_log.append(run_entry)
    run_log = run_log[-180:]

    save_json(CATALOG_FILE, catalog)
    save_json(CHANGES_FILE, changes)
    save_json(RUN_LOG_FILE, run_log)
    write_csv(catalog)

    README_FILE.write_text(render_readme(catalog, changes, source_statuses, timestamp_pt), encoding="utf-8")
    CHANGES_MD_FILE.write_text(render_changes_md(changes, timestamp_pt), encoding="utf-8")

    print(
        f"Done! Total={len(catalog)} | Scanned={products_scanned} | "
        f"New={new_products} | ActiveSales={active_sales_count} | PriceDrops={price_drops} | Errors={len(errors)}"
    )
    if errors:
        for err in errors:
            print(f"  WARN: {err}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
