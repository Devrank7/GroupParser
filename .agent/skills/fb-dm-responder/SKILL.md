---
name: fb-dm-responder
description: AI-powered Facebook DM responder that monitors trigger words on posts and initiates Messenger conversations to book calls
license: proprietary
compatibility:
  platforms: [facebook]
  requires: [camoufox, shared/browser_manager, shared/human_simulator, shared/base_state]
---

# Facebook DM Responder

Monitors comments on your Facebook group posts for trigger words (interest signals), then initiates DM conversations via Messenger to collect website URLs, deliver AI widget demos, and book sales calls.

## Overview

The DM Responder implements a multi-step Messenger funnel:

```
Comment trigger detected
  --> Step 1: Send greeting + ask for website URL
    --> URL received --> Queue for manual demo generation
      --> Step 2: Send demo link
        --> Positive response
          --> Step 3: Book a call
```

## Quick Start

```bash
# 1. Install dependencies
pip install -r scripts/requirements.txt
python -m camoufox fetch

# 2. Copy config template
cp assets/config_template.json config.json
# Edit config.json with your account cookies and proxy

# 3. Add posts to monitor
# Edit data/monitored_posts.json with your post URLs

# 4. Scan for triggers
python scripts/run_dm_responder.py monitor

# 5. Send outreach DMs
python scripts/run_dm_responder.py respond --max-dms 5

# 6. Check for URL responses
python scripts/run_dm_responder.py check-urls

# 7. View demo queue
python scripts/run_dm_responder.py queue

# 8. Send demo links (after setting demo_url in state)
python scripts/run_dm_responder.py send-demos

# 9. Send follow-ups (24h+ no response)
python scripts/run_dm_responder.py follow-up

# 10. View pipeline stats
python scripts/run_dm_responder.py pipeline
```

## Pipeline Stages

| Stage | Description |
|-------|-------------|
| DETECTED | Trigger comment found, lead created |
| DM_STEP1 | Greeting DM sent, waiting for website URL |
| URL_RECEIVED | Lead replied with a website URL |
| AWAITING_DEMO | Queued for manual demo widget generation |
| DM_STEP2 | Demo link DM sent, waiting for feedback |
| POSITIVE | Lead responded positively to demo |
| DM_STEP3 | Call booking DM sent |
| CALL_BOOKED | Call scheduled |
| LOST | Lead went cold / unresponsive after follow-up |

## Demo Queue Workflow

1. `monitor` command detects triggers and creates leads in DETECTED stage
2. `respond` command sends Step 1 DMs, moving leads to DM_STEP1
3. `check-urls` command reads Messenger replies, extracts URLs, moves leads to AWAITING_DEMO
4. **Manual step**: Generate demo widget for each lead's website, then set `demo_url` in state
5. `send-demos` command sends Step 2 DMs with the demo link
6. After positive feedback (detected manually), advance lead to POSITIVE stage
7. `respond` or manual advancement sends Step 3 DM to book a call

## Rate Limits

| Parameter | Default | Description |
|-----------|---------|-------------|
| dm_delay_min | 300s (5min) | Minimum delay between DMs |
| dm_delay_max | 900s (15min) | Maximum delay between DMs |
| monitor_interval_min | 1800s (30min) | Minimum interval between post checks |
| monitor_interval_max | 3600s (60min) | Maximum interval between post checks |
| max_dms_per_day | 10 | Maximum DMs per day per account |
| max_followups_per_day | 3 | Maximum follow-up messages per day |

## CLI Commands

All commands accept these global options:
- `--config` — path to config.json (default: `config.json`)
- `--state-file` — path to state file (default: `results/dm_state.json`)
- `--posts-file` — path to monitored posts (default: `data/monitored_posts.json`)
- `--dry-run` — log actions without sending real DMs

### Commands

- `monitor` — scan monitored posts for new trigger comments
- `respond --max-dms N` — send Step 1 DMs to detected leads
- `check-urls` — check for URL responses in DM conversations
- `send-demos` — send demo links to leads with demo_url set
- `follow-up` — send follow-up to leads who haven't responded in 24h
- `pipeline` — show pipeline statistics (leads by stage)
- `queue` — show demo queue (leads awaiting demo generation)

## Monitored Posts Format

Add posts to `data/monitored_posts.json`:

```json
[
  {
    "post_url": "https://www.facebook.com/groups/123456/posts/789012",
    "group_url": "https://www.facebook.com/groups/123456",
    "group_name": "Dubai Dentists Network"
  }
]
```

## Configuration

Copy `assets/config_template.json` to `config.json` and fill in:

- **accounts** — Facebook account cookies and proxy
- **triggers** — trigger words in Russian and English
- **rate_limits** — delay and daily limit settings
- **followup** — follow-up timing and enable/disable
- **camoufox** — browser settings (headless, viewport)

## Reference Files

- [DM Flow Guide](references/dm-flow-guide.md) — detailed conversation flow, DO/DON'T, language detection
