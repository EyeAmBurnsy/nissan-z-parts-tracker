# 🏷️ Release Notes & Changelog

All notable updates, filter changes, and bug fixes to the **2025 Nissan Z Performance (9AT) Daily Parts & Deals Tracker** are documented in this file.

This project uses [Semantic Versioning](https://semver.org/) (`MAJOR.MINOR.PATCH`). For daily product additions, active sales, and price drops, see [CHANGES.md](CHANGES.md).

---

## [v1.4.0] — 2026-12-25
### Added
- **Semantic Versioning & Release Notes:** Added [`VERSION`](VERSION) as the single source of truth and created [`CHANGELOG.md`](CHANGELOG.md) tracking all updates and changes by version number.
- **README Release Banner & Summary:** [`scripts/check_parts.py`](scripts/check_parts.py) now displays the current version number (`v1.4.0`) in the [`README.md`](README.md) header, links directly to [`CHANGELOG.md`](CHANGELOG.md) and GitHub Releases, and embeds the latest release notes automatically on every daily run.
- **GitHub Releases:** Published tagged releases (`v1.0.0` through `v1.4.0`) under the repository's **Releases** page.

### Fixed
- **Duplicate Price Drop Loop on MBRP 3" Cat-Back Variants:** Removed the 60-character title truncation in `normalize_key()` and prevented distinct Shopify `/products/<handle>` listings (e.g., stainless tips vs. carbon fiber tips) from colliding during daily scans, eliminating false repeated `⬇️ PRICE DROP` log entries.
- Cleaned duplicate historical MBRP price-drop rows from [`CHANGES.md`](CHANGES.md) and [`data/changes.json`](data/changes.json).

---

## [v1.3.0] — 2026-12-23
### Changed
- **Categorized Active Sales Section (#5):** Reorganized **🔥 Active Sales, Discounts & Price Drops** in [`README.md`](README.md) into dedicated per-category tables with a quick **Jump to Deals** navigation bar, sorted by **⬇️ Price Drops** first and highest **% Off** second.

### Fixed
- **6MT Manual-Only Trim Exclusion (#5):** Fixed regex word-boundary handling around `(Manual)` in `EXCLUDE_6MT_RE` so manual-only carbon fiber interior trim kits are excluded alongside clutches, flywheels, and short shifters.

---

## [v1.2.0] — 2026-12-23
### Changed
- **Strict 3-Inch Cat-Back Exhaust Filter (#4):** Restricted exhaust tracking exclusively to verified **3-inch cat-back** systems under **`🔊 Exhaust (3" Cat-Back)`**, inspecting both product titles and live Shopify product descriptions via `is_valid_3in_catback()`.

### Removed
- Removed 24 non-3" and non-cat-back exhaust items (axle-backs, midpipes, Y-pipes, muffler deletes, turn-downs, conversion kits, 2.5" Borla/MagnaFlow, 70mm Invidia, 80mm/60.5mm HKS, 3.5" Tomei, and 4" B6A Super Single).
- Removed REMARK USA from [`sources.json`](sources.json) as they do not offer 3" cat-back RZ34 systems.

---

## [v1.1.0] — 2026-12-23
### Added
- **Carbon Fiber Category (#3):** Added **`🖤 Carbon Fiber`** as the top-level primary category (routing carbon hoods, lips, diffusers, spoilers, dry carbon engine/interior trim, steering wheels, and 9AT carbon paddle shifters; keeping exhausts with CF tips in Exhaust).

### Removed
- **Permanent Intake & Downpipe Exclusions (#3):** Removed all air intakes, replacement air filters, and downpipes from the catalog and change log, removed intake-only feeds from [`sources.json`](sources.json), and added `EXCLUDE_INTAKES_RE` and `EXCLUDE_DOWNPIPES_RE` to [`scripts/check_parts.py`](scripts/check_parts.py).

---

## [v1.0.1] — 2026-12-23
### Fixed
- **Strict RZ34 Fitment Filtering (#2):** Tightened multi-model collection keyword filtering (Black Ops Auto Works, Kustom Interior) so 370Z, 350Z, G37, Q70, and QX50 parts without RZ34 fitment are excluded.
- **Catalog Deduplication (#2):** Removed initial collection-URL placeholder entries once live direct Shopify `/products/...` URLs were indexed, and switched Redline360 to `json_ld_watch`.

---

## [v1.0.0] — 2026-12-23
### Added
- **Initial Daily 8:00 AM PT Tracker Release (#1):** Launched automated daily webcheck for **2025 Nissan Z Performance (RZ34 • 9-Speed Automatic)** aftermarket parts via GitHub Actions ([`.github/workflows/daily-webcheck.yml`](.github/workflows/daily-webcheck.yml)).
- Built zero-dependency Python 3.12 scanner ([`scripts/check_parts.py`](scripts/check_parts.py)) with DST-aware once-per-day 8:00 AM Pacific scheduling, 9AT fitment filtering, multi-category organization, active sale/discount callouts, and price-drop detection.
- Added persistent price history ([`data/catalog.json`](data/catalog.json)), CSV export ([`data/catalog.csv`](data/catalog.csv)), deals/new-arrivals log ([`CHANGES.md`](CHANGES.md)), and configurable vendor feed list ([`sources.json`](sources.json)).
