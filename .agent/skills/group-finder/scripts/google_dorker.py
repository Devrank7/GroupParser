#!/usr/bin/env python3
"""
Google Dorking discovery for Facebook groups and Telegram groups.

Safest discovery method — zero ban risk on target platforms.
Uses SerpAPI (recommended), Google Custom Search API, or direct scraping as fallback.
"""

import json
import os
import re
import time
import random
import logging
from dataclasses import dataclass, asdict
from typing import Optional
from urllib.parse import quote_plus

import click
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class DiscoveredGroup:
    platform: str
    name: str
    url: str
    description: str = ""
    members: Optional[int] = None
    privacy: str = "unknown"
    discovered_via: str = "google_dork"
    niche_relevance: float = 0.0
    location_match: bool = False
    raw_snippet: str = ""


# ---------------------------------------------------------------------------
# Query generation
# ---------------------------------------------------------------------------

NICHE_SYNONYMS: dict[str, list[str]] = {
    # English niches
    "dentist": ["dental", "dentistry", "dental practice", "dental clinic", "dental office", "oral health", "orthodontist", "endodontist", "periodontist", "cosmetic dentistry"],
    "realtor": ["real estate", "real estate agent", "realty", "property agent", "housing", "homes for sale", "property management", "real estate investor", "broker"],
    "chiropractor": ["chiropractic", "chiropractic care", "spine health", "back pain", "spinal adjustment"],
    "lawyer": ["attorney", "law firm", "legal", "legal practice", "advocate", "litigation", "legal counsel", "paralegal"],
    "plumber": ["plumbing", "plumbing service", "plumbing contractor", "pipe repair", "drain cleaning"],
    "electrician": ["electrical", "electrical contractor", "electrical service", "wiring", "electrical repair"],
    "accountant": ["accounting", "CPA", "bookkeeping", "tax preparation", "tax advisor", "audit", "financial accounting"],
    "veterinarian": ["vet", "veterinary", "animal clinic", "pet health", "animal hospital", "pet care"],
    "contractor": ["general contractor", "construction", "home improvement", "remodeling", "builder", "renovation", "handyman"],
    "insurance": ["insurance agent", "insurance broker", "insurance agency", "life insurance", "auto insurance", "health insurance"],
    "salon": ["beauty salon", "hair salon", "beauty studio", "hairdresser", "stylist", "barbershop", "spa", "nail salon"],
    "restaurant": ["restaurant owner", "food business", "cafe", "dining", "catering", "bistro", "chef", "hospitality", "food truck"],
    "fitness": ["gym", "fitness center", "personal trainer", "workout", "CrossFit", "yoga studio", "pilates"],
    "coaching": ["business coach", "life coach", "executive coaching", "mentoring", "consulting", "online coaching"],
    "ecommerce": ["e-commerce", "online store", "Shopify", "dropshipping", "online business", "Amazon seller", "digital products"],
    "marketing": ["digital marketing", "social media marketing", "SEO", "PPC", "content marketing", "marketing agency", "growth hacking", "lead generation"],
    "ai": ["artificial intelligence", "AI automation", "chatbot", "machine learning", "AI tools", "AI business", "generative AI"],
    "agency": ["marketing agency", "digital agency", "creative agency", "web agency", "advertising agency", "SMMA"],
    # Russian niches (для русскоязычных групп)
    "стоматолог": ["стоматология", "зубной врач", "стоматологическая клиника", "ортодонт", "протезирование"],
    "риелтор": ["недвижимость", "агент по недвижимости", "продажа квартир", "аренда", "ипотека"],
    "юрист": ["адвокат", "юридическая помощь", "правовые услуги", "нотариус", "юридическая фирма"],
    "бухгалтер": ["бухгалтерия", "бухгалтерские услуги", "налоговый учет", "аудит", "1С бухгалтерия"],
    "маркетинг": ["маркетолог", "smm", "продвижение", "реклама", "таргет", "контекстная реклама", "лидогенерация"],
    "бизнес": ["предприниматель", "стартап", "малый бизнес", "бизнес идеи", "франшиза", "бизнес план"],
    "фитнес": ["тренер", "спортзал", "тренировки", "йога", "пилатес", "фитнес клуб"],
    "красота": ["салон красоты", "парикмахерская", "маникюр", "косметология", "визажист", "барбершоп"],
    "ресторан": ["кафе", "общепит", "ресторанный бизнес", "кейтеринг", "фуд бизнес"],
    "автосервис": ["автомобиль", "ремонт авто", "СТО", "автомеханик", "детейлинг", "автозапчасти"],
    "строительство": ["ремонт квартир", "строитель", "отделка", "дизайн интерьера", "прораб"],
}


