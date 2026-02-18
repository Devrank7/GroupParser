# SERP API Provider Research: Comprehensive Comparison (2025-2026)

**Goal:** Find the most cost-effective search API for 10,000-100,000+ searches/month for Facebook group discovery via Google dorking (`site:facebook.com/groups`).

**Current solution:** SerpAPI (~$10-25 per 1,000 searches)

---

## MASTER COMPARISON TABLE (Sorted by Cost per 1K Searches)

| # | Provider | Cost/1K Searches | Free Tier | Max Results/Query | Rate Limit | site: Operator | Credits Expire? | Min Cost to Start |
|---|----------|-----------------|-----------|-------------------|------------|----------------|-----------------|-------------------|
| 1 | **DataForSEO** (Standard queue) | **$0.60** | $1 credit on signup | 700 (Google caps at ~300) | 2,000 req/min | YES | No (pay-as-you-go) | $50 min deposit |
| 2 | **Serper.dev** | **$0.30-$1.00** | 2,500/month | 100 | 300 req/sec | YES | 6 months | $50 (50K queries) |
| 3 | **Scrapingdog** | **$0.20-$1.00** | 1,000 on signup | 100 | Varies by plan | YES | Monthly | $40/month |
| 4 | **SearchCans** | **$0.33-$0.56** | 100 credits | 100 | Unlimited concurrency | YES | 6 months | ~$5 (pay-as-you-go) |
| 5 | **ValueSERP** (Traject Data) | **$0.15-$0.50** | 1,000 credits/month | 100 | Varies by plan | YES | Monthly | $49/month |
| 6 | **Decodo** (ex-Smartproxy) | **$0.95-$1.25** | 3-day trial (1K req) | 100 | Varies by plan | YES | Monthly | $29/month |
| 7 | **HasData** | **$0.83-$2.50** | 100/month + 1K trial | 100 | Varies by plan | YES | Monthly (rollover within month) | Free trial |
| 8 | **Bright Data SERP API** | **$1.00-$3.00** | None (Micro: $10) | 100 | Varies by plan | YES | Pay-as-you-go | $10 (Micro) |
| 9 | **Oxylabs SERP Scraper** | **$1.35-$2.00** | 7-day trial (5K) | 100 | Varies by plan | YES | Monthly | $49/month |
| 10 | **SearchAPI.io** | **$1.00-$4.00** | 100 free requests | 100 | 20% of credits/hour | YES | Monthly | $40/month |
| 11 | **DataForSEO** (Live mode) | **$2.00** | $1 credit on signup | 700 | 2,000 req/min | YES | No (pay-as-you-go) | $50 min deposit |
| 12 | **AvesAPI** | **$2.00** (site: costs 25x) | None | 100 | Not specified | YES (but 25 credits per site: query!) | 6 months | $50 min |
| 13 | **ScrapingBee** | **$2.90** | 1,000 on signup | 100 | Varies by plan | YES | Monthly | $49/month |
| 14 | **Zenserp** | **$3.40-$6.00** | 50/month | 100 | Varies by plan | YES | Monthly | $29.99/month |
| 15 | **ScraperAPI** | **$3.00-$5.00** | 5,000 trial (7 days) | 100 | Varies by plan | YES | Monthly | $49/month |
| 16 | **Serpstack** | **$4.00-$6.00** | 100/month | 100 | Varies by plan | YES | Monthly | $29.99/month |
| 17 | **Google Custom Search API** | **$5.00** | 100/day (3K/month) | 10 (100 max with paging) | 10K/day max | YES (limited) | Pay-as-you-go | Free |
| 18 | **SerpAPI** | **$9.17-$25.00** | 250/month (100/month in some plans) | 100 | 50-6,000/hour | YES | Monthly (use-it-or-lose-it) | $25/month |
| 19 | **SerpNode** | **~$2.00-$5.00** | Not specified | 100 | Not specified | YES | Not specified | Not specified |
| 20 | **Scrapfly** | **$4.11** (effective) | Trial available | 100 | Varies | YES | Monthly | $30/month |
| 21 | **Bing Web Search API** | **RETIRED** | N/A | N/A | N/A | N/A | N/A | N/A |

> **Note on Bing Web Search API:** Retired August 11, 2025. Microsoft's replacement ("Grounding with Bing") costs $35/1K queries and is designed for AI agents, not direct search.

