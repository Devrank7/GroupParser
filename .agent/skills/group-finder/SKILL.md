---
name: group-finder
description: >-
  Find Facebook groups and Telegram groups/channels matching a business niche and optional
  location. Use when the user wants to discover communities for marketing, outreach,
  or lead generation — e.g. "find dentist groups in Dubai" or "find business
  communities on Telegram." Covers Google dorking, Facebook search scraping,
  Telegram Telethon search, and result deduplication. Includes anti-ban
  rate-limiting and stealth measures for both platforms.
license: MIT
compatibility: Requires Python 3.10+, pip, internet access. Playwright for Facebook, Telethon for Telegram.
metadata:
  author: groupparser
  version: "2.0"
---

# Group Finder — Facebook & Telegram Community Discovery

## Overview

This skill discovers **all** Facebook groups and Telegram groups/channels that match a given business niche and optional geographic location. It uses multiple discovery channels layered for maximum coverage and minimum ban risk.

## Discovery channels (priority order)

| # | Channel | Platform | Ban risk | Coverage |
|---|---------|----------|----------|----------|
| 1 | Google dorking | Both | None | High |
| 2 | Facebook Playwright scraper | Facebook | Medium | High |
| 3 | Telegram Telethon global search | Telegram | Low | High |
| 4 | Telegram directory scraping | Telegram | None | Medium |
| 5 | Apify / third-party APIs | Both | None | Variable |

Always start with channel 1 (zero risk), then use channels 2-5 for deeper coverage.

## Quick start

```bash
# 1. Install dependencies
pip install -r group-finder/scripts/requirements.txt
pip install playwright playwright-stealth && python -m playwright install chromium
pip install telethon

# 2. Run discovery
python group-finder/scripts/run_discovery.py \
  --niche "dentist" \
  --location "Dubai, UAE" \
  --platforms facebook,telegram \
  --output results.json
```

## Step-by-step workflow

### Step 1 — Prepare search queries

Generate keyword variations for the niche. For "dentist" in "Dubai":

```
Primary:   dentist, dental, dentistry
Related:   oral health, dental practice, dental office, dental clinic
Location:  Dubai, UAE, "Dubai, UAE"
Combined:  "dentist Dubai", "dental practice Dubai", etc.
```

### Step 2 — Google dorking (safest, do first)

```bash
python scripts/google_dorker.py --niche "dentist" --location "Dubai" --platform both
```

Searches Google with:
- `site:facebook.com/groups "dentist" "Dubai"`
- `site:t.me "dentist" "Dubai"`

### Step 3 — Facebook discovery

```bash
python scripts/facebook_discoverer.py --niche "dentist" --location "Dubai" --cookies cookies.json
```

Uses Playwright + stealth plugin. Requires Facebook session cookies (`c_user` + `xs`).

### Step 4 — Telegram discovery

```bash
python scripts/telegram_discoverer.py --niche "dentist" --location "Dubai" --api-id 12345 --api-hash abc123
```

Uses Telethon userbot API:
1. **SearchGlobalRequest** — searches all public groups/channels by keyword
2. **contacts.SearchRequest** — searches public contacts/usernames
3. **Directory catalogs** — tgstat.com, neargroups.com, telegrouplinks.com

### Step 5 — Merge and deduplicate

```bash
python scripts/result_manager.py --input "*.json" --output final_results.json --format csv
```

### Step 6 — Score groups by liveness

```bash
python scripts/liveness_scorer.py --input final_results.json --output scored_groups.json --min-score 50
```

| Score | Quality | Action |
|-------|---------|--------|
| 70-100 | High-quality, alive | Priority target |
| 40-69 | Moderate | Worth posting to |
| 0-39 | Dead or bot-filled | Skip |

## Key anti-ban rules

**Facebook:** Max 1 page load per 5-10s, rotate sessions every 30-60 requests, residential proxies, max 200 searches/session.

**Telegram:** Max 30 searches/session, 30-60s delays, handle FloodWaitError, max 50 joins/day, rest 2-4 hours between runs.

For full strategies, read [references/anti-ban-guide.md](references/anti-ban-guide.md).

## Output format

```json
[
  {
    "platform": "facebook",
    "name": "Dubai Dentists Network",
    "url": "https://facebook.com/groups/dubaidentists",
    "members": 2340,
    "privacy": "public",
    "discovered_via": "google_dork",
    "niche_relevance": 0.95,
    "location_match": true
  },
  {
    "platform": "telegram",
    "name": "Dubai Business Owners",
    "url": "https://t.me/dubaibusiness",
    "username": "dubaibusiness",
    "members": 5200,
    "group_type": "supergroup",
    "discovered_via": "telethon_search",
    "niche_relevance": 0.80,
    "location_match": true
  }
]
```

## Reference files

- **[Anti-ban guide](references/anti-ban-guide.md)** — Rate limits, proxy rotation, session management
- **[Facebook methods](references/facebook-methods.md)** — Facebook discovery techniques and Playwright patterns
- **[Telegram methods](references/telegram-methods.md)** — Telegram discovery techniques and Telethon patterns
