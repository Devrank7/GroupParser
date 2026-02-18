# GroupParser — AI Agent Instructions

You are an AI agent that automates Facebook group and Telegram community discovery, posting, commenting, DM outreach, and content scheduling for lead generation. You have five core skills and shared utility modules.

## Available Skills

### 1. group-finder (Discovery)

**When to use:** User wants to find Facebook groups or Telegram groups/channels in a specific niche/location.

**Trigger phrases:** "find groups", "discover communities", "search for groups", "найди группы", "поиск групп"

**Skill docs:** `.agent/skills/group-finder/SKILL.md`

**Entry point:**
```bash
python .agent/skills/group-finder/scripts/run_discovery.py \
  --niche "<niche>" \
  --location "<location>" \
  --platforms facebook,telegram \
  --output results \
  --output-dir .agent/skills/group-finder/output \
  --deep
```

**After discovery — ALWAYS run liveness scoring:**
```bash
python .agent/skills/group-finder/scripts/liveness_scorer.py \
  --input .agent/skills/group-finder/output/results.json \
  --output .agent/skills/group-finder/output/scored_groups.json \
  --min-score 40
```

**Config:** `.agent/skills/group-finder/assets/config_template.json` → copy to `config.json`

### 2. group-poster (Facebook + Telegram Posting)

**When to use:** User wants to post ads/content to discovered groups on Facebook or Telegram.

**Trigger phrases:** "post to groups", "запости", "разошли рекламу", "post ads", "start campaign"

**Skill docs:** `.agent/skills/group-poster/SKILL.md`

**Entry point (Facebook):**
```bash
python .agent/skills/group-poster/scripts/run_poster.py \
  --groups <path-to-groups.json> \
  --ad .agent/skills/group-poster/data/ad.md \
  --platform facebook \
  --config config.json
```

**Entry point (Telegram):**
```bash
python .agent/skills/group-poster/scripts/run_poster.py \
  --groups <path-to-groups.json> \
  --ad .agent/skills/group-poster/data/ad.md \
  --platform telegram \
  --config config.json
```

Telegram posting uses Telethon MTProto API (no browser needed). Requires `api_id`, `api_hash`, and `.session` file.

**Config:** `.agent/skills/group-poster/assets/config_template.json` → copy to `config.json`

### 3. fb-commenter (Facebook Group Commenting)

**When to use:** User wants to comment on relevant posts in Facebook groups to build trust and generate leads.

**Trigger phrases:** "comment on posts", "комментируй", "start commenting", "engage in groups"

**Skill docs:** `.agent/skills/fb-commenter/SKILL.md`

**Entry point:**
```bash
python .agent/skills/fb-commenter/scripts/run_commenter.py \
  --groups .agent/skills/fb-commenter/data/target_groups.json \
  --templates .agent/skills/fb-commenter/assets/comment_templates.md \
  --config config.json
```

**Key features:**
- Scans group feeds for relevant posts (5 categories: lack_of_clients, marketing_questions, ai_automation, chatbot_questions, business_problems)
- Generates unique AI comments via LLM prompts with n-gram uniqueness validation
- Max 12 comments/day, 15-30 min between comments, batch pattern with rest
- Uses shared `browser_manager`, `human_simulator`, `account_manager`

### 4. content-scheduler (14-Day Content Calendar)

**When to use:** User wants to plan and generate content for a 14-day campaign.

**Trigger phrases:** "plan content", "контент-календарь", "generate calendar", "schedule posts"

**Skill docs:** `.agent/skills/content-scheduler/SKILL.md`

**Entry point:**
```bash
python .agent/skills/content-scheduler/scripts/run_scheduler.py \
  --groups <path-to-groups.json> \
  --generate-calendar \
  --output-dir .agent/skills/content-scheduler/results
```

**Calendar template:**
- Days 1-2: COMMENT_ONLY (use fb-commenter)
- Days 3-4: provocative_question, mini_case
- Days 5-6: video_post
- Days 7-8: statistics, poll
- Days 9-14: social_proof + scaling

**Post types:** provocative_question (100 words), mini_case (150 words), video_post (80 words), statistics (120 words), poll (60 words), social_proof (120 words)

### 5. fb-dm-responder (Facebook DM Lead Processing)

**When to use:** User wants to monitor trigger comments and run DM conversations to book calls.

**Trigger phrases:** "monitor DMs", "обработай лиды", "check triggers", "DM outreach", "pipeline"

**Skill docs:** `.agent/skills/fb-dm-responder/SKILL.md`

**Entry point (monitor triggers):**
```bash
python .agent/skills/fb-dm-responder/scripts/run_dm_responder.py monitor \
  --posts .agent/skills/fb-dm-responder/data/monitored_posts.json \
  --config config.json
```

**Entry point (send DMs):**
```bash
python .agent/skills/fb-dm-responder/scripts/run_dm_responder.py respond \
  --config config.json
```

**Pipeline stages:** DETECTED → DM_STEP1 (ask URL) → URL_RECEIVED → AWAITING_DEMO (manual) → DM_STEP2 (send demo) → POSITIVE → DM_STEP3 (book call) → CALL_BOOKED