---

## COST PROJECTIONS AT YOUR SCALE

### 10,000 Searches/Month

| Provider | Monthly Cost | Notes |
|----------|-------------|-------|
| DataForSEO (Standard) | **$6** | Cheapest by far, 5-min queue delay |
| Serper.dev | **$10-50** | $50 min purchase, but gets 50K queries |
| Scrapingdog | **$40** | Plan-based pricing |
| SearchCans | **$5.60** | Pay-as-you-go, no waste |
| ValueSERP | **$49** | Plan minimum |
| SerpAPI | **$150** | Production plan (15K included) |
| Google Custom Search | **$47** | 100 free/day + $5/1K overage |

### 50,000 Searches/Month

| Provider | Monthly Cost | Notes |
|----------|-------------|-------|
| DataForSEO (Standard) | **$30** | Still cheapest |
| Serper.dev | **$50** | 50K for $50 flat |
| Scrapingdog | **$40-90** | Depends on plan |
| SearchCans | **$28** | $0.56/1K |
| ValueSERP | **$49** | Great value at this tier |
| SerpAPI | **$275-500** | Big Data plan + overages |
| Google Custom Search | **$235** | 3K free + $5/1K for 47K |

### 100,000 Searches/Month

| Provider | Monthly Cost | Notes |
|----------|-------------|-------|
| DataForSEO (Standard) | **$60** | Unbeatable at volume |
| Serper.dev | **$50-100** | Buy 2x 50K packs |
| Scrapingdog | **$90** | 1M credits plan covers this |
| SearchCans | **$56** | Consistent pricing |
| ValueSERP | **$49-99** | Great scaling |
| SearchAPI.io | **$250** | BigData plan |
| SerpAPI | **$725+** | Way overpriced |
| Google Custom Search | **$485** | Expensive at scale |

---

## DETAILED PROVIDER PROFILES

### 1. DataForSEO -- BEST VALUE AT SCALE

- **Pricing model:** Pay-as-you-go, no subscription
- **Standard queue:** $0.0006/request ($0.60/1K) -- results in ~5 minutes
- **Priority queue:** $0.0012/request ($1.20/1K) -- results in ~1 minute
- **Live mode:** $0.002/request ($2.00/1K) -- results in ~6 seconds
- **Free tier:** $1 credit on registration (unlimited trial)
- **Min deposit:** $50
- **Rate limit:** 2,000 requests/minute
- **Max results:** Up to 700 per query (Google itself caps around 300)
- **site: operator:** Fully supported
- **Engines:** Google, Bing, Yahoo, Baidu, Naver, YouTube, Seznam
- **Features:** Organic, paid, local, featured snippets, knowledge graph, PAA, AI summary ($0.01), screenshots ($0.004)
- **Pricing change (Sep 2025):** Base price covers first page (10 results), additional pages at 75% of base price
- **Uptime:** Not publicly stated, but enterprise-grade infrastructure
- **CRITICAL WARNING:** site: queries may cost 5x multiplier depending on configuration. Verify before committing.

**Best for:** High-volume batch processing where real-time isn't needed. At 100K searches, costs only $60/month in standard queue.

### 2. Serper.dev -- BEST SPEED + VALUE COMBO

- **Pricing model:** Pay-as-you-go, credit packs
- **Pricing tiers:**
  - $50 for 50,000 queries ($1.00/1K)
  - Higher volumes drop to $0.30/1K
- **Free tier:** 2,500 searches/month (no credit card)
- **Rate limit:** 300 queries/second (15,000-18,000/min)
- **Max results:** 100 per query (default 10)
- **Response time:** 1-2 seconds
- **site: operator:** Fully supported (standard Google search)
- **Credits expire:** 6 months
- **Features:** Web, images, news, videos, maps, places, shopping, scholar, patents, autocomplete
- **No caching:** Every query hits Google directly
- **Uptime monitoring:** Active status page at serper.betteruptime.com

**Best for:** Real-time searches with high concurrency. The 2,500 free monthly searches are generous for testing. At $1.00/1K for 50K pack, it's 10-25x cheaper than SerpAPI.

### 3. SerpAPI -- MOST MATURE, MOST EXPENSIVE

