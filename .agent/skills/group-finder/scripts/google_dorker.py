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
    "dentist": ["dental", "dentistry", "dental practice", "dental clinic", "dental office", "oral health"],
    "realtor": ["real estate", "real estate agent", "realty", "property agent", "housing"],
    "chiropractor": ["chiropractic", "chiropractic care", "spine health"],
    "lawyer": ["attorney", "law firm", "legal", "legal practice"],
    "plumber": ["plumbing", "plumbing service"],
    "electrician": ["electrical", "electrical contractor", "electrical service"],
    "accountant": ["accounting", "CPA", "bookkeeping", "tax preparation"],
    "veterinarian": ["vet", "veterinary", "animal clinic", "pet health"],
    "contractor": ["general contractor", "construction", "home improvement", "remodeling"],
    "insurance": ["insurance agent", "insurance broker", "insurance agency"],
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
    if platform == "facebook":
        platforms_config.append({
            "name": "facebook",
            "site": "site:facebook.com/groups",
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
        serpapi_key = self.config.get("serpapi_key") or os.getenv("SERPAPI_KEY")
        if serpapi_key:
            self.backends.append(("serpapi", SerpAPIBackend(serpapi_key)))
            logger.info("SerpAPI backend enabled")

        cse_key = self.config.get("google_cse_key") or os.getenv("GOOGLE_CSE_KEY")
        cse_cx = self.config.get("google_cse_cx") or os.getenv("GOOGLE_CSE_CX")
        if cse_key and cse_cx:
            self.backends.append(("google_cse", GoogleCSEBackend(cse_key, cse_cx)))
            logger.info("Google CSE backend enabled")

        # Always add direct scraping as fallback
        self.backends.append(("direct", DirectGoogleBackend()))
        logger.info("Direct Google backend enabled (fallback)")

    def discover(self, niche: str, location: str = "", platform: str = "facebook") -> list[DiscoveredGroup]:
        queries = generate_queries(niche, location, platform)
        logger.info(f"Generated {len(queries)} dork queries")

        all_results: dict[str, DiscoveredGroup] = {}  # url -> group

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

            for r in raw_results:
                url = r["url"]
                canonical = None

                if plat == "facebook":
                    canonical = parse_facebook_group_url(url)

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

            # Rate limiting between queries
            delay = random.uniform(2.0, 5.0)
            time.sleep(delay)

        groups = list(all_results.values())
        logger.info(f"Google dorking found {len(groups)} unique groups")
        return groups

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
@click.option("--platform", type=click.Choice(["facebook", "telegram"]), default="facebook")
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
    click.echo(f"  Facebook groups: {len(fb)}")


if __name__ == "__main__":
    main()
