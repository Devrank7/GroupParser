#!/usr/bin/env python3
"""
Facebook group discovery via browser automation.

Simple approach: go to Facebook Groups search, enter queries,
scroll through results, parse 3 key fields per group:
  1. Public / Private
  2. Member count
  3. Posts per day (activity)

Requires Facebook session cookies (c_user + xs).
"""

import asyncio
import json
import os
import re
import random
import logging
from dataclasses import dataclass, asdict
from typing import Optional
from urllib.parse import quote_plus

import click

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data model (only what Facebook search actually shows)
# ---------------------------------------------------------------------------

@dataclass
class FacebookGroup:
    platform: str = "facebook"
    name: str = ""
    url: str = ""
    description: str = ""
    members: Optional[int] = None
    privacy: str = "unknown"           # "public" or "private"
    posts_per_day: Optional[int] = None
    posts_per_day_text: str = ""       # Raw: "90+ posts a day"
    discovered_via: str = "facebook_search"
    niche_relevance: float = 0.0
    location_match: bool = False
    raw_snippet: str = ""


# ---------------------------------------------------------------------------
# Rate limits (conservative to avoid bans)
# ---------------------------------------------------------------------------

RATE_LIMITS = {
    "page_load_delay_min": 5.0,
    "page_load_delay_max": 12.0,
    "scroll_delay_min": 1.5,
    "scroll_delay_max": 4.0,
    "max_searches_per_session": 50,
    "max_scrolls_per_search": 20,
}


async def human_delay(min_s: float = 1.0, max_s: float = 3.0):
    """Random delay with occasional longer pauses."""
    delay = random.uniform(min_s, max_s)
    if random.random() < 0.1:
        delay += random.uniform(3.0, 8.0)
    await asyncio.sleep(delay)


# ---------------------------------------------------------------------------
# Cookie management
# ---------------------------------------------------------------------------