- **Pricing model:** Monthly subscription (unused searches expire!)
- **Plans:**
  - Free: 250/month (50/hour throughput) -- $0/search
  - Starter: $25/month for 1,000 (200/hour) -- $25.00/1K
  - Developer: $75/month for 5,000 (1,000/hour) -- $15.00/1K
  - Production: $150/month for 15,000 (3,000/hour) -- $10.00/1K
  - Big Data: $275/month for 30,000 (6,000/hour) -- $9.17/1K
  - Enterprise: Custom
- **site: operator:** Fully supported
- **Max results:** 100 per query
- **Engines:** 80+ engines (Google, Bing, Baidu, Yandex, etc.)
- **Features:** U.S. Legal Shield, ZeroTrace Mode, rich JSON, autocomplete, related searches, knowledge graph, PAA, local results
- **Only successful searches counted**

**Best for:** If you need 80+ search engine support or the legal shield. Otherwise, dramatically overpriced compared to alternatives. At 100K searches/month, you'd pay $725+ vs $60 on DataForSEO.

### 4. Google Custom Search JSON API -- OFFICIAL BUT LIMITED

- **Free tier:** 100 queries/day (~3,000/month)
- **Paid:** $5 per 1,000 queries
- **Hard limit:** 10,000 queries/day maximum (even with billing)
- **Max results:** 10 per request, up to 100 with pagination (10 pages of 10)
- **site: operator:** Supported but limited -- must configure Programmable Search Engine
- **Hack for more free:** Create up to 12 Google Cloud projects = 1,200 free queries/day
- **Engines:** Google only
- **Features:** Basic web search, image search

**Best for:** Very small scale (under 3K/month) or as a free supplement. The 10K/day hard cap and 10-results-per-page limitation make it impractical for serious use. Cannot get more than 100 results per query even with pagination.

### 5. ValueSERP (Traject Data) -- GOOD MID-RANGE

- **Pricing:** Plans from $49/month (100K credits) to $1,000/month (1M)
- **Cost per 1K:** As low as $0.15 at high volume, ~$0.50 at entry level
- **Free tier:** 1,000 credits/month + 7-day trial with 5,000 credits
- **Failed requests:** Don't consume credits
- **site: operator:** Fully supported

**Best for:** Mid-range budgets wanting a balance of price and features.

### 6. SearchCans -- SLEEPER PICK FOR BUDGET

- **Pricing:** $0.56/1K requests (drops to $0.33/1K at 500K volume)
- **Free tier:** 100 credits on signup
- **Credits:** Never expire (some sources say 6 months)
- **Rate limit:** No throttling; tested 150 concurrent requests with zero degradation
- **Pay-as-you-go:** Requests stop when credits run out (no surprise bills)
- **site: operator:** Supported

**Best for:** Variable workloads where you don't want credits to expire. Good budget option.

### 7. Scrapingdog -- ULTRA-LOW COST AT VOLUME

- **Pricing:**
  - $40/month for 200K credits
  - $90/month for 1M credits
  - $200/month for 3M credits
  - At high volume: $0.054/1K (extremely cheap)
- **Free:** 1,000 credits on signup
- **Discount:** 10% off all plans in 2026 (code: WELCOME2026)
- **site: operator:** Supported
- **Speed:** Fast response times

**Best for:** Very high volume (100K+) where per-query cost matters most.

### 8. Bright Data SERP API -- ENTERPRISE POWERHOUSE

- **Pricing:**
  - Pay-as-you-go: $3.00/1K (no commitment)
  - Micro: $10/month ($1.80/1K, ~5,555 requests)
  - Growth: $499/month ($2.30/1K, ~217K requests)
  - Business: $999/month ($2.03/1K, ~492K requests)
- **Free tier:** None (Micro plan is $10)
- **Response time:** Under 5 seconds
- **Pay per success:** Only pay for successful requests
- **site: operator:** Supported
- **Features:** MCP support, multi-engine, 195+ countries

**Best for:** Enterprise users who need reliability and compliance. Overkill and overpriced for simple Google dorking.

### 9. Oxylabs SERP Scraper -- ENTERPRISE FOCUSED

- **Pricing:**
  - $49/month for ~24,500 results ($2.00/1K)
  - At volume: $1.35-$1.60/1K