def generate_queries(niche: str, location: str = "", platform: str = "facebook") -> list[dict]:
    """Generate Google dork queries for the given niche and location."""
    keywords = [niche]
    for base, syns in NICHE_SYNONYMS.items():
        if niche.lower() in base or base in niche.lower():
            keywords.extend(syns)
            break
    # Deduplicate while preserving order
    seen = set()
    unique_keywords = []
    for kw in keywords:
        if kw.lower() not in seen:
            seen.add(kw.lower())
            unique_keywords.append(kw)
    keywords = unique_keywords

    location_variants = []
    if location:
        location_variants.append(location)
        # Add short forms: "Chicago, IL" -> "Chicago"
        if "," in location:
            location_variants.append(location.split(",")[0].strip())

    platforms_config = []
    if platform in ("facebook", "both"):
        platforms_config.append({
            "name": "facebook",
            "site": "site:facebook.com/groups",
        })
    if platform in ("telegram", "both"):
        platforms_config.append({
            "name": "telegram",
            "site": "site:t.me",
        })

    queries = []
    for plat in platforms_config:
        for kw in keywords:
            if location_variants:
                for loc in location_variants:
                    q = f'{plat["site"]} "{kw}" "{loc}"'
                    queries.append({"query": q, "platform": plat["name"], "keyword": kw, "location": loc})
            else:
                q = f'{plat["site"]} "{kw}"'
                queries.append({"query": q, "platform": plat["name"], "keyword": kw, "location": ""})

        # OR-combined query for broader coverage
        if len(keywords) > 1:
            or_part = " OR ".join(f'"{kw}"' for kw in keywords[:5])
            if location_variants:
                q = f'{plat["site"]} ({or_part}) "{location_variants[0]}"'
                queries.append({"query": q, "platform": plat["name"], "keyword": "|".join(keywords[:5]), "location": location_variants[0]})
            else:
                q = f'{plat["site"]} ({or_part})'
                queries.append({"query": q, "platform": plat["name"], "keyword": "|".join(keywords[:5]), "location": ""})

    return queries


# ---------------------------------------------------------------------------
# Search backends
# ---------------------------------------------------------------------------

class SerpAPIBackend:
    """Search via SerpAPI (recommended — reliable, handles CAPTCHAs)."""

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = httpx.Client(timeout=30)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10))
    def search(self, query: str, num_results: int = 100) -> list[dict]:
        results = []
        params = {
            "engine": "google",
            "q": query,
            "api_key": self.api_key,
            "num": min(num_results, 100),
        }
        resp = self.client.get("https://serpapi.com/search", params=params)
        resp.raise_for_status()
        data = resp.json()
        for item in data.get("organic_results", []):
            results.append({
                "title": item.get("title", ""),
                "url": item.get("link", ""),
                "snippet": item.get("snippet", ""),
            })
        return results


