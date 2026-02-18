---
name: group-poster
description: >-
  Post advertisements to Facebook groups from multiple
  accounts with anti-ban protection. Use when the user wants to distribute
  promotional content across discovered communities — e.g. "post this ad to
  all my Facebook groups." Reads group
  lists from JSON files (output of group-finder), generates unique content
  variations via LLM to avoid duplicate detection, rotates accounts with
  rate-limiting, and uses Camoufox stealth browser for zero-detection automation.
license: MIT
compatibility: Python 3.10+, pip, internet access. Requires Camoufox browser engine.
metadata:
  author: groupparser
  version: "1.0"
---

# Group Poster — Facebook Ad Distribution

## Overview

This skill posts advertisements to Facebook groups discovered by the `group-finder` skill. It uses **Camoufox** (Firefox-based, 0% detection in 2026) for browser automation, **LLM-powered content spinning** for unique variations per group, and **multi-account rotation** with anti-ban rate limiting.

## Safety levels

| Platform | Account age | Max posts/day | Delay between posts |
|----------|-------------|---------------|---------------------|
| Facebook | New (0-30d) | 3-7 | 20-30 min |
| Facebook | Warmed (30-90d) | 7-15 | 10-15 min |
| Facebook | Aged (90d+) | 15-25 | 5-10 min |
| Facebook | Trusted (1yr+) | 25-40 | 3-5 min |

## Quick start

```bash
# 1. Install dependencies
pip install -r group-poster/scripts/requirements.txt
python -m camoufox fetch

# 2. Configure accounts
cp group-poster/assets/config_template.json config.json
# Edit config.json: add account cookies, proxies, rate limits

# 3. Place your data
# Copy group-finder output to data/facebook.groups.json
# Write your ad in data/ad.md

# 4. Run poster
python group-poster/scripts/run_poster.py \
  --groups data/facebook.groups.json \
  --ad data/ad.md \
  --platform facebook \
  --config config.json
```

## Step-by-step workflow

### Step 1 — Prepare group list

Use output from the `group-finder` skill or create a JSON file manually. The file must be an array of objects with at least `url` and `platform` fields:

```json
[
  {
    "platform": "facebook",
    "name": "Chicago Dentists Network",
    "url": "https://facebook.com/groups/chicagodentists",
    "members": 2340,
    "privacy": "public"
  }
]
```

### Step 2 — Write your ad

Create `data/ad.md` with your advertisement content and guidelines for the AI agent:

```markdown
# Ad Content
Looking for a reliable dental practice management solution? ...

# Guidelines
- Tone: professional but friendly
- Always mention: free trial, 24/7 support
- Max length: 150 words
- Call to action: visit our website
```

The AI agent reads this template and generates **unique variations** for each group, tailored to that group's context. Every variation is validated for uniqueness via n-gram analysis (<30% overlap with previous posts).

### Step 3 — Configure accounts

Each account needs:
- **Cookie file** — JSON with Facebook (`c_user` + `xs`) session cookies
- **Proxy** — dedicated residential or mobile proxy (1 proxy per account)
- **Warmup level** — `new`, `warmed`, `aged`, or `trusted` (determines rate limits)

See `assets/config_template.json` for full configuration options.

### Step 4 — Run the poster

```bash
# Full run
python scripts/run_poster.py \
  --groups data/facebook.groups.json \
  --ad data/ad.md \
  --platform facebook \
  --config config.json

# Dry run (generate content only, no posting)
python scripts/run_poster.py \
  --groups data/facebook.groups.json \
  --ad data/ad.md \
  --platform facebook \
  --dry-run

# Resume interrupted campaign
python scripts/run_poster.py \
  --groups data/facebook.groups.json \
  --ad data/ad.md \
  --platform facebook \
  --resume

# Limit posts per run
python scripts/run_poster.py \
  --groups data/facebook.groups.json \
  --ad data/ad.md \
  --platform facebook \
  --max-posts 5
```

### Step 5 — Review results

Results are saved to `results/posting_results.json`:

```json
[
  {
    "group_url": "https://facebook.com/groups/chicagodentists",
    "group_name": "Chicago Dentists Network",
    "platform": "facebook",
    "account_id": "account_1",
    "status": "posted",
    "content_hash": "a1b2c3...",
    "timestamp": "2026-02-16T14:30:00Z",
    "error": null
  }
]
```

## Key anti-ban rules

1. **Every post MUST be unique** — AI-generated variations, validated via n-gram analysis
2. **Batch posting** — 3-4 posts, then 15-30 min rest, repeat
3. **Session warmup** — browse feed 2-5 min before first post
4. **Night mode** — no posting 11pm-7am in account timezone
5. **Account rest** — minimum 4-8 hours between sessions
6. **1 proxy per account** — consistent residential/mobile IP
7. **Human behavior** — Bezier mouse curves, variable typing speed, random scrolling

For full anti-ban strategies, read [references/anti-ban-posting-guide.md](references/anti-ban-posting-guide.md).

## Configuration

Copy and edit the template:

```bash
cp assets/config_template.json config.json
```

Key sections: `accounts`, `rate_limits`, `content_spinning`, `posting`, `camoufox`. See template for all options.

## Reference files

- **[Anti-ban posting guide](references/anti-ban-posting-guide.md)** — Rate limits, content uniqueness, session management, account rotation
- **[Facebook posting flow](references/facebook-posting-flow.md)** — Facebook group UI automation, DOM selectors, composer detection