- **Free trial:** 7 days, 5,000 results, 1 user
- **Engines:** Google, Bing, Baidu, Yandex + 195 countries
- **Features:** OxyCopilot AI assistant, localized results
- **site: operator:** Supported

**Best for:** Enterprise with need for multi-engine support and AI tooling.

### 10. SearchAPI.io -- SOLID MID-RANGE WITH LEGAL PROTECTION

- **Plans:**
  - Developer: $40/month for 10K ($4.00/1K)
  - Production: $100/month for 35K ($3.00/1K)
  - BigData: $250/month for 100K ($2.50/1K)
  - Scale: $500/month for 250K ($2.00/1K)
  - Octo 1M: $1,500/month for 1M ($1.50/1K)
- **Free tier:** 100 requests
- **Rate limit:** Max 20% of plan credits per hour
- **SLA:** 99.9%
- **Legal protection:** Up to $2M coverage (Production+)
- **site: operator:** Supported

**Best for:** Users who want legal protection and SLA guarantees.

### 11. Zenserp -- OVERPRICED

- **Plans:**
  - Free: 50/month
  - Small: $29.99/month for 5,000 ($6.00/1K)
  - Mid: ~$169.99/month for 50,000 ($3.40/1K)
  - Large: $499/month for 120,000 ($4.16/1K)
- **20% annual discount**
- **Only charges successful responses**
- **site: operator:** Supported

**Best for:** Small-scale users who want simplicity. Not competitive on price.

### 12. ScrapingBee -- GENERAL PURPOSE, NOT SERP-OPTIMIZED

- **Plans:** $49-$599+/month
- **Credit system:** 1-75 credits per request depending on features
- **Google SERP:** ~$2.90/1K calls
- **Free:** 1,000 API calls on signup
- **WARNING:** JS rendering enabled by default (5x credit consumption)
- **site: operator:** Supported through Google search scraping

**Best for:** General web scraping where SERP is a secondary need.

### 13. ScraperAPI -- SLOW BUT FUNCTIONAL

- **Plans:** $49-$299/month
- **Free trial:** 7 days, 5,000 credits
- **Performance:** Described as slowest among tested SERP services
- **site: operator:** Supported

**Best for:** Not recommended for SERP-heavy workloads due to speed issues.

### 14. Serpstack -- BASIC AND AFFORDABLE

- **Free:** 100/month
- **Paid:** $29.99-$199.99/month (5K-50K searches)
- **Cost:** $4-6/1K
- **site: operator:** Supported

**Best for:** Very small scale users.

### 15. Decodo (ex-Smartproxy) -- GOOD LOW-COST OPTION

- **Pricing:**
  - Core (HTML): ~$0.32/1K (you parse HTML yourself)
  - Advanced (parsed JSON): $1.25/1K dropping to $0.95/1K at volume
- **Plans:** $29-$3,999/month
- **Free trial:** 3 days, 1,000 requests
- **14-day money-back guarantee**
- **Performance:** Only ~0.4s slower than Oxylabs in tests

**Best for:** Budget-conscious users willing to parse HTML for the cheapest rates.

---

## SPECIAL TOPIC: Facebook Group Search (site: operator)

**All major SERP APIs support the `site:` operator**, which means you can run queries like:
```
site:facebook.com/groups "dentist" "Dubai"
```

### Important caveats:
1. **AvesAPI charges 25 credits per site: query** instead of 1 credit -- making it 25x more expensive for your use case. Avoid.
2. **Google Custom Search API** requires configuring a Programmable Search Engine, which may have different behavior than standard Google for site-restricted searches.
3. **Facebook group indexing is incomplete** -- Google doesn't index all Facebook groups, especially private ones. Public groups are generally indexed.
4. **DataForSEO site: queries** -- verify if there's a multiplier for advanced operators before committing.

---

## SPECIAL TOPIC: Can You Use Google's Own APIs for Free at Scale?

### Google Custom Search JSON API
- **Free:** 100 queries/day = ~3,000/month
- **Hack:** Create up to 12 Google Cloud projects = ~1,200/day = ~36,000/month (free)
- **Hard cap:** 10,000 queries/day per project even with billing
- **Paid:** $5/1K after free tier
- **Verdict:** Workable for small scale. The multi-project hack is against ToS and may get accounts banned.