class SerperBackend:
    """Search via Serper.dev — fast, cheap ($0.001/query), reliable Google results."""

    def __init__(self, keys: list[dict]):
        """
        keys: list of {"key": "...", "credits_limit": 2500, "used_credits": 0}
        Rotates through keys automatically, skips exhausted ones.
        """
        self.keys = keys
        self._current_idx = 0
        self.client = httpx.Client(timeout=30)
        # Sort by used_credits ascending so least-used key goes first
        self.keys.sort(key=lambda k: k.get("used_credits", 0))

    def _get_key(self) -> Optional[str]:
        """Get next available API key with credits remaining."""
        for _ in range(len(self.keys)):
            entry = self.keys[self._current_idx]
            limit = entry.get("credits_limit", 2500)
            used = entry.get("used_credits", 0)
            if used < limit:
                key = entry["key"]
                # Track usage
                entry["used_credits"] = used + 1
                # Rotate for next call
                self._current_idx = (self._current_idx + 1) % len(self.keys)
                return key
            # This key is exhausted, try next
            self._current_idx = (self._current_idx + 1) % len(self.keys)
        return None

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10))
    def search(self, query: str, num_results: int = 100) -> list[dict]:
        api_key = self._get_key()
        if not api_key:
            logger.warning("All Serper API keys exhausted")
            return []

        results = []
        payload = {
            "q": query,
            "num": min(num_results, 100),
        }
        headers = {
            "X-API-KEY": api_key,
            "Content-Type": "application/json",
        }

        resp = self.client.post(
            "https://google.serper.dev/search",
            json=payload,
            headers=headers,
        )
        resp.raise_for_status()
        data = resp.json()

        for item in data.get("organic", []):
            results.append({
                "title": item.get("title", ""),
                "url": item.get("link", ""),
                "snippet": item.get("snippet", ""),
            })

        return results

    def credits_remaining(self) -> int:
        """Total credits remaining across all keys."""
        return sum(
            max(0, k.get("credits_limit", 2500) - k.get("used_credits", 0))
            for k in self.keys
        )


class GoogleCSEBackend:
    """Search via Google Custom Search JSON API (100 free queries/day)."""

    def __init__(self, api_key: str, cx: str):
        self.api_key = api_key
        self.cx = cx
        self.client = httpx.Client(timeout=30)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10))
    def search(self, query: str, num_results: int = 100) -> list[dict]:
        results = []
        start = 1
        while len(results) < num_results and start <= 91:
            params = {
                "key": self.api_key,
                "cx": self.cx,
                "q": query,
                "start": start,
                "num": 10,
            }
            resp = self.client.get("https://www.googleapis.com/customsearch/v1", params=params)
            if resp.status_code == 429:
                logger.warning("Google CSE rate limit hit, waiting 60s...")
                time.sleep(60)
                continue
            resp.raise_for_status()
            data = resp.json()
            items = data.get("items", [])
            if not items:
                break
            for item in items:
                results.append({
                    "title": item.get("title", ""),
                    "url": item.get("link", ""),
                    "snippet": item.get("snippet", ""),
                })
            start += 10
            time.sleep(random.uniform(1.0, 2.5))
        return results


class DirectGoogleBackend:
    """Direct Google scraping as last-resort fallback. Slower, CAPTCHAs possible."""

    def __init__(self):
        from fake_useragent import UserAgent
        self.ua = UserAgent()
        self.client = httpx.Client(timeout=30, follow_redirects=True)

    def search(self, query: str, num_results: int = 30) -> list[dict]:
        results = []
        headers = {"User-Agent": self.ua.random}
        url = f"https://www.google.com/search?q={quote_plus(query)}&num={min(num_results, 30)}"
        try:
            resp = self.client.get(url, headers=headers)
            resp.raise_for_status()
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, "html.parser")
            for g in soup.select("div.g"):
                a_tag = g.select_one("a[href]")
                title_tag = g.select_one("h3")
                snippet_tag = g.select_one("div.VwiC3b")
                if a_tag and title_tag:
                    href = a_tag["href"]
                    if href.startswith("/url?"):
                        from urllib.parse import parse_qs
                        href = parse_qs(href.split("?", 1)[1]).get("q", [href])[0]
                    results.append({
                        "title": title_tag.get_text(),
                        "url": href,
                        "snippet": snippet_tag.get_text() if snippet_tag else "",
                    })
        except Exception as e:
            logger.error(f"Direct Google scrape failed: {e}")
        return results