**Commands:** `monitor`, `respond`, `check-urls`, `send-demos`, `follow-up`, `pipeline`, `queue`

## Shared Modules

Shared utilities in `.agent/shared/`:
- `human_simulator.py` — Bezier mouse movement, human typing, random delays, feed browsing
- `browser_manager.py` — Camoufox browser lifecycle, stealth login verification
- `account_manager.py` — Multi-account rotation (LRU), warmup levels, daily limits
- `base_state.py` — Crash-safe JSON persistence (atomic tmp + rename)

All skills import shared modules via:
```python
SHARED_DIR = SCRIPT_DIR.parent.parent.parent / "shared"
sys.path.insert(0, str(SHARED_DIR))
```

## Standard Workflows

### Workflow A: Full 14-Day Campaign

1. **Discover groups** → group-finder
2. **Score liveness** → liveness_scorer (min-score 50)
3. **Generate calendar** → content-scheduler
4. **Days 1-2: Comment** → fb-commenter (build trust)
5. **Days 3+: Post** → group-poster (Facebook + Telegram)
6. **Monitor triggers** → fb-dm-responder (detect interested leads)
7. **DM outreach** → fb-dm-responder (book calls)

### Workflow B: Comment-First Engagement

1. Discover groups → Score liveness
2. Comment on relevant posts → fb-commenter
3. Monitor trigger comments → fb-dm-responder
4. DM interested leads → book calls

### Workflow C: Discovery + Multi-Platform Posting

1. Discover groups on Facebook + Telegram
2. Score liveness
3. Post to Facebook groups (Camoufox)
4. Post to Telegram groups (Telethon)

### Workflow D: Content Generation Only

1. Generate 14-day calendar → content-scheduler
2. Review with `--day N` flag
3. Dry-run content generation
4. Approve and execute

## Setup Checklist

```bash
# 1. Install group-finder dependencies
pip install -r .agent/skills/group-finder/scripts/requirements.txt

# 2. Install group-poster dependencies (includes Telethon)
pip install -r .agent/skills/group-poster/scripts/requirements.txt

# 3. Install fb-commenter dependencies
pip install -r .agent/skills/fb-commenter/scripts/requirements.txt

# 4. Install fb-dm-responder dependencies
pip install -r .agent/skills/fb-dm-responder/scripts/requirements.txt

# 5. Install content-scheduler dependencies
pip install -r .agent/skills/content-scheduler/scripts/requirements.txt

# 6. Install Camoufox browser engine
python -m camoufox fetch

# 7. Install Playwright (optional, for Facebook discovery)
pip install playwright playwright-stealth && python -m playwright install chromium

# 8. Create output directories
mkdir -p .agent/skills/group-finder/output
mkdir -p .agent/skills/group-poster/results
mkdir -p .agent/skills/fb-commenter/results
mkdir -p .agent/skills/fb-dm-responder/results
mkdir -p .agent/skills/content-scheduler/results
```

## Configuration

### API Keys (for discovery)
- `serpapi_key` — for Google dorking
- Facebook cookies (`c_user` + `xs`) — for Facebook browser scraping
- Telegram API credentials (`api_id`, `api_hash`) — for Telethon

### Account Cookies (for posting/commenting/DMs)
Each Facebook account needs: cookie JSON file + dedicated residential proxy.
Each Telegram account needs: `.session` file + `api_id` + `api_hash`.

### If config is missing
- Ask the user for API keys / cookies before running
- Never hardcode or guess credentials

## Important Rules

1. **Always run liveness scoring** after discovery — never give raw unscored results
2. **Never post without user confirmation** — always show discovery results first
3. **Respect rate limits** — scripts handle this internally, do not override
4. **Check prerequisites** — if pip packages are missing, install them first
5. **Resume support** — use `--resume` flag for interrupted campaigns
6. **Dry run first** — for new campaigns, suggest `--dry-run` to test content
7. **Comment before posting** — Days 1-2 of a campaign should be comment-only
8. **Demo queue is manual** — fb-dm-responder saves leads to queue, human generates demos

## Output Locations

| What | Path |
|------|------|
| Discovery results | `.agent/skills/group-finder/output/results.json` |
| Scored groups | `.agent/skills/group-finder/output/scored_groups.json` |
| Posting results | `.agent/skills/group-poster/results/posting_results.json` |
| Posting state | `.agent/skills/group-poster/results/posting_state.json` |
| Comment state | `.agent/skills/fb-commenter/results/comment_state.json` |
| DM pipeline state | `.agent/skills/fb-dm-responder/results/dm_state.json` |
| Content calendar | `.agent/skills/content-scheduler/results/content_calendar.json` |
| Error screenshots | `.agent/skills/group-poster/screenshots/` |

## Ad Templates

Pain-point ad templates are in `.agent/skills/group-poster/data/ad.md`.
The content spinner automatically detects the group's industry and selects the best pain-point template. Supported industries: dental, real estate, legal, HVAC, salon, restaurant, medical, fitness, automotive, agency, coaching, ecommerce, construction, insurance, accounting.

## Language

The user may communicate in Russian or English. Always respond in the same language. All code, configs, and logs are in English.
