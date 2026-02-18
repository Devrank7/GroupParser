#!/usr/bin/env python3
"""
Facebook group discovery via Playwright + stealth.

Uses browser automation with anti-detection measures to search
Facebook for groups matching a business niche and location.

IMPORTANT: Requires Facebook session cookies (c_user + xs).
See references/anti-ban-guide.md for cookie extraction instructions.
"""

import asyncio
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

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class FacebookGroup:
    platform: str = "facebook"
    name: str = ""
    url: str = ""
    description: str = ""
    members: Optional[int] = None
    privacy: str = "unknown"
    discovered_via: str = "facebook_search"
    niche_relevance: float = 0.0
    location_match: bool = False
    raw_snippet: str = ""


# ---------------------------------------------------------------------------
# Anti-ban configuration
# ---------------------------------------------------------------------------

# Conservative rate limits to minimize ban risk
RATE_LIMITS = {
    "page_load_delay_min": 5.0,    # seconds between page loads
    "page_load_delay_max": 12.0,
    "scroll_delay_min": 1.5,
    "scroll_delay_max": 4.0,
    "typing_delay_min": 0.05,      # seconds between keystrokes
    "typing_delay_max": 0.15,
    "max_searches_per_session": 30,
    "max_scrolls_per_search": 8,
    "session_rest_hours": 4,
}


async def human_delay(min_s: float = 1.0, max_s: float = 3.0):
    """Simulate human-like random delay."""
    delay = random.uniform(min_s, max_s)
    # 10% chance of a longer pause (simulating distraction)
    if random.random() < 0.1:
        delay += random.uniform(3.0, 8.0)
    await asyncio.sleep(delay)


async def human_type(page, selector: str, text: str):
    """Type text with human-like delays between keystrokes."""
    element = page.locator(selector)
    await element.click()
    await asyncio.sleep(random.uniform(0.3, 0.8))
    for char in text:
        await element.type(char, delay=random.uniform(
            RATE_LIMITS["typing_delay_min"] * 1000,
            RATE_LIMITS["typing_delay_max"] * 1000,
        ))
        # Occasional longer pause between words
        if char == " " and random.random() < 0.3:
            await asyncio.sleep(random.uniform(0.2, 0.5))


# ---------------------------------------------------------------------------
# Cookie management
# ---------------------------------------------------------------------------

def load_cookies(cookies_path: str) -> list[dict]:
    """Load Facebook cookies from JSON file."""
    with open(cookies_path) as f:
        cookies = json.load(f)

    # Validate required cookies
    cookie_names = {c.get("name", "") for c in cookies}
    required = {"c_user", "xs"}
    missing = required - cookie_names
    if missing:
        raise ValueError(
            f"Missing required Facebook cookies: {missing}. "
            "See references/anti-ban-guide.md for cookie extraction instructions."
        )
    return cookies


def cookies_to_playwright(cookies: list[dict]) -> list[dict]:
    """Convert cookie format to Playwright-compatible format."""
    pw_cookies = []
    for c in cookies:
        pc = {
            "name": c.get("name"),
            "value": c.get("value"),
            "domain": c.get("domain", ".facebook.com"),
            "path": c.get("path", "/"),
        }
        if c.get("expirationDate"):
            pc["expires"] = c["expirationDate"]
        pw_cookies.append(pc)
    return pw_cookies


# ---------------------------------------------------------------------------
# Facebook group search scraper
# ---------------------------------------------------------------------------