### Google Programmable Search Engine
- Free tier integrated with Custom Search API
- **Limitation:** Only returns 10 results per page, max 100 per query
- Results quality may differ from standard Google search

### Verdict: **No, you cannot use Google's own APIs for free at scale.** The free tier caps at 100/day, the paid tier caps at 10K/day, and results are limited to 100 per query. For 10K-100K searches/month, you need a third-party SERP API.

---

## SPECIAL TOPIC: Open-Source Self-Hosted Alternatives

### 1. SearXNG
- **What:** Free, open-source metasearch engine aggregating 70+ search services
- **Self-hosted:** Yes, full Docker deployment
- **JSON API:** Supported (enable in settings.yml, use `/search?format=json`)
- **Cost:** $0 (plus server hosting ~$5-20/month on VPS)
- **CRITICAL PROBLEM:** Google actively blocks SearXNG instances. Fresh instances get blocked after ~5 searches. Only 25 out of 91 public instances had working Google engine.
- **Mitigation:** Use with rotating proxies, but this adds cost and complexity
- **site: operator:** Depends on backend engine
- **Verdict:** NOT viable for Google search at scale. Google's anti-bot measures make this unreliable.

### 2. Whoogle
- **What:** Lightweight self-hosted proxy for Google Search (no tracking)
- **Cost:** Free + hosting
- **Problem:** Same Google blocking issues as SearXNG
- **Verdict:** Good for personal use, not for automated scraping at scale.

### 3. YaCy
- **What:** Decentralized peer-to-peer search engine with its own index
- **Verdict:** Not useful -- it doesn't search Google, it has its own (incomplete) index.

### 4. Crawl4AI / Custom Scrapers
- **What:** Open-source web crawlers that can be adapted for SERP scraping
- **Cost:** Free + hosting + proxies
- **Requires:** Significant development effort, proxy management, CAPTCHA solving
- **Verdict:** High effort, unreliable. Better to use a SERP API.

### Overall verdict on self-hosted: **Not recommended for Google search at scale.** Google's anti-bot systems are too aggressive. The development and maintenance cost exceeds what you'd pay for a SERP API.

---

## SPECIAL TOPIC: Direct Google Scraping with Residential Proxies

### How it works:
Build a custom scraper that hits Google directly, rotating through residential proxy IPs to avoid detection.

### Proxy costs (2025-2026):
- **Budget residential:** $1.75-$3.50/GB
- **Mid-range residential:** $5-10/GB
- **Premium residential:** $10-15/GB
- **Google search page size:** ~200-500KB per search
- **Estimated 1,000 searches:** ~200-500MB = $0.35-$7.50 in bandwidth

### Challenges:
1. **CAPTCHAs:** Google serves CAPTCHAs after ~3 requests from the same IP
2. **Rate limiting:** Aggressive detection of automated patterns
3. **Development cost:** Building a production-grade scraper costs ~$11,500 in first 6 months
4. **Maintenance:** Google changes its HTML structure frequently
5. **Legal risk:** Potentially violates Google's ToS
6. **Residential proxies outperform datacenter by 20-30%** for Google SERPs

### Cost comparison:
- **DIY proxy scraping:** $0.35-$7.50/1K searches (bandwidth only) + $11,500 dev cost + ongoing maintenance
- **Cheapest SERP API:** $0.30-$0.60/1K searches (all-inclusive)

### Verdict: **SERP APIs are more cost-effective** unless you're doing millions of searches per month. The break-even point is around 6-12 months even with expensive APIs, and you avoid all maintenance burden.

---

## FINAL RECOMMENDATIONS

### For your use case (10K-100K searches/month, Facebook group discovery):

#### TIER 1: Best Value (Recommended)

| Rank | Provider | Monthly Cost (100K) | Why |
|------|----------|-------------------|-----|
| 1 | **Serper.dev** | **$50-100** | Best speed+value combo. 2,500 free/month for testing. 1-2s response. 300 QPS. Credits last 6 months. Dead simple API. |
| 2 | **DataForSEO** (Standard queue) | **$60** | Cheapest at volume. Batch mode is fine if you don't need real-time. $50 min deposit to start. |
| 3 | **SearchCans** | **$56** | Non-expiring credits. Great for variable workloads. No throttling. |