class BingBackend:
    """Bing search backend — separate index from Google, catches groups Google misses."""

    def __init__(self):
        from fake_useragent import UserAgent
        self.ua = UserAgent()
        self.client = httpx.Client(timeout=30, follow_redirects=True)

    def search(self, query: str, num_results: int = 50) -> list[dict]:
        results = []
        headers = {"User-Agent": self.ua.random}
        url = f"https://www.bing.com/search?q={quote_plus(query)}&count={min(num_results, 50)}"
        try:
            resp = self.client.get(url, headers=headers)
            resp.raise_for_status()
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, "html.parser")
            for li in soup.select("li.b_algo"):
                a_tag = li.select_one("h2 a[href]")
                snippet_tag = li.select_one("div.b_caption p")
                if a_tag:
                    results.append({
                        "title": a_tag.get_text(),
                        "url": a_tag["href"],
                        "snippet": snippet_tag.get_text() if snippet_tag else "",
                    })
        except Exception as e:
            logger.error(f"Bing scrape failed: {e}")
        return results


class DuckDuckGoBackend:
    """DuckDuckGo search backend — no CAPTCHA, different index from Google."""

    def __init__(self):
        self.client = httpx.Client(timeout=30, follow_redirects=True)

    def search(self, query: str, num_results: int = 30) -> list[dict]:
        results = []
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        }
        url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
        try:
            resp = self.client.get(url, headers=headers)
            resp.raise_for_status()
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, "html.parser")
            for result_div in soup.select("div.result"):
                a_tag = result_div.select_one("a.result__a")
                snippet_tag = result_div.select_one("a.result__snippet")
                if a_tag:
                    href = a_tag.get("href", "")
                    # DDG wraps URLs — extract actual URL
                    if "uddg=" in href:
                        from urllib.parse import parse_qs, urlparse
                        parsed = urlparse(href)
                        actual = parse_qs(parsed.query).get("uddg", [href])[0]
                        href = actual
                    results.append({
                        "title": a_tag.get_text(),
                        "url": href,
                        "snippet": snippet_tag.get_text() if snippet_tag else "",
                    })
        except Exception as e:
            logger.error(f"DuckDuckGo scrape failed: {e}")
        return results


class YandexBackend:
    """Yandex search backend — best for Russian-language Facebook/Telegram groups."""

    def __init__(self):
        self.client = httpx.Client(timeout=30, follow_redirects=True)

    def search(self, query: str, num_results: int = 30) -> list[dict]:
        results = []
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        }
        url = f"https://yandex.com/search/?text={quote_plus(query)}&numdoc={min(num_results, 30)}"
        try:
            resp = self.client.get(url, headers=headers)
            resp.raise_for_status()
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(resp.text, "html.parser")
            for item in soup.select("li.serp-item"):
                a_tag = item.select_one("a[href]")
                title_tag = item.select_one("h2, .OrganicTitle-LinkText")
                snippet_tag = item.select_one(".OrganicTextContentSpan, .text-container")
                if a_tag and title_tag:
                    results.append({
                        "title": title_tag.get_text(),
                        "url": a_tag["href"],
                        "snippet": snippet_tag.get_text() if snippet_tag else "",
                    })
        except Exception as e:
            logger.error(f"Yandex scrape failed: {e}")
        return results


# ---------------------------------------------------------------------------
# URL parsing
# ---------------------------------------------------------------------------

def parse_facebook_group_url(url: str) -> Optional[str]:
    """Extract canonical Facebook group URL."""
    patterns = [
        r"facebook\.com/groups/([^/?#]+)",
        r"fb\.com/groups/([^/?#]+)",
        r"m\.facebook\.com/groups/([^/?#]+)",
    ]
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            return f"https://www.facebook.com/groups/{m.group(1)}"
    return None

