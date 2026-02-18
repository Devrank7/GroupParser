# Facebook Group Discovery — Methods Reference

## Method 1: Google Dorking (Recommended — zero ban risk)

Search Google with `site:facebook.com/groups` operator:

```
site:facebook.com/groups "dentist" "Chicago"
site:facebook.com/groups ("chiropractor" OR "chiropractic") "Chicago"
site:facebook.com/groups intitle:"real estate investors" "California"
```

### Automation approaches

**SerpAPI** ($50–250/month): Most reliable, handles CAPTCHAs.
```python
from serpapi import GoogleSearch
params = {"q": 'site:facebook.com/groups "dentist" "Chicago"', "api_key": "KEY"}
results = GoogleSearch(params).get_dict()["organic_results"]
```

**Google Custom Search API** (100 free/day, $5/1,000 extra):
```python
from googleapiclient.discovery import build
service = build("customsearch", "v1", developerKey="KEY")
results = service.cse().list(q='site:facebook.com/groups "dentist"', cx="CX_ID").execute()
```

## Method 2: Playwright + Stealth (medium ban risk)

For direct Facebook search scraping. Requires session cookies.

### Key URL pattern
```
https://www.facebook.com/search/groups/?q={query}
```

### Stealth measures (built into facebook_discoverer.py)
- `playwright-stealth` plugin patches `navigator.webdriver` and other detection signals
- Random viewport sizes, locale, timezone
- Human-like typing delays (50–150ms per keystroke)
- Random scroll speeds and mouse movements
- Session rotation after 30 searches

### Cookie requirements
Must have `c_user` (user ID) and `xs` (session token) cookies from a logged-in Facebook session.

## Method 3: mbasic.facebook.com (low ban risk)

Facebook's static HTML version — no JavaScript needed, lighter to scrape:
```
https://mbasic.facebook.com/search/groups/?q={query}
```

Limitations: Fewer results, no infinite scroll. Good for supplementary discovery.

## Method 4: Apify Managed Service (zero ban risk)

**Facebook Groups Scraper** actor on Apify ($49+/month):
```python
from apify_client import ApifyClient
client = ApifyClient("YOUR_APIFY_TOKEN")
run = client.actor("apify/facebook-groups-scraper").call(
    run_input={"searchQueries": ["dentist Chicago"], "maxGroups": 100}
)
for item in client.dataset(run["defaultDatasetId"]).iterate_items():
    print(item["name"], item["url"], item["memberCount"])
```

**Facebook Search Groups Results Scraper**: Accepts search URLs, outputs structured data.

## Method 5: Third-party data providers

| Service | Cost | Notes |
|---------|------|-------|
| Apify | $49+/mo | Managed browser scraping, handles anti-detection |
| PhantomBuster | $69–439/mo | Cloud automation, uses your cookies |
| Bright Data | Custom | Web scraping infrastructure + datasets |
| Data365.co | Custom | Social media data API |

## Facebook Graph API status (2024+)

**The Groups API was fully deprecated** in January 2024 (Graph API v19.0) and removed April 22, 2024. There is **no official API** for group search or discovery.

The **Meta Content Library API** exists for academic/non-profit research only ($371/month + $1,000 setup fee starting January 2026).

## Discovery query templates

### By niche + city
```
site:facebook.com/groups "{niche}" "{city}"
site:facebook.com/groups "{niche} professionals" "{city}"
site:facebook.com/groups "{niche} network" "{city}"
site:facebook.com/groups "{niche} community" "{city}"
site:facebook.com/groups "{niche} association" "{city}"
```

### By niche only (nationwide)
```
site:facebook.com/groups "{niche} owners"
site:facebook.com/groups "{niche} business"
site:facebook.com/groups "{niche} professionals"
site:facebook.com/groups "{niche} marketing"
site:facebook.com/groups "{niche} tips"
```

### Common group name patterns
- `{City} {Niche} Professionals`
- `{Niche} Business Owners`
- `{Niche} Network - {City}`
- `{City} {Niche} Community`
- `{Niche} Marketing & Growth`
