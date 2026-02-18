# Anti-Ban Posting Guide — Facebook (2026)

## Facebook Group Posting

### Rate limits by account age

| Account age | Max groups/day | Delay between posts | Max actions/session |
|-------------|----------------|---------------------|---------------------|
| New (0-30d) | 3-7 | 20-30 min | 50 |
| Warmed (30-90d) | 7-15 | 10-15 min | 100 |
| Aged (90d+) | 15-25 | 5-10 min | 150 |
| Trusted (1yr+) | 25-40 | 3-5 min | 200 |

### Batch posting pattern

Post in batches of 3-4, then rest for 15-30 minutes:

```
Post 1 → [5-10 min delay] → Post 2 → [5-10 min delay] → Post 3
→ [15-30 min rest, browse feed] →
Post 4 → [5-10 min delay] → Post 5 → [5-10 min delay] → Post 6
→ [15-30 min rest] → ...
```

Use Gaussian-distributed random delays, not fixed intervals. Fixed intervals are themselves a detection signal.

### Actions that trigger bans

- Posting **identical content** across multiple groups (n-gram detection)
- Posting to 20+ groups in a single session without breaks
- Switching IPs rapidly within a session
- New accounts with heavy automation activity
- Posting at speeds faster than human typing
- Sending the same message to group admins
- Joining 20+ groups in one session
- Posting during account's timezone sleep hours (11pm-7am)

### Content uniqueness (critical)

Facebook uses **n-gram analysis** (2-grams and 3-grams) to detect duplicate content.

Rules:
- Every post MUST be genuinely unique — <30% n-gram overlap with any other post
- Use AI/LLM to generate truly different variations, not just word swaps
- Vary: sentence structure, vocabulary, length, tone, formatting
- Alternate between: text-only, text+image, text+question
- Never use the same call-to-action phrasing twice in a row
- Strip image metadata — Facebook detects duplicate images by hash

### Session management

1. **Warm up each session** — browse feed for 2-5 minutes before posting
2. **Max 200 actions per session** (page loads + clicks + posts)
3. **Rest 4-8 hours** between sessions per account
4. **Refresh cookies** every 30-60 days (before 90-day expiry)
5. **Rotate accounts** — never use one account for an entire campaign

### Account rotation strategy

Use **Least Recently Used (LRU)** rotation:
1. Sort accounts by last posting timestamp (oldest first)
2. Pick the account that has been idle the longest
3. Check it's rested (4-8 hours since last session)
4. Check daily posting limit not exceeded
5. If no account available, wait until one becomes available

### Night mode

Real users don't post at 3 AM. Enable night mode:
- No posting between 11 PM and 7 AM in the account's timezone
- If a posting run crosses midnight, pause until 7 AM
- Accounts in different timezones can cover more hours

### Proxy requirements

- **1 dedicated residential/mobile proxy per account** — never share
- **Consistent IP** — same proxy for each account across sessions
- Match proxy geo-location to account registration country
- **Never use datacenter proxies** — detected and flagged
- Mobile 4G/5G proxies have highest trust scores
- Budget: $5-15/GB residential, $20-50/GB mobile

---

## Camoufox-Specific Anti-Detection

### Why Camoufox

- Firefox-based engine-level modifications (C++ level, not JS injection)
- 0% detection on major bot-detection test suites (2026 benchmarks)
- Spoofs Canvas, WebGL, fonts, navigator properties natively
- Unique TLS fingerprint (Firefox-based JA3/JA4) — different from Chrome automation tools
- Consistent browser fingerprint per session

### Camoufox configuration

```python
from camoufox.async_api import AsyncCamoufox

async with AsyncCamoufox(headless=False) as browser:
    page = await browser.new_page()
    # Playwright-compatible API from here
```

### Human behavior simulation

Essential behaviors to emulate:

1. **Mouse movement** — Bezier curves with randomized control points, not straight lines
2. **Typing speed** — 50-300ms per keystroke with variation, occasional typos + corrections
3. **Scrolling** — variable speed with reading pauses (1-5s between scrolls)
4. **Session navigation** — visit home feed, notifications, profile before posting
5. **Distraction pauses** — 10% chance of 5-15s pause, 5% chance of 15-45s pause
6. **Click delays** — 200-800ms hesitation before clicking buttons
7. **Form interaction** — don't fill all fields instantly, take natural pauses

### TLS fingerprinting awareness

Facebook and Cloudflare use JA3/JA4 TLS fingerprinting:
- Detects automation tools before HTTP requests complete
- Camoufox produces Firefox TLS signatures (different from Chrome-based tools)
- This is a significant advantage over Playwright/Puppeteer (Chrome-based)

---

## General Best Practices

1. **Patience over speed** — 4+ weeks of warming per account before promotional use
2. **Consistency over volume** — same IP, fingerprint, timezone every session
3. **Variation over repetition** — every post genuinely unique
4. **Horizontal scaling** — more accounts at safe limits, not one account at high limits
5. **Human simulation is mandatory** — mouse, typing, scrolling, session patterns
6. **Infrastructure isolation** — each account: own browser profile, proxy, cookies
7. **Content quality** — platform AI evaluates content quality independently of automation detection
8. **Monitor and adapt** — platforms update detection continuously