def parse_telegram_url(url: str) -> Optional[str]:
    """Extract canonical Telegram group URL."""
    patterns = [
        r"t\.me/([A-Za-z0-9_]+)",
        r"telegram\.me/([A-Za-z0-9_]+)",
    ]
    skip_usernames = {
        "share", "addstickers", "joinchat", "addtheme",
        "proxy", "socks", "setlanguage", "iv", "login",
    }
    for pat in patterns:
        m = re.search(pat, url)
        if m:
            username = m.group(1)
            if username.lower() in skip_usernames:
                return None
            return f"https://t.me/{username}"
    return None


# ---------------------------------------------------------------------------
# Main dorker
# ---------------------------------------------------------------------------

class GoogleDorker:
    """Orchestrates Google dorking across multiple backends."""

    def __init__(self, config: dict):
        self.backends: list = []
        self.config = config
        self._init_backends()

    def _init_backends(self):
        # Priority 1: Serper.dev (cheapest, fastest, most reliable)
        serper_keys = self.config.get("serper", [])
        if serper_keys:
            total_credits = sum(
                max(0, k.get("credits_limit", 2500) - k.get("used_credits", 0))
                for k in serper_keys
            )
            self.backends.append(("serper", SerperBackend(serper_keys)))
            logger.info(f"Serper.dev backend enabled ({len(serper_keys)} keys, ~{total_credits} credits remaining)")

        # Priority 2: SerpAPI (legacy, more expensive)
        serpapi_key = self.config.get("serpapi_key") or os.getenv("SERPAPI_KEY")
        if serpapi_key:
            self.backends.append(("serpapi", SerpAPIBackend(serpapi_key)))
            logger.info("SerpAPI backend enabled")

        # Priority 3: Google CSE
        cse_key = self.config.get("google_cse_key") or os.getenv("GOOGLE_CSE_KEY")
        cse_cx = self.config.get("google_cse_cx") or os.getenv("GOOGLE_CSE_CX")
        if cse_key and cse_cx:
            self.backends.append(("google_cse", GoogleCSEBackend(cse_key, cse_cx)))
            logger.info("Google CSE backend enabled")

        # Fallback: Direct scraping (CAPTCHA risk)
        self.backends.append(("direct", DirectGoogleBackend()))
        logger.info("Direct Google backend enabled (fallback)")

        # Additional search engines for maximum coverage
        self.additional_backends: list = []
        try:
            self.additional_backends.append(("bing", BingBackend()))
            logger.info("Bing backend enabled (additional)")
        except Exception:
            pass
        try:
            self.additional_backends.append(("duckduckgo", DuckDuckGoBackend()))
            logger.info("DuckDuckGo backend enabled (additional)")
        except Exception:
            pass
        try:
            self.additional_backends.append(("yandex", YandexBackend()))
            logger.info("Yandex backend enabled (additional)")
        except Exception:
            pass

    def discover(self, niche: str, location: str = "", platform: str = "facebook") -> list[DiscoveredGroup]:
        queries = generate_queries(niche, location, platform)
        logger.info(f"Generated {len(queries)} dork queries")

        all_results: dict[str, DiscoveredGroup] = {}  # url -> group

        # Phase 1: Primary backends (Google via SerpAPI/CSE/Direct)
        logger.info("--- Phase 1: Primary search (Google) ---")
        for qi, qdata in enumerate(queries, 1):
            query = qdata["query"]
            plat = qdata["platform"]
            logger.info(f"[{qi}/{len(queries)}] Dorking: {query}")

            raw_results = []
            for backend_name, backend in self.backends:
                try:
                    raw_results = backend.search(query, num_results=50)
                    if raw_results:
                        logger.info(f"  {backend_name}: {len(raw_results)} results")
                        break
                except Exception as e:
                    logger.warning(f"  {backend_name} failed: {e}")
                    continue

            self._process_raw_results(raw_results, plat, qdata, location, all_results)

            # Rate limiting between queries
            delay = random.uniform(2.0, 5.0)
            time.sleep(delay)

        primary_count = len(all_results)
        logger.info(f"Primary search found {primary_count} unique groups")

        # Phase 2: Additional search engines (Bing, DuckDuckGo, Yandex)
        # Only run top queries to avoid excessive requests
        if hasattr(self, "additional_backends") and self.additional_backends:
            logger.info("--- Phase 2: Additional search engines (Bing, DuckDuckGo, Yandex) ---")
            # Use a subset of queries for additional engines
            top_queries = queries[:min(len(queries), 10)]

            for backend_name, backend in self.additional_backends:
                for qi, qdata in enumerate(top_queries, 1):
                    query = qdata["query"]
                    plat = qdata["platform"]
                    logger.info(f"  [{backend_name}] [{qi}/{len(top_queries)}] {query}")

                    try:
                        raw_results = backend.search(query, num_results=30)
                        if raw_results:
                            logger.info(f"    {backend_name}: {len(raw_results)} results")
                            self._process_raw_results(raw_results, plat, qdata, location, all_results)
                    except Exception as e:
                        logger.warning(f"    {backend_name} failed: {e}")

                    time.sleep(random.uniform(3.0, 7.0))

            additional_count = len(all_results) - primary_count
            logger.info(f"Additional search engines found {additional_count} NEW groups")

        groups = list(all_results.values())
        logger.info(f"Total dorking found {len(groups)} unique groups across all engines")
        return groups

    def _process_raw_results(
        self,
        raw_results: list[dict],
        plat: str,
        qdata: dict,
        location: str,
        all_results: dict[str, DiscoveredGroup],
    ):
        """Process raw search results and add to all_results dict."""
        for r in raw_results:
            url = r["url"]
            canonical = None

            if plat == "facebook":
                canonical = parse_facebook_group_url(url)
            elif plat == "telegram":
                canonical = parse_telegram_url(url)

            if not canonical:
                continue

            if canonical not in all_results:
                group = DiscoveredGroup(
                    platform=plat,
                    name=r["title"],
                    url=canonical,
                    description=r["snippet"],
                    discovered_via="google_dork",
                    raw_snippet=r["snippet"],
                )
                # Score relevance
                group.niche_relevance = self._score_relevance(
                    r["title"] + " " + r["snippet"], qdata["keyword"]
                )
                group.location_match = bool(
                    location and location.lower().split(",")[0].strip() in (r["title"] + " " + r["snippet"]).lower()
                )
                all_results[canonical] = group

    @staticmethod
    def _score_relevance(text: str, keyword: str) -> float:
        text_lower = text.lower()
        keywords = keyword.lower().split("|") if "|" in keyword else [keyword.lower()]
        matches = sum(1 for kw in keywords if kw in text_lower)
        return min(1.0, matches / max(len(keywords), 1))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

