---
name: content-scheduler
description: >-
  14-day content calendar engine for Facebook and Telegram campaigns.
  Manages content type rotation (questions, case studies, videos, stats,
  polls, social proof), generates LLM prompts for each post type,
  and coordinates with group-poster and fb-commenter skills.
license: MIT
compatibility: Python 3.10+
metadata:
  author: groupparser
  version: "1.0"
---

# Content Scheduler — 14-Day Campaign Calendar

## Overview

The content-scheduler skill manages a 14-day content calendar that coordinates
posting types across Facebook groups and Telegram channels. It handles:

- **Content type rotation** — automatically cycles through questions, case studies,
  video posts, statistics, polls, and social proof across the campaign period.
- **Group distribution** — assigns specific groups to each scheduled post, ensuring
  even coverage and avoiding duplicate content in the same group.
- **LLM prompt generation** — produces ready-to-use prompts for each post type,
  customized to the target group's industry and description.
- **State tracking** — persists what has been generated and posted, supporting
  crash recovery and campaign resumption.
- **Skill coordination** — days 1-2 delegate to fb-commenter for observation,
  days 3-14 generate content for group-poster.

## Calendar Template

The 14-day calendar follows a proven engagement escalation pattern:

| Day | Post Types | Strategy |
|-----|-----------|----------|
| 1-2 | `comment_only` | Observation period — no posts, only commenting via fb-commenter. Build presence and credibility before posting. |
| 3 | `provocative_question` | First engagement post — questions drive comments and visibility. |
| 4 | `mini_case` | Case study with shock factor ("30 seconds to a working widget"). |
| 5-6 | `video_post` | Video content generates 1200% more shares than text+image combined. |
| 7 | `statistics` + `poll` | Educational content paired with interactive polls for maximum engagement. |
| 8 | `statistics` | Follow-up facts to reinforce authority. |
| 9 | `social_proof` | Results and testimonials from early interactions. |
| 10 | `mini_case` + `social_proof` | Scaling phase — mix proven formats. |
| 11 | `provocative_question` + `statistics` | Re-engage with questions, back up with data. |
| 12 | `social_proof` + `poll` | Community building — share results and ask opinions. |
| 13 | `video_post` + `mini_case` | High-impact content day. |
| 14 | `social_proof` + `statistics` | Campaign finale — summarize results and authority. |

## Post Types

1. **comment_only** — No posting, only commenting in groups (handled by fb-commenter skill). Used during the observation period (days 1-2) to build presence before posting.

2. **provocative_question** — Engagement-driving questions that make business owners think about problems they have. Includes a specific stat and ends with a question inviting comments. Max 100 words.

3. **mini_case** — Mini case studies with a shock factor. Structured as an experiment story with specific results and a soft CTA ("write 'want' in comments"). Max 150 words.

4. **video_post** — Short text to accompany screen recording videos showing AI widget generation. Builds curiosity and includes a lead-generating CTA ("write your URL"). Max 80 words.

5. **statistics** — Industry facts and statistics with engagement CTA. Lists 4-5 surprising facts with real source citations and asks readers to pick the most surprising one. Max 120 words.

6. **poll** — Quick audience polls with emoji-labeled options. Very short format focused on common pain points. Drives discussion in comments. Max 60 words.

7. **social_proof** — Results updates sharing progress from ongoing experiments. References specific outcomes with numbers and frames as genuine updates rather than advertising. Max 120 words.

## Quick Start

### Generate a full 14-day calendar

```bash
python .agent/skills/content-scheduler/scripts/run_scheduler.py \
  --groups .agent/skills/group-finder/output/scored_groups.json \
  --generate-calendar \
  --output-dir .agent/skills/content-scheduler/results
```

### View a specific day's plan

```bash
python .agent/skills/content-scheduler/scripts/run_scheduler.py \
  --groups .agent/skills/group-finder/output/scored_groups.json \
  --day 3
```

### Set a custom start date

```bash
python .agent/skills/content-scheduler/scripts/run_scheduler.py \
  --groups .agent/skills/group-finder/output/scored_groups.json \
  --generate-calendar \
  --start-date 2026-03-01
```

## Integration

### Days 1-2: fb-commenter

During the comment-only observation period, the calendar generates a list of
groups to comment in. This list is passed to the fb-commenter skill:

```bash
# Calendar generates comment_groups list for days 1-2
# fb-commenter uses this list to post comments in target groups
python .agent/skills/fb-commenter/scripts/run_commenter.py \
  --groups .agent/skills/content-scheduler/results/day_1_comment_groups.json
```

### Days 3-14: group-poster

For posting days, the calendar generates content prompts that are used with
the group-poster skill:

```bash
# Calendar generates scheduled posts with LLM prompts
# group-poster uses generated content to post in assigned groups
python .agent/skills/group-poster/scripts/run_poster.py \
  --groups .agent/skills/content-scheduler/results/day_3_posts.json \
  --platform facebook
```

### State Tracking

All days track state for resume support via `schedule_state.py`. If a campaign
is interrupted, re-running the scheduler with the same config will skip
already-completed posts and resume from where it left off.

## Configuration

Copy the config template and customize:

```bash
cp .agent/skills/content-scheduler/assets/config_template.json \
   .agent/skills/content-scheduler/config.json
```

Key settings:
- `calendar.start_date` — campaign start date (null = today)
- `calendar.posts_per_day_max` — safety limit on daily posts
- `content.language` — "auto", "en", or "ru"
- `integration.*_path` — paths to integrated skills

## Output Files

| File | Description |
|------|-------------|
| `results/content_calendar.json` | Full 14-day calendar with all scheduled posts |
| `results/schedule_state.json` | Execution state for resume support |
| `results/day_N_posts.json` | Posts for a specific day (generated on demand) |
| `results/day_N_comment_groups.json` | Groups for commenting on comment-only days |