class FacebookGroupScraper:
    """Scrape Facebook group search results using Playwright + stealth."""

    def __init__(self, cookies_path: str, proxy: str = None, headless: bool = True):
        self.cookies_path = cookies_path
        self.proxy = proxy
        self.headless = headless
        self.search_count = 0

    async def _setup_browser(self):
        """Initialize Playwright browser with stealth measures."""
        try:
            from playwright.async_api import async_playwright
            from playwright_stealth import stealth_async
        except ImportError:
            raise ImportError(
                "Facebook scraping requires playwright and playwright-stealth.\n"
                "Install: pip install playwright playwright-stealth && python -m playwright install chromium"
            )

        self.playwright = await async_playwright().start()

        launch_options = {
            "headless": self.headless,
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--disable-features=IsolateOrigins,site-per-process",
                "--no-sandbox",
            ],
        }
        if self.proxy:
            launch_options["proxy"] = {"server": self.proxy}

        self.browser = await self.playwright.chromium.launch(**launch_options)
        self.context = await self.browser.new_context(
            viewport={"width": 1366, "height": 768},
            locale="en-US",
            timezone_id="America/New_York",
        )

        # Load cookies
        cookies = load_cookies(self.cookies_path)
        pw_cookies = cookies_to_playwright(cookies)
        await self.context.add_cookies(pw_cookies)

        self.page = await self.context.new_page()
        await stealth_async(self.page)

        # Verify login
        await self.page.goto("https://www.facebook.com/", wait_until="networkidle")
        await asyncio.sleep(random.uniform(2, 4))

        # Check if logged in
        if "login" in self.page.url.lower():
            raise RuntimeError("Facebook login failed — cookies may be expired. Extract fresh cookies.")

        logger.info("Facebook login verified successfully")

    async def _search_groups(self, query: str) -> list[FacebookGroup]:
        """Search Facebook for groups matching the query."""
        if self.search_count >= RATE_LIMITS["max_searches_per_session"]:
            logger.warning("Max searches per session reached, stopping")
            return []

        groups: dict[str, FacebookGroup] = {}
        search_url = f"https://www.facebook.com/search/groups/?q={quote_plus(query)}"

        logger.info(f"Searching Facebook groups: {query}")
        await human_delay(RATE_LIMITS["page_load_delay_min"], RATE_LIMITS["page_load_delay_max"])

        try:
            await self.page.goto(search_url, wait_until="networkidle")
            await asyncio.sleep(random.uniform(2, 5))
        except Exception as e:
            logger.error(f"Failed to load search page: {e}")
            return []

        self.search_count += 1

        # Scroll to load more results
        for scroll_i in range(RATE_LIMITS["max_scrolls_per_search"]):
            # Parse current results
            try:
                content = await self.page.content()
                new_groups = self._parse_group_results(content, query)
                for g in new_groups:
                    if g.url not in groups:
                        groups[g.url] = g
            except Exception as e:
                logger.warning(f"Parse error on scroll {scroll_i}: {e}")

            # Scroll down
            await self.page.evaluate("window.scrollBy(0, window.innerHeight * 0.8)")
            await human_delay(
                RATE_LIMITS["scroll_delay_min"],
                RATE_LIMITS["scroll_delay_max"],
            )

            # Random mouse movement
            await self._random_mouse_move()

        logger.info(f"  Found {len(groups)} groups for '{query}'")
        return list(groups.values())

    def _parse_group_results(self, html: str, query: str) -> list[FacebookGroup]:
        """Parse Facebook group search results from HTML."""
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        groups = []

        # Find group links
        for link in soup.find_all("a", href=True):
            href = link["href"]
            if "/groups/" not in href:
                continue

            # Extract group ID/name from URL
            match = re.search(r"/groups/([^/?#]+)", href)
            if not match:
                continue

            group_slug = match.group(1)
            if group_slug in ("discover", "feed", "create", "search"):
                continue

            canonical_url = f"https://www.facebook.com/groups/{group_slug}"

            # Try to extract group name and metadata from surrounding elements
            parent = link.find_parent("div", recursive=True)
            name = ""
            description = ""
            members = None
            privacy = "unknown"

            if parent:
                # Group name is usually in a span or heading
                name_el = parent.find(["h2", "h3", "span"], string=True)
                if name_el:
                    name = name_el.get_text(strip=True)
                elif link.get_text(strip=True):
                    name = link.get_text(strip=True)

                # Look for member count
                text = parent.get_text(" ", strip=True)
                member_match = re.search(r"([\d,.]+[KkMm]?)\s*members?", text)
                if member_match:
                    members = self._parse_member_count(member_match.group(1))

                # Privacy indicator
                if "public" in text.lower():
                    privacy = "public"
                elif "private" in text.lower():
                    privacy = "private"

                # Description snippet
                desc_parts = [t for t in parent.stripped_strings if len(t) > 30]
                if desc_parts:
                    description = desc_parts[0][:500]

            if not name:
                name = group_slug.replace("-", " ").replace(".", " ").title()

            groups.append(FacebookGroup(
                name=name,
                url=canonical_url,
                description=description,
                members=members,
                privacy=privacy,
                discovered_via="facebook_search",
                raw_snippet=description,
            ))

        return groups

    @staticmethod
    def _parse_member_count(text: str) -> int:
        """Parse member count strings like '2.3K', '1.5M', '2,340'."""
        text = text.strip().replace(",", "")
        multiplier = 1
        if text.upper().endswith("K"):
            multiplier = 1000
            text = text[:-1]
        elif text.upper().endswith("M"):
            multiplier = 1000000
            text = text[:-1]
        try:
            return int(float(text) * multiplier)
        except ValueError:
            return 0

    async def _random_mouse_move(self):
        """Simulate random mouse movement."""
        x = random.randint(100, 1200)
        y = random.randint(100, 600)
        await self.page.mouse.move(x, y)
        await asyncio.sleep(random.uniform(0.1, 0.3))

    async def discover(self, niche: str, location: str = "") -> list[FacebookGroup]:
        """Run the full Facebook group discovery pipeline."""
        await self._setup_browser()

        queries = self._generate_queries(niche, location)
        all_groups: dict[str, FacebookGroup] = {}

        try:
            for qi, query in enumerate(queries, 1):
                logger.info(f"[{qi}/{len(queries)}] Facebook search: {query}")
                groups = await self._search_groups(query)
                for g in groups:
                    if g.url not in all_groups:
                        g.niche_relevance = self._score_relevance(
                            f"{g.name} {g.description}", niche
                        )
                        if location:
                            city = location.split(",")[0].strip().lower()
                            g.location_match = city in f"{g.name} {g.description}".lower()
                        all_groups[g.url] = g

                # Longer pause between searches
                await human_delay(
                    RATE_LIMITS["page_load_delay_min"],
                    RATE_LIMITS["page_load_delay_max"],
                )
        finally:
            await self.browser.close()
            await self.playwright.stop()

        result = list(all_groups.values())
        result.sort(key=lambda g: g.members or 0, reverse=True)
        logger.info(f"Facebook discovery total: {len(result)} unique groups")
        return result

    @staticmethod
    def _generate_queries(niche: str, location: str = "") -> list[str]:
        """Generate Facebook search queries."""
        niche_variants = [niche]
        # Add common synonyms
        synonyms = {
            "dentist": ["dental", "dentistry", "dental practice"],
            "realtor": ["real estate", "real estate agent", "realty"],
            "chiropractor": ["chiropractic"],
            "lawyer": ["attorney", "law firm"],
            "plumber": ["plumbing"],
            "accountant": ["accounting", "CPA"],
            "veterinarian": ["vet", "veterinary"],
            "contractor": ["construction", "remodeling"],
            "insurance": ["insurance agent"],
        }
        for base, syns in synonyms.items():
            if niche.lower() in base or base in niche.lower():
                niche_variants.extend(syns)
                break

        queries = []
        for variant in niche_variants:
            if location:
                queries.append(f"{variant} {location}")
            queries.append(variant)

        return queries[:RATE_LIMITS["max_searches_per_session"]]

    @staticmethod
    def _score_relevance(text: str, niche: str) -> float:
        text_l = text.lower()
        niche_l = niche.lower()
        if niche_l in text_l:
            return 0.8
        words = niche_l.split()
        matches = sum(1 for w in words if w in text_l)
        return min(1.0, matches / max(len(words), 1) * 0.7)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