@click.command()
@click.option("--niche", required=True, help="Business niche to search for")
@click.option("--location", default="", help="City/region to target")
@click.option("--platform", type=click.Choice(["facebook", "telegram", "both"]), default="facebook")
@click.option("--config", "config_path", default="config.json", help="Path to config file")
@click.option("--output", default="google_dork_results.json", help="Output file path")
@click.option("--generate-queries", "generate_queries_flag", is_flag=True, help="Only print queries, do not search")
def main(niche: str, location: str, platform: str, config_path: str, output: str, generate_queries_flag: bool):
    """Discover Facebook groups and Telegram groups via Google dorking."""
    if generate_queries_flag:
        queries = generate_queries(niche, location, platform)
        for q in queries:
            click.echo(q["query"])
        return

    config = {}
    if os.path.exists(config_path):
        with open(config_path) as f:
            config = json.load(f)

    dorker = GoogleDorker(config)
    groups = dorker.discover(niche, location, platform)

    with open(output, "w") as f:
        json.dump([asdict(g) for g in groups], f, indent=2, ensure_ascii=False)

    click.echo(f"\nFound {len(groups)} groups. Saved to {output}")

    # Summary
    fb = [g for g in groups if g.platform == "facebook"]
    tg = [g for g in groups if g.platform == "telegram"]
    click.echo(f"  Facebook groups: {len(fb)}")
    if tg:
        click.echo(f"  Telegram groups: {len(tg)}")


if __name__ == "__main__":
    main()
