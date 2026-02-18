# Anti-Ban Guide — Facebook & Telegram

## Facebook Anti-Ban Measures

### Rate limits

| Level | Page load interval | Requests/hour | Risk |
|-------|-------------------|---------------|------|
| Conservative | 5–10s | 30–60 | Very low |
| Moderate | 3–5s | 60–120 | Low |
| Aggressive | 1–2s | 120+ | HIGH — avoid |

**Recommended**: Conservative mode (5–10s between page loads, max 30 searches/session).

### Actions that trigger bans

- 50+ friend requests per hour
- Posting identical content across multiple groups
- Switching IPs rapidly within a session
- Mismatched browser fingerprints (User-Agent says Chrome 120 but headers say Firefox)
- New accounts with heavy automation activity
- Accessing groups at speeds faster than human scrolling
- Sending the same message to many group admins
- Joining 20+ groups in one session

### Session management

1. **Rotate between 3–5 Facebook sessions** (different accounts/cookies)
2. **Rest each session 4–8 hours** between scraping runs
3. **Track requests per session** — max 200 total actions/session
4. **Refresh cookies every 30–60 days** (before 90-day expiry)

### Cookie extraction

To get Facebook cookies (`c_user` + `xs`):

1. Open Facebook in Chrome and log in manually
2. Open DevTools → Application → Cookies → facebook.com
3. Copy values of `c_user` and `xs` cookies
4. Create a `cookies.json` file:

```json
[
  {"name": "c_user", "value": "YOUR_C_USER", "domain": ".facebook.com", "path": "/"},
  {"name": "xs", "value": "YOUR_XS", "domain": ".facebook.com", "path": "/"},
  {"name": "datr", "value": "YOUR_DATR", "domain": ".facebook.com", "path": "/"},
  {"name": "fr", "value": "YOUR_FR", "domain": ".facebook.com", "path": "/"}
]
```

Or use the browser extension **EditThisCookie** → export all facebook.com cookies to JSON.

### Proxy rotation

- **Residential rotating proxies** — best for Facebook (trusted IP ranges)
- **Mobile (4G/5G) proxies** — most trusted, rarely flagged
- Rotate proxy every 3–7 requests randomly
- Match proxy geo-location to account registration country
- Budget: $5–15/GB for residential, $20–50/GB for mobile
- Providers: Bright Data, SmartProxy, NetNut, ProxyEmpire

### Human behavior simulation

- Add random delays: base 2–7s + 10% chance of 5–15s pause + 5% chance of 15–45s pause
- Simulate mouse jitter between actions
- Scroll at varying speeds (not perfectly uniform)
- Occasionally navigate to non-target pages (home feed, notifications)
- Type queries character-by-character with random keystroke delays (50–150ms)

### Account warming (for new accounts)

| Week | Daily limits | Activities |
|------|-------------|------------|
| 1 | 2–3 likes/day | Browse feed, like posts, no friend requests |
| 2 | 5 likes, 2–3 friend requests | Comment on 1–2 posts, join 1 group |
| 3 | 5–7 friend requests, 1–2 posts | Join 2–3 groups, share 1 post |
| 4+ | 8–10 friend requests, 2–3 posts | Normal usage, can begin light scraping |

---

## Telegram Anti-Ban Measures

### Rate limits (Telethon)

| Action | Limit | Notes |
|--------|-------|-------|
| SearchGlobalRequest | 30/session | 30-60s delays between searches |
| JoinChannel | 50/day | Handle FloodWaitError |
| SendMessage | Varies by group | Respect SlowModeWaitError |

**Recommended**: Max 30 searches/session, 2-4 hour rest between runs.

### Actions that trigger FloodWait

- Joining many groups rapidly
- Sending messages to many groups in short succession
- Excessive global searches
- Rapid-fire API calls without delays

### Best practice summary

1. Handle FloodWaitError by sleeping 1.2x the required wait + jitter
2. Max 50 group joins per day
3. 30-60s delay between searches
4. 2-4 hour rest between sessions
5. Use session files (.session) for persistence
6. Never share session files between machines