@click.command()
@click.option("--niche", required=True, help="Business niche to search for")
@click.option("--location", default="", help="City/region to target")
@click.option("--cookies", required=True, help="Path to Facebook cookies JSON file")
@click.option("--proxy", default=None, help="Proxy server URL (e.g. http://user:pass@host:port)")
@click.option("--headless/--no-headless", default=True, help="Run browser in headless mode")
@click.option("--output", default="facebook_results.json", help="Output file path")
def main(niche: str, location: str, cookies: str, proxy: str, headless: bool, output: str):
    """Discover Facebook groups for a given business niche and location."""
    scraper = FacebookGroupScraper(
        cookies_path=cookies,
        proxy=proxy,
        headless=headless,
    )

    groups = asyncio.run(scraper.discover(niche, location))

    with open(output, "w") as f:
        json.dump([asdict(g) for g in groups], f, indent=2, ensure_ascii=False)

    click.echo(f"\nFound {len(groups)} Facebook groups. Saved to {output}")
    click.echo("\nTop 10 by members:")
    for i, g in enumerate(groups[:10], 1):
        members_str = f"{g.members:,}" if g.members else "N/A"
        click.echo(f"  {i}. {g.name} ({members_str} members) [{g.privacy}]")


if __name__ == "__main__":
    main()
