---
name: fb-commenter
description: >-
  Monitor Facebook group posts and write valuable, engagement-driving comments
  with soft CTAs. Use when the user wants to build authority in Facebook groups
  through commenting — e.g. "comment on relevant posts in my groups" or
  "start commenting campaign." Scans group feeds for posts matching 5 categories
  (lack_of_clients, marketing_questions, ai_automation, chatbot_questions,
  business_problems), generates unique LLM-powered comments with concrete
  stats and soft CTAs, and posts them using Camoufox stealth browser with
  multi-account rotation and anti-ban rate limiting.
license: MIT
compatibility: Python 3.10+, pip, internet access. Requires Camoufox browser engine.
metadata:
  author: groupparser
  version: "1.0"
---

# FB Commenter — Facebook Group Commenting Automation

## Overview

This skill monitors posts in Facebook groups and writes valuable, engagement-driving comments with soft CTAs. It uses **Camoufox** (Firefox-based, 0% detection) for browser automation, **LLM-powered comment generation** for unique responses per post, and **multi-account rotation** with anti-ban rate limiting.

### Comment categories

| Category | Description | Example triggers |
|----------|-------------|------------------|
| `lack_of_clients` | Posts about struggling to find clients | "no clients", "slow month", "losing clients" |
| `marketing_questions` | Questions about marketing strategies | "how to get clients", "marketing tips", "advertising" |
| `ai_automation` | Discussions about AI/automation tools | "AI for business", "automation", "chatbot" |
| `chatbot_questions` | Specific chatbot/live chat questions | "chat widget", "live chat", "bot" |
| `business_problems` | General business struggles | "struggling", "overwhelmed", "burned out" |

## Safety levels

| Account age | Max comments/day | Delay between comments |
|-------------|------------------|------------------------|
| New (0-30d) | 5 | 30-45 min |
| Warmed (30-90d) | 8 | 20-30 min |
| Aged (90d+) | 12 | 15-30 min |
| Trusted (1yr+) | 18 | 10-20 min |

## Quick start

```bash
# 1. Install dependencies
pip install -r fb-commenter/scripts/requirements.txt
python -m camoufox fetch

# 2. Configure accounts
cp fb-commenter/assets/config_template.json config.json
# Edit config.json: add account cookies, proxies, rate limits

# 3. Place your target groups
# Copy group-finder scored output to data/target_groups.json
# Or create manually with group URLs

# 4. Run commenter
python fb-commenter/scripts/run_commenter.py \
  --groups fb-commenter/data/target_groups.json \
  --templates fb-commenter/assets/comment_templates.md \
  --config config.json
```

## Step-by-step workflow

### Step 1 -- Prepare target groups

Use output from the `group-finder` skill (scored groups recommended) or create a JSON file manually:

```json
[
  {
    "platform": "facebook",
    "name": "Chicago Small Business Owners",
    "url": "https://facebook.com/groups/chicagosmallbiz",
    "members": 5400,
    "industry": "general",
    "liveness_score": 72.5
  }
]
```

### Step 2 -- Configure accounts

Each account needs:
- **Cookie file** -- JSON with Facebook (`c_user` + `xs`) session cookies
- **Proxy** -- dedicated residential or mobile proxy (1 proxy per account)
- **Warmup level** -- `new`, `warmed`, `aged`, or `trusted` (determines rate limits)

See `assets/config_template.json` for full configuration options.

### Step 3 -- Run the commenter

```bash
# Full run
python scripts/run_commenter.py \
  --groups data/target_groups.json \
  --templates assets/comment_templates.md \
  --config config.json

# Dry run (scan and generate comments, no posting)
python scripts/run_commenter.py \
  --groups data/target_groups.json \
  --templates assets/comment_templates.md \
  --config config.json \
  --dry-run

# Resume interrupted campaign
python scripts/run_commenter.py \
  --groups data/target_groups.json \
  --templates assets/comment_templates.md \
  --config config.json \
  --resume

# Limit comments per run
python scripts/run_commenter.py \
  --groups data/target_groups.json \
  --templates assets/comment_templates.md \
  --config config.json \
  --max-comments 5
```

### Step 4 -- Review results

Results are saved to `results/commenting_results.json`:

```json
[
  {
    "post_id": "pfbid02...",
    "post_url": "https://facebook.com/groups/chicagosmallbiz/posts/123...",
    "group_url": "https://facebook.com/groups/chicagosmallbiz",
    "group_name": "Chicago Small Business Owners",
    "account_id": "fb_commenter_1",
    "category": "lack_of_clients",
    "status": "commented",
    "comment_hash": "a1b2c3...",
    "timestamp": "2026-02-18T14:30:00Z",
    "error": null
  }
]
```

## Key anti-ban rules

1. **Max 12 comments/day per account** -- conservative limit to stay under radar
2. **15-30 min between comments** -- randomized Gaussian delay with distraction pauses
3. **Batch pattern** -- 3-4 comments, then 30-60 min rest, repeat
4. **Session warmup** -- browse feed 2-5 min before first comment
5. **Night mode** -- no commenting 11pm-7am in account timezone
6. **Account rest** -- minimum 6 hours between sessions
7. **1 proxy per account** -- consistent residential/mobile IP
8. **Human behavior** -- Bezier mouse curves, variable typing speed, random scrolling
9. **Every comment MUST be unique** -- n-gram validated, <30% overlap with previous
10. **No links, no sales jargon** -- soft CTAs only ("happy to share", "DM me")

## Comment rules

- Maximum 80 words per comment
- Include one concrete stat or fact
- Soft CTA only: "happy to share how", "DM me if curious", "anyone else deal with this?"
- Never include links or URLs
- Never say "we sell", "we offer", "our service"
- Sound like a genuine peer sharing experience, not selling
- Adapt language to match the post (English or Russian)

## Configuration

Copy and edit the template:

```bash
cp assets/config_template.json config.json
```

Key sections: `accounts`, `rate_limits`, `scanning`, `content`, `posting`, `camoufox`. See template for all options.

## Reference files

- **[Commenting strategy](references/commenting-strategy.md)** -- Anti-ban rules, comment selector strategies, Facebook comment DOM reference
- **[Comment templates](assets/comment_templates.md)** -- Template examples for all 5 categories