#### TIER 2: Good Alternatives

| Rank | Provider | Monthly Cost (100K) | Why |
|------|----------|-------------------|-----|
| 4 | **Scrapingdog** | **$90** | Ultra-cheap at high volume. Good if scaling past 100K. |
| 5 | **ValueSERP** | **$49-99** | Solid mid-range. Free tier for testing. |
| 6 | **Decodo** | **$125** | Good performance, reasonable price. |

#### TIER 3: Avoid for This Use Case

| Provider | Why Avoid |
|----------|-----------|
| **SerpAPI** | 10-25x more expensive than alternatives. Credits expire monthly. |
| **Bright Data** | Enterprise pricing, overkill for Google dorking. |
| **Oxylabs** | Enterprise-focused, too expensive. |
| **Google Custom Search API** | 10K/day cap, only 10 results per page, limited. |
| **Zenserp** | Overpriced at scale ($499 for only 120K). |
| **AvesAPI** | 25x credit cost for site: queries -- disaster for your use case. |
| **Bing Web Search API** | Retired August 2025. |

---

## MIGRATION RECOMMENDATION

**Switch from SerpAPI to Serper.dev** as your primary provider:

1. **Savings:** 10-25x cheaper ($1.00/1K vs $10-25/1K)
2. **Speed:** Faster (1-2s vs variable)
3. **Concurrency:** 300 QPS vs 50-6,000/hour
4. **Free tier:** 2,500/month vs 250/month
5. **Credit policy:** 6-month expiry vs monthly use-it-or-lose-it
6. **API compatibility:** Similar JSON structure, easy migration
7. **site: operator:** Fully supported at no extra cost

**Secondary/backup:** DataForSEO Standard queue for batch processing when real-time isn't needed ($0.60/1K).

### Estimated savings at 50K searches/month:
- **Current (SerpAPI):** $275-$500/month
- **Serper.dev:** $50/month
- **Savings:** $225-$450/month ($2,700-$5,400/year)

---

## SOURCES

- [Serper.dev](https://serper.dev/)
- [SerpAPI Pricing](https://serpapi.com/pricing)
- [Google Custom Search JSON API](https://developers.google.com/custom-search/v1/overview)
- [ValueSERP / Traject Data](https://trajectdata.com/serp/value-serp-api/pricing/)
- [ScrapingBee Pricing](https://www.scrapingbee.com/pricing/)
- [Bright Data SERP API Pricing](https://brightdata.com/pricing/serp)
- [Oxylabs SERP Scraper](https://oxylabs.io/products/scraper-api/serp)
- [DataForSEO SERP API Pricing](https://dataforseo.com/apis/serp-api/pricing)
- [Zenserp Pricing](https://zenserp.com/pricing-plans/)
- [SearchAPI.io Pricing](https://www.searchapi.io/pricing)
- [Bing Search API Retirement Notice](https://ppc.land/microsoft-ends-bing-search-apis-on-august-11-alternative-costs-40-483-more/)
- [SearchCans Pricing Comparison](https://www.searchcans.com/blog/serp-api-pricing-index-2026/)
- [Scrapingdog SERP API](https://www.scrapingdog.com/blog/best-serp-apis/)
- [HasData Pricing](https://hasdata.com/prices)
- [Decodo SERP Pricing](https://decodo.com/scraping/serp/pricing)
- [AvesAPI Pricing](https://avesapi.com/pricing/)
- [Scrapfly Pricing](https://scrapfly.io/pricing)
- [SearXNG GitHub Issue - Google Blocking](https://github.com/searxng/searxng/issues/2515)
- [Top 5 Cheapest SERP APIs 2026 (Medium)](https://medium.com/@datajournal/cheapest-web-search-serp-apis-2025-edition-b32156c8c8c0)
- [Best SERP APIs 2026 (RapidSeedbox)](https://www.rapidseedbox.com/blog/best-serp-apis)
- [2026 SERP API Pricing Index](https://www.searchcans.com/blog/2026-serp-api-pricing-index-comparison/)
- [DataForSEO Rate Limits](https://dataforseo.com/help-center/rate-limits-and-request-limits)

---

*Research conducted: February 17, 2026. Prices and features may change. Always verify current pricing on provider websites before committing.*