def load_cookies(cookies_path: str) -> list[dict]:
    """Load Facebook cookies from JSON file."""
    with open(cookies_path) as f:
        cookies = json.load(f)

    cookie_names = {c.get("name", "") for c in cookies}
    required = {"c_user", "xs"}
    missing = required - cookie_names
    if missing:
        raise ValueError(
            f"Missing required Facebook cookies: {missing}. "
            "Need c_user + xs cookies from a logged-in Facebook session."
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
# Main scraper
# ---------------------------------------------------------------------------

class FacebookGroupScraper:
    """
    Simple Facebook group search scraper.

    Algorithm:
    1. Log in with cookies
    2. For each search query:
       a. Go to facebook.com/groups/search/groups_home/?q=QUERY
       b. Scroll down, collecting results
       c. Parse: name, url, public/private, members, posts/day
    3. Deduplicate by URL
    4. Return all groups
    """

    def __init__(self, cookies_path: str, proxy: str = None, headless: bool = True):
        self.cookies_path = cookies_path
        self.proxy = proxy
        self.headless = headless
        self.search_count = 0

    async def _setup_browser(self):
        """Initialize browser with stealth measures."""
        try:
            from playwright.async_api import async_playwright
            from playwright_stealth import stealth_async
        except ImportError:
            raise ImportError(
                "Requires: pip install playwright playwright-stealth && python -m playwright install chromium"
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

        if "login" in self.page.url.lower():
            raise RuntimeError("Facebook login failed — cookies may be expired.")

        logger.info("Facebook login OK")

    async def _search_one_query(self, query: str, locale: str = "") -> list[FacebookGroup]:
        """
        Search one query on Facebook Groups search page.

        Goes to: facebook.com/groups/search/groups_home/?q=QUERY&locale=LOCALE
        Scrolls and collects all group cards.
        """
        if self.search_count >= RATE_LIMITS["max_searches_per_session"]:
            logger.warning("Max searches per session reached, stopping")
            return []

        locale_param = f"&locale={locale}" if locale else ""
        search_url = f"https://www.facebook.com/groups/search/groups_home/?q={quote_plus(query)}{locale_param}"

        logger.info(f"  Searching: {query}" + (f" [{locale}]" if locale else ""))
        await human_delay(RATE_LIMITS["page_load_delay_min"], RATE_LIMITS["page_load_delay_max"])

        try:
            await self.page.goto(search_url, wait_until="networkidle")
            await asyncio.sleep(random.uniform(2, 5))
        except Exception as e:
            logger.error(f"  Failed to load search page: {e}")
            return []

        self.search_count += 1

        # Scroll and collect results
        collected: dict[str, FacebookGroup] = {}
        no_new_count = 0

        for scroll_i in range(RATE_LIMITS["max_scrolls_per_search"]):
            try:
                content = await self.page.content()
                new_groups = self._parse_group_cards(content)

                added = 0
                for g in new_groups:
                    if g.url not in collected:
                        collected[g.url] = g
                        added += 1

                if added == 0:
                    no_new_count += 1
                    # Stop early if 3 scrolls in a row found nothing new
                    if no_new_count >= 3:
                        logger.info(f"  No new results after {scroll_i + 1} scrolls, stopping early")
                        break
                else:
                    no_new_count = 0

            except Exception as e:
                logger.warning(f"  Parse error on scroll {scroll_i}: {e}")

            # Scroll down
            await self.page.evaluate("window.scrollBy(0, window.innerHeight * 0.8)")
            await human_delay(RATE_LIMITS["scroll_delay_min"], RATE_LIMITS["scroll_delay_max"])

            # Random mouse movement (anti-detection)
            x = random.randint(100, 1200)
            y = random.randint(100, 600)
            await self.page.mouse.move(x, y)
            await asyncio.sleep(random.uniform(0.1, 0.3))

        logger.info(f"  Found {len(collected)} groups for '{query}'")
        return list(collected.values())

    def _parse_group_cards(self, html: str) -> list[FacebookGroup]:
        """
        Parse Facebook group search results HTML.

        Each group card shows:
          Group Name
          Public · 27K members · 90+ posts a day

        We extract: name, url, privacy, members, posts_per_day.
        """
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        groups = []
        seen_urls = set()

        for link in soup.find_all("a", href=True):
            href = link["href"]
            if "/groups/" not in href:
                continue

            match = re.search(r"/groups/([^/?#]+)", href)
            if not match:
                continue

            group_slug = match.group(1)
            # Skip navigation/meta pages
            if group_slug in ("discover", "feed", "create", "search",
                              "groups_home", "search_results", "join",
                              "notifications", "members", "about", "settings"):
                continue

            canonical_url = f"https://www.facebook.com/groups/{group_slug}"
            if canonical_url in seen_urls:
                continue
            seen_urls.add(canonical_url)

            # Get the group card container
            parent = link.find_parent("div", recursive=True)
            name = ""
            description = ""
            members = None
            privacy = "unknown"
            posts_per_day = None
            posts_per_day_text = ""

            if parent:
                text = parent.get_text(" ", strip=True)

                # Name: heading or link text
                name_el = parent.find(["h2", "h3", "span"], string=True)
                if name_el:
                    name = name_el.get_text(strip=True)
                elif link.get_text(strip=True):
                    name = link.get_text(strip=True)

                # --- THE 3 KEY FIELDS ---

                # 1. Members: "27K members", "8.1K members", "1,700 members"
                member_match = re.search(r"([\d,.]+\s*[KkMm]?)\s*members?", text)
                if member_match:
                    members = self._parse_member_count(member_match.group(1))

                # Also Russian: "27 тыс. участников", "1.2 млн участников"
                if members is None:
                    member_match_ru = re.search(
                        r"([\d,.]+)\s*(?:тыс|млн)?\.?\s*(?:участник|член|подписчик)",
                        text, re.I
                    )
                    if member_match_ru:
                        raw = member_match_ru.group(0)
                        num_str = member_match_ru.group(1).replace(",", ".")
                        try:
                            num = float(num_str)
                            if "млн" in raw:
                                members = int(num * 1_000_000)
                            elif "тыс" in raw:
                                members = int(num * 1_000)
                            else:
                                members = int(num)
                        except ValueError:
                            pass

                # 2. Privacy: "Public" or "Private"
                if re.search(r"\bpublic\b", text, re.I):
                    privacy = "public"
                elif re.search(r"\bprivate\b", text, re.I):
                    privacy = "private"
                # Russian
                elif re.search(r"\b(открыт|публичн)", text, re.I):
                    privacy = "public"
                elif re.search(r"\b(закрыт|частн)", text, re.I):
                    privacy = "private"

                # 3. Posts per day: "90+ posts a day", "10+ posts a day"
                posts_match = re.search(
                    r"(\d+)\+?\s*posts?\s*(?:a|per)\s*day",
                    text, re.I
                )
                if posts_match:
                    posts_per_day = int(posts_match.group(1))
                    posts_per_day_text = posts_match.group(0)

                # Russian: "более 10 публикаций в день"
                if not posts_per_day:
                    posts_match_ru = re.search(
                        r"(?:более\s+)?(\d+)\+?\s*(?:публикаци[йи]|постов?|записе[йи])\s*в\s*день",
                        text, re.I
                    )
                    if posts_match_ru:
                        posts_per_day = int(posts_match_ru.group(1))
                        posts_per_day_text = posts_match_ru.group(0)

                # Weekly → daily conversion: "X posts per week"
                if not posts_per_day:
                    weekly_match = re.search(
                        r"(\d+)\+?\s*posts?\s*(?:a|per)\s*week",
                        text, re.I
                    )
                    if weekly_match:
                        weekly = int(weekly_match.group(1))
                        posts_per_day = max(1, weekly // 7)
                        posts_per_day_text = weekly_match.group(0)

                # Russian weekly: "X публикаций в неделю"
                if not posts_per_day:
                    weekly_match_ru = re.search(
                        r"(?:более\s+)?(\d+)\+?\s*(?:публикаци[йи]|постов?|записе[йи])\s*в\s*неделю",
                        text, re.I
                    )
                    if weekly_match_ru:
                        weekly = int(weekly_match_ru.group(1))
                        posts_per_day = max(1, weekly // 7)
                        posts_per_day_text = weekly_match_ru.group(0)

                # Description: longest text that isn't metadata
                for t in parent.stripped_strings:
                    t_stripped = t.strip()
                    if (len(t_stripped) > 30
                            and "members" not in t_stripped.lower()
                            and "posts a day" not in t_stripped.lower()
                            and "участник" not in t_stripped.lower()):
                        description = t_stripped[:500]
                        break

            if not name:
                name = group_slug.replace("-", " ").replace(".", " ").title()

            groups.append(FacebookGroup(
                name=name,
                url=canonical_url,
                description=description,
                members=members,
                privacy=privacy,
                posts_per_day=posts_per_day,
                posts_per_day_text=posts_per_day_text,
                discovered_via="facebook_search",
                raw_snippet=description,
            ))

        return groups

    @staticmethod
    def _parse_member_count(text: str) -> int:
        """Parse: '2.3K' → 2300, '1.5M' → 1500000, '2,340' → 2340."""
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

    async def discover(self, niche: str, location: str = "") -> list[FacebookGroup]:
        """
        Main entry point: search Facebook for groups.

        Simply generates targeted queries → searches each one →
        collects and deduplicates results.
        """
        await self._setup_browser()

        queries = self._generate_queries(niche, location)
        all_groups: dict[str, FacebookGroup] = {}

        # Auto-detect locale for Cyrillic queries
        locales = [""]
        if re.search(r"[а-яА-ЯёЁ]", f"{niche} {location}"):
            locales = ["ru_RU", ""]

        try:
            for locale in locales:
                for qi, query in enumerate(queries, 1):
                    logger.info(f"[{qi}/{len(queries)}] Facebook Groups search:")
                    groups = await self._search_one_query(query, locale=locale)

                    # Add results (deduplicate by URL)
                    for g in groups:
                        if g.url not in all_groups:
                            g.niche_relevance = self._score_relevance(
                                f"{g.name} {g.description}", niche
                            )
                            if location:
                                city = location.split(",")[0].strip().lower()
                                g.location_match = city in f"{g.name} {g.description}".lower()
                            all_groups[g.url] = g

                    # Pause between queries
                    await human_delay(
                        RATE_LIMITS["page_load_delay_min"],
                        RATE_LIMITS["page_load_delay_max"],
                    )

            logger.info(f"Total: {len(all_groups)} unique groups found")

        finally:
            await self.browser.close()
            await self.playwright.stop()

        result = list(all_groups.values())
        result.sort(key=lambda g: g.members or 0, reverse=True)
        return result

    @staticmethod
    def _generate_queries(niche: str, location: str = "") -> list[str]:
        """
        Generate targeted search queries.

        The key insight: more precise queries = better results.
        Facebook search works best with natural language queries.
        """
        niche_variants = [niche]

        # Add synonyms for known niches
        synonyms = {
            "dentist": ["dental", "dentistry", "dental clinic", "orthodontist"],
            "realtor": ["real estate", "real estate agent", "property", "homes"],
            "chiropractor": ["chiropractic", "spine health"],
            "lawyer": ["attorney", "law firm", "legal"],
            "plumber": ["plumbing", "plumbing service"],
            "electrician": ["electrical", "electrical contractor"],
            "accountant": ["accounting", "CPA", "bookkeeping"],
            "veterinarian": ["vet", "veterinary", "pet health"],
            "contractor": ["construction", "remodeling", "renovation"],
            "insurance": ["insurance agent", "insurance broker"],
            "salon": ["beauty salon", "hair salon", "barbershop", "spa"],
            "restaurant": ["restaurant owner", "food business", "cafe"],
            "fitness": ["gym", "personal trainer", "yoga"],
            "coaching": ["business coach", "life coach", "consulting"],
            "marketing": ["digital marketing", "SMM", "SEO", "lead generation", "SMMA"],
            "ai": ["artificial intelligence", "AI automation", "chatbot", "AI tools"],
            "ecommerce": ["online store", "Shopify", "dropshipping"],
            # Russian
            "стоматолог": ["стоматология", "зубной врач"],
            "риелтор": ["недвижимость", "продажа квартир"],
            "маркетинг": ["маркетолог", "smm", "продвижение", "реклама", "таргет"],
            "бизнес": ["предприниматель", "стартап", "малый бизнес"],
            "фитнес": ["тренер", "спортзал"],
            "красота": ["салон красоты", "парикмахерская", "косметология"],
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

        # Deduplicate while preserving order
        seen = set()
        unique = []
        for q in queries:
            if q.lower() not in seen:
                seen.add(q.lower())
                unique.append(q)

        return unique[:RATE_LIMITS["max_searches_per_session"]]

    @staticmethod
    def _score_relevance(text: str, niche: str) -> float:
        """Simple keyword-based relevance scoring."""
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
@click.option("--niche", required=True, help="Business niche (e.g. 'dentist', 'маркетинг')")
@click.option("--location", default="", help="City/region (e.g. 'Miami', 'Дубай')")
@click.option("--cookies", required=True, help="Path to Facebook cookies JSON")
@click.option("--proxy", default=None, help="Proxy URL (e.g. http://user:pass@host:port)")
@click.option("--headless/--no-headless", default=True, help="Run browser headless")
@click.option("--output", default="facebook_results.json", help="Output file path")
def main(niche: str, location: str, cookies: str, proxy: str, headless: bool, output: str):
    """Search Facebook Groups and extract: name, members, privacy, posts/day."""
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
        ppd = f", {g.posts_per_day}+ posts/day" if g.posts_per_day else ""
        click.echo(f"  {i}. {g.name} ({members_str} members) [{g.privacy}]{ppd}")


if __name__ == "__main__":
    main()
