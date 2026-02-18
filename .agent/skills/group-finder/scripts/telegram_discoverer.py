#!/usr/bin/env python3
"""
Telegram group/channel discovery via Telethon.

Channels (priority order):
1. Google dorking (site:t.me — reuses google_dorker.py)
2. Telethon global search (SearchGlobalRequest)
3. Telethon public contacts search (contacts.SearchRequest)
4. Telegram directory scraping (tgstat.com, combot.org)
5. Member overlap analysis (find groups from known group members)

IMPORTANT: Requires a Telegram session file + api_id/api_hash.
Get credentials at https://my.telegram.org/apps
"""

import asyncio
import json
import os
import re
import sys
import time
import random
import logging
from dataclasses import dataclass, asdict, field
from typing import Optional
from pathlib import Path
from urllib.parse import quote_plus

import click
import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class TelegramGroup:
    platform: str = "telegram"
    name: str = ""
    url: str = ""
    username: str = ""
    title: str = ""
    description: str = ""
    members: int = 0
    group_type: str = "group"  # group, supergroup, channel, megagroup
    is_public: bool = True
    discovered_via: str = ""
    niche_relevance: float = 0.0
    location_match: bool = False
    raw_snippet: str = ""
    telegram_id: int = 0
    verified: bool = False
    scam: bool = False


# ---------------------------------------------------------------------------
# Anti-ban configuration
# ---------------------------------------------------------------------------

RATE_LIMITS = {
    "search_delay_min": 30.0,       # seconds between Telethon searches
    "search_delay_max": 60.0,
    "directory_delay_min": 5.0,     # seconds between directory page loads
    "directory_delay_max": 12.0,
    "member_scan_delay_min": 3.0,   # seconds between member scans
    "member_scan_delay_max": 8.0,
    "max_searches_per_session": 50,
    "max_member_scans": 20,
    "flood_wait_buffer": 1.2,       # multiply FloodWait seconds by this
}


async def human_delay(min_s: float = 1.0, max_s: float = 3.0):
    """Simulate human-like random delay."""
    delay = random.uniform(min_s, max_s)
    # 10% chance of a longer pause (simulating distraction)
    if random.random() < 0.1:
        delay += random.uniform(5.0, 15.0)
    await asyncio.sleep(delay)


# ---------------------------------------------------------------------------
# Niche synonyms (shared vocabulary across all discoverers)
# ---------------------------------------------------------------------------

NICHE_SYNONYMS: dict[str, list[str]] = {
    "dentist": ["dental", "dentistry", "dental practice", "dental clinic", "dental office", "oral health", "stomatology"],
    "realtor": ["real estate", "real estate agent", "realty", "property agent", "housing", "property"],
    "real_estate": ["real estate", "realtor", "property", "homes", "realty", "housing"],
    "chiropractor": ["chiropractic", "chiropractic care", "spine health"],
    "lawyer": ["attorney", "law firm", "legal", "legal practice", "advocate"],
    "plumber": ["plumbing", "plumbing service"],
    "electrician": ["electrical", "electrical contractor", "electrical service"],
    "accountant": ["accounting", "CPA", "bookkeeping", "tax preparation"],
    "veterinarian": ["vet", "veterinary", "animal clinic", "pet health"],
    "contractor": ["general contractor", "construction", "home improvement", "remodeling", "builder"],
    "insurance": ["insurance agent", "insurance broker", "insurance agency"],
    "salon": ["beauty salon", "hair salon", "beauty studio", "hairdresser", "stylist", "barbershop", "spa"],
    "beauty": ["beauty salon", "beauty studio", "cosmetics", "skincare", "esthetics", "makeup artist"],
    "restaurant": ["restaurant", "food", "cafe", "dining", "catering", "bistro", "chef", "hospitality"],
    "hotel": ["hotel", "hospitality", "resort", "accommodation", "lodging", "inn", "hostel"],
    "real estate": ["property", "housing", "realty", "homes", "apartments", "realtor"],
}


def expand_niche(niche: str) -> list[str]:
    """Expand a niche into related keywords for broader search."""
    keywords = [niche]
    niche_lower = niche.lower()
    for base, syns in NICHE_SYNONYMS.items():
        if niche_lower in base or base in niche_lower:
            keywords.extend(syns)
            break
    # Deduplicate while preserving order
    seen = set()
    unique = []
    for kw in keywords:
        if kw.lower() not in seen:
            seen.add(kw.lower())
            unique.append(kw)
    return unique


# ---------------------------------------------------------------------------
# Channel 1: Google dorking for t.me links
# ---------------------------------------------------------------------------

class GoogleDorkChannel:
    """Discover Telegram groups via Google dorking (site:t.me)."""

    def __init__(self, config: dict):
        self.config = config

    def discover(self, niche: str, location: str = "") -> list[TelegramGroup]:
        """Run Google dorking for Telegram groups."""
        try:
            from google_dorker import GoogleDorker as BaseDorker
        except ImportError:
            logger.warning(
                "google_dorker.py not found in path. "
                "Skipping Google dork channel for Telegram."
            )
            return []

        keywords = expand_niche(niche)
        groups: dict[str, TelegramGroup] = {}

        queries = self._generate_dork_queries(keywords, location)
        logger.info(f"Google dork: generated {len(queries)} queries for Telegram")

        # Use SerpAPI or direct scraping backends from google_dorker
        backends = self._init_backends()
        if not backends:
            logger.warning("No search backends available for Google dorking")
            return []

        for qi, query in enumerate(queries, 1):
            logger.info(f"  [{qi}/{len(queries)}] {query}")

            raw_results = []
            for backend_name, backend in backends:
                try:
                    raw_results = backend.search(query, num_results=50)
                    if raw_results:
                        logger.info(f"    {backend_name}: {len(raw_results)} results")
                        break
                except Exception as e:
                    logger.warning(f"    {backend_name} failed: {e}")
                    continue

            for r in raw_results:
                url = r.get("url", "")
                canonical = self._parse_telegram_url(url)
                if not canonical:
                    continue

                username = canonical.replace("https://t.me/", "")
                if username in groups:
                    continue

                group = TelegramGroup(
                    name=r.get("title", username),
                    url=canonical,
                    username=username,
                    title=r.get("title", ""),
                    description=r.get("snippet", ""),
                    discovered_via="google_dork",
                    raw_snippet=r.get("snippet", ""),
                )
                group.niche_relevance = _score_relevance(
                    f"{group.name} {group.description}", niche
                )
                if location:
                    city = location.split(",")[0].strip().lower()
                    group.location_match = city in f"{group.name} {group.description}".lower()

                groups[username] = group

            time.sleep(random.uniform(2.0, 5.0))

        result = list(groups.values())
        logger.info(f"Google dork channel: {len(result)} Telegram groups found")
        return result

    def _generate_dork_queries(self, keywords: list[str], location: str) -> list[str]:
        """Generate Google dork queries targeting t.me links."""
        queries = []
        location_variants = []
        if location:
            location_variants.append(location)
            if "," in location:
                location_variants.append(location.split(",")[0].strip())

        for kw in keywords[:8]:
            if location_variants:
                for loc in location_variants:
                    queries.append(f'site:t.me "{kw}" "{loc}"')
            queries.append(f'site:t.me "{kw}"')

        # OR-combined broader query
        if len(keywords) > 1:
            or_part = " OR ".join(f'"{kw}"' for kw in keywords[:5])
            if location_variants:
                queries.append(f'site:t.me ({or_part}) "{location_variants[0]}"')
            else:
                queries.append(f'site:t.me ({or_part})')

        # Telegram directory dorks
        for kw in keywords[:3]:
            if location_variants:
                queries.append(f'site:tgstat.com "{kw}" "{location_variants[0]}"')
            queries.append(f'site:tgstat.com "{kw}"')

        return queries[:30]

    @staticmethod
    def _parse_telegram_url(url: str) -> Optional[str]:
        """Extract canonical t.me URL from a search result."""
        patterns = [
            r"t\.me/([A-Za-z0-9_]+)",
            r"telegram\.me/([A-Za-z0-9_]+)",
        ]
        for pat in patterns:
            m = re.search(pat, url)
            if m:
                username = m.group(1)
                # Skip known non-group paths
                if username.lower() in (
                    "share", "addstickers", "joinchat", "addtheme",
                    "proxy", "socks", "setlanguage", "iv", "login",
                ):
                    return None
                return f"https://t.me/{username}"
        return None

    def _init_backends(self) -> list:
        """Initialize search backends (reuse from google_dorker if available)."""
        backends = []
        try:
            from google_dorker import SerpAPIBackend, GoogleCSEBackend, DirectGoogleBackend

            serpapi_key = self.config.get("serpapi_key") or os.getenv("SERPAPI_KEY")
            if serpapi_key:
                backends.append(("serpapi", SerpAPIBackend(serpapi_key)))

            cse_key = self.config.get("google_cse_key") or os.getenv("GOOGLE_CSE_KEY")
            cse_cx = self.config.get("google_cse_cx") or os.getenv("GOOGLE_CSE_CX")
            if cse_key and cse_cx:
                backends.append(("google_cse", GoogleCSEBackend(cse_key, cse_cx)))

            backends.append(("direct", DirectGoogleBackend()))
        except ImportError:
            logger.warning("Could not import google_dorker backends")
        return backends


# ---------------------------------------------------------------------------
# Channel 2: Telethon global search (SearchGlobalRequest)
# ---------------------------------------------------------------------------

class TelethonGlobalSearchChannel:
    """
    Search public Telegram groups/channels using Telethon's
    messages.SearchGlobal (searches across all public chats).
    """

    def __init__(self, client):
        """
        Args:
            client: An authenticated TelegramClient instance.
        """
        self.client = client
        self.search_count = 0

    async def discover(self, niche: str, location: str = "") -> list[TelegramGroup]:
        """Run global search for Telegram groups."""
        from telethon.tl.functions.messages import SearchGlobalRequest
        from telethon.tl.types import (
            InputMessagesFilterEmpty,
            Channel,
            Chat,
        )
        from telethon.errors import FloodWaitError

        keywords = expand_niche(niche)
        groups: dict[str, TelegramGroup] = {}

        # Build search queries
        queries = []
        for kw in keywords[:10]:
            if location:
                queries.append(f"{kw} {location}")
            queries.append(kw)

        for qi, query in enumerate(queries, 1):
            if self.search_count >= RATE_LIMITS["max_searches_per_session"]:
                logger.warning("Max searches per session reached (global search)")
                break

            logger.info(f"  [{qi}/{len(queries)}] Global search: {query}")
            self.search_count += 1

            try:
                result = await self.client(SearchGlobalRequest(
                    q=query,
                    filter=InputMessagesFilterEmpty(),
                    min_date=None,
                    max_date=None,
                    offset_rate=0,
                    offset_peer=await self.client.get_input_entity("me"),
                    offset_id=0,
                    limit=100,
                ))

                # Extract unique chats from results
                for chat in result.chats:
                    if isinstance(chat, Channel):
                        username = getattr(chat, "username", None) or ""
                        if not username:
                            continue

                        if username in groups:
                            continue

                        group_type = "channel"
                        if chat.megagroup:
                            group_type = "supergroup"
                        elif getattr(chat, "gigagroup", False):
                            group_type = "megagroup"

                        members_count = getattr(chat, "participants_count", 0) or 0

                        tg_group = TelegramGroup(
                            name=chat.title or username,
                            url=f"https://t.me/{username}",
                            username=username,
                            title=chat.title or "",
                            members=members_count,
                            group_type=group_type,
                            is_public=not getattr(chat, "restricted", False),
                            discovered_via="telethon_global_search",
                            telegram_id=chat.id,
                            verified=getattr(chat, "verified", False),
                            scam=getattr(chat, "scam", False),
                        )

                        # Get full info for description
                        try:
                            full = await self.client.get_entity(username)
                            if hasattr(full, "about"):
                                tg_group.description = full.about or ""
                        except Exception:
                            pass

                        tg_group.niche_relevance = _score_relevance(
                            f"{tg_group.name} {tg_group.title} {tg_group.description}",
                            niche,
                        )
                        if location:
                            city = location.split(",")[0].strip().lower()
                            text = f"{tg_group.name} {tg_group.description}".lower()
                            tg_group.location_match = city in text

                        groups[username] = tg_group

                logger.info(f"    Found {len(result.chats)} chats, "
                           f"{len(groups)} unique groups total")

            except FloodWaitError as e:
                wait_time = int(e.seconds * RATE_LIMITS["flood_wait_buffer"])
                logger.warning(f"FloodWaitError: waiting {wait_time}s")
                await asyncio.sleep(wait_time)
            except Exception as e:
                logger.error(f"Global search error: {e}")

            # Rate limiting between searches
            await human_delay(
                RATE_LIMITS["search_delay_min"],
                RATE_LIMITS["search_delay_max"],
            )

        result_list = list(groups.values())
        logger.info(f"Global search channel: {len(result_list)} groups found")
        return result_list


# ---------------------------------------------------------------------------
# Channel 3: Telethon contacts search (contacts.SearchRequest)
# ---------------------------------------------------------------------------

class TelethonContactsSearchChannel:
    """
    Search public Telegram groups via contacts.Search API.
    This is the same search used in the Telegram app's global search bar.
    """

    def __init__(self, client):
        self.client = client
        self.search_count = 0

    async def discover(self, niche: str, location: str = "") -> list[TelegramGroup]:
        """Run contacts.Search for Telegram groups."""
        from telethon.tl.functions.contacts import SearchRequest
        from telethon.tl.types import Channel, Chat
        from telethon.errors import FloodWaitError

        keywords = expand_niche(niche)
        groups: dict[str, TelegramGroup] = {}

        queries = []
        for kw in keywords[:8]:
            if location:
                queries.append(f"{kw} {location}")
            queries.append(kw)

        for qi, query in enumerate(queries, 1):
            if self.search_count >= RATE_LIMITS["max_searches_per_session"]:
                logger.warning("Max searches per session reached (contacts search)")
                break

            logger.info(f"  [{qi}/{len(queries)}] Contacts search: {query}")
            self.search_count += 1

            try:
                result = await self.client(SearchRequest(
                    q=query,
                    limit=100,
                ))

                for chat in result.chats:
                    if isinstance(chat, Channel):
                        username = getattr(chat, "username", None) or ""
                        if not username:
                            continue
                        if username in groups:
                            continue

                        group_type = "channel"
                        if chat.megagroup:
                            group_type = "supergroup"

                        members_count = getattr(chat, "participants_count", 0) or 0

                        tg_group = TelegramGroup(
                            name=chat.title or username,
                            url=f"https://t.me/{username}",
                            username=username,
                            title=chat.title or "",
                            members=members_count,
                            group_type=group_type,
                            is_public=True,
                            discovered_via="telethon_contacts_search",
                            telegram_id=chat.id,
                            verified=getattr(chat, "verified", False),
                            scam=getattr(chat, "scam", False),
                        )

                        tg_group.niche_relevance = _score_relevance(
                            f"{tg_group.name} {tg_group.title}",
                            niche,
                        )
                        if location:
                            city = location.split(",")[0].strip().lower()
                            tg_group.location_match = city in f"{tg_group.name} {tg_group.title}".lower()

                        groups[username] = tg_group

                logger.info(f"    Found {len(result.chats)} chats")

            except FloodWaitError as e:
                wait_time = int(e.seconds * RATE_LIMITS["flood_wait_buffer"])
                logger.warning(f"FloodWaitError: waiting {wait_time}s")
                await asyncio.sleep(wait_time)
            except Exception as e:
                logger.error(f"Contacts search error: {e}")

            await human_delay(
                RATE_LIMITS["search_delay_min"],
                RATE_LIMITS["search_delay_max"],
            )

        result_list = list(groups.values())
        logger.info(f"Contacts search channel: {len(result_list)} groups found")
        return result_list


# ---------------------------------------------------------------------------
# Channel 4: Telegram directory scraping (tgstat.com, combot.org)
# ---------------------------------------------------------------------------

class DirectoryScrapingChannel:
    """Scrape Telegram directory sites for group listings."""

    def __init__(self, config: dict):
        self.config = config
        self.client = httpx.Client(
            timeout=30,
            follow_redirects=True,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
            },
        )

    def discover(self, niche: str, location: str = "") -> list[TelegramGroup]:
        """Scrape Telegram directories for groups matching niche."""
        groups: dict[str, TelegramGroup] = {}

        # tgstat.com
        tgstat_groups = self._scrape_tgstat(niche, location)
        for g in tgstat_groups:
            if g.username not in groups:
                groups[g.username] = g

        # combot.org
        combot_groups = self._scrape_combot(niche, location)
        for g in combot_groups:
            if g.username not in groups:
                groups[g.username] = g

        result = list(groups.values())
        logger.info(f"Directory scraping channel: {len(result)} groups found")
        return result

    def _scrape_tgstat(self, niche: str, location: str = "") -> list[TelegramGroup]:
        """Scrape tgstat.com for Telegram groups."""
        groups = []
        keywords = expand_niche(niche)

        for kw in keywords[:5]:
            query = f"{kw} {location}".strip() if location else kw
            url = f"https://tgstat.com/search?q={quote_plus(query)}&type=groups"

            logger.info(f"  tgstat.com: searching '{query}'")
            try:
                resp = self.client.get(url)
                if resp.status_code != 200:
                    logger.warning(f"    tgstat returned {resp.status_code}")
                    continue

                parsed = self._parse_tgstat_html(resp.text, niche, location)
                groups.extend(parsed)
                logger.info(f"    Found {len(parsed)} groups")

            except Exception as e:
                logger.warning(f"    tgstat error: {e}")

            time.sleep(random.uniform(
                RATE_LIMITS["directory_delay_min"],
                RATE_LIMITS["directory_delay_max"],
            ))

        return groups

    def _parse_tgstat_html(self, html: str, niche: str, location: str) -> list[TelegramGroup]:
        """Parse tgstat.com search results HTML."""
        groups = []
        try:
            from bs4 import BeautifulSoup
        except ImportError:
            logger.warning("bs4 not installed, skipping tgstat parsing")
            return groups

        soup = BeautifulSoup(html, "html.parser")

        # tgstat uses card-like elements for search results
        for card in soup.select(".peer-item, .list-group-item, [class*='channel-card']"):
            link = card.select_one("a[href*='t.me/'], a[href*='tgstat.com/channel/']")
            if not link:
                continue

            href = link.get("href", "")
            username = ""

            # Extract username from t.me link
            tm_match = re.search(r"t\.me/([A-Za-z0-9_]+)", href)
            if tm_match:
                username = tm_match.group(1)
            else:
                # Try tgstat channel path
                tg_match = re.search(r"tgstat\.com/channel/@?([A-Za-z0-9_]+)", href)
                if tg_match:
                    username = tg_match.group(1)

            if not username:
                continue

            # Extract metadata
            name_el = card.select_one("h4, h5, .channel-name, .peer-title")
            name = name_el.get_text(strip=True) if name_el else username

            desc_el = card.select_one(".peer-description, .channel-desc, p")
            description = desc_el.get_text(strip=True)[:500] if desc_el else ""

            members = 0
            members_el = card.select_one(".peer-members, .subscribers, [class*='member']")
            if members_el:
                members = _parse_member_count(members_el.get_text(strip=True))

            group = TelegramGroup(
                name=name,
                url=f"https://t.me/{username}",
                username=username,
                title=name,
                description=description,
                members=members,
                discovered_via="tgstat_directory",
                raw_snippet=description,
            )
            group.niche_relevance = _score_relevance(
                f"{name} {description}", niche
            )
            if location:
                city = location.split(",")[0].strip().lower()
                group.location_match = city in f"{name} {description}".lower()

            groups.append(group)

        return groups

    def _scrape_combot(self, niche: str, location: str = "") -> list[TelegramGroup]:
        """Scrape combot.org catalog for Telegram groups."""
        groups = []
        keywords = expand_niche(niche)

        for kw in keywords[:3]:
            query = f"{kw} {location}".strip() if location else kw
            url = f"https://combot.org/telegram/top/groups?q={quote_plus(query)}"

            logger.info(f"  combot.org: searching '{query}'")
            try:
                resp = self.client.get(url)
                if resp.status_code != 200:
                    logger.warning(f"    combot returned {resp.status_code}")
                    continue

                parsed = self._parse_combot_html(resp.text, niche, location)
                groups.extend(parsed)
                logger.info(f"    Found {len(parsed)} groups")

            except Exception as e:
                logger.warning(f"    combot error: {e}")

            time.sleep(random.uniform(
                RATE_LIMITS["directory_delay_min"],
                RATE_LIMITS["directory_delay_max"],
            ))

        return groups

    def _parse_combot_html(self, html: str, niche: str, location: str) -> list[TelegramGroup]:
        """Parse combot.org catalog HTML."""
        groups = []
        try:
            from bs4 import BeautifulSoup
        except ImportError:
            return groups

        soup = BeautifulSoup(html, "html.parser")

        for card in soup.select(".list-group-item, .group-card, tr"):
            link = card.select_one("a[href*='t.me/']")
            if not link:
                continue

            href = link.get("href", "")
            tm_match = re.search(r"t\.me/([A-Za-z0-9_]+)", href)
            if not tm_match:
                continue
            username = tm_match.group(1)

            name = link.get_text(strip=True) or username
            description = ""
            desc_el = card.select_one(".description, p, td:nth-child(2)")
            if desc_el:
                description = desc_el.get_text(strip=True)[:500]

            members = 0
            members_el = card.select_one(".members, .participants, td:nth-child(3)")
            if members_el:
                members = _parse_member_count(members_el.get_text(strip=True))

            group = TelegramGroup(
                name=name,
                url=f"https://t.me/{username}",
                username=username,
                title=name,
                description=description,
                members=members,
                discovered_via="combot_directory",
                raw_snippet=description,
            )
            group.niche_relevance = _score_relevance(
                f"{name} {description}", niche
            )
            if location:
                city = location.split(",")[0].strip().lower()
                group.location_match = city in f"{name} {description}".lower()

            groups.append(group)

        return groups


# ---------------------------------------------------------------------------
# Channel 5: Member overlap analysis
# ---------------------------------------------------------------------------

class MemberOverlapChannel:
    """
    Find new groups by analyzing members of known groups.
    If members of a known niche group are also in other groups,
    those groups are likely relevant.
    """

    def __init__(self, client):
        self.client = client

    async def discover(
        self,
        seed_groups: list[TelegramGroup],
        niche: str,
        location: str = "",
        max_seed_groups: int = 5,
        max_members_per_group: int = 100,
    ) -> list[TelegramGroup]:
        """Find groups by member overlap analysis."""
        from telethon.tl.functions.channels import GetParticipantsRequest
        from telethon.tl.types import (
            ChannelParticipantsSearch,
            Channel,
        )
        from telethon.errors import (
            FloodWaitError,
            ChatAdminRequiredError,
            ChannelPrivateError,
        )

        discovered: dict[str, TelegramGroup] = {}
        seeds = [g for g in seed_groups if g.group_type in ("supergroup", "megagroup")]
        seeds = seeds[:max_seed_groups]

        if not seeds:
            logger.info("No supergroup seeds available for member overlap analysis")
            return []

        logger.info(f"Member overlap: analyzing {len(seeds)} seed groups")

        for si, seed in enumerate(seeds, 1):
            logger.info(f"  [{si}/{len(seeds)}] Scanning members of: {seed.name}")

            try:
                entity = await self.client.get_entity(seed.username)
                if not isinstance(entity, Channel):
                    continue

                # Get a sample of members
                participants = await self.client(GetParticipantsRequest(
                    channel=entity,
                    filter=ChannelParticipantsSearch(""),
                    offset=0,
                    limit=max_members_per_group,
                    hash=0,
                ))

                member_ids = [
                    p.id for p in participants.users
                    if not getattr(p, "bot", False)
                    and not getattr(p, "deleted", False)
                ]

                logger.info(f"    Got {len(member_ids)} members")

                # For each member, check what other groups they're in
                # (This requires the user to be accessible and have public groups)
                scan_count = 0
                for member_id in member_ids[:RATE_LIMITS["max_member_scans"]]:
                    scan_count += 1

                    try:
                        # Get user's common chats
                        from telethon.tl.functions.messages import GetCommonChatsRequest
                        common = await self.client(GetCommonChatsRequest(
                            user_id=member_id,
                            max_id=0,
                            limit=100,
                        ))

                        for chat in common.chats:
                            if isinstance(chat, Channel):
                                username = getattr(chat, "username", None) or ""
                                if not username:
                                    continue
                                if username == seed.username:
                                    continue
                                if username in discovered:
                                    continue

                                group_type = "channel"
                                if chat.megagroup:
                                    group_type = "supergroup"

                                tg_group = TelegramGroup(
                                    name=chat.title or username,
                                    url=f"https://t.me/{username}",
                                    username=username,
                                    title=chat.title or "",
                                    members=getattr(chat, "participants_count", 0) or 0,
                                    group_type=group_type,
                                    is_public=True,
                                    discovered_via="member_overlap",
                                    telegram_id=chat.id,
                                )

                                tg_group.niche_relevance = _score_relevance(
                                    f"{tg_group.name} {tg_group.title}", niche
                                )
                                if location:
                                    city = location.split(",")[0].strip().lower()
                                    tg_group.location_match = city in tg_group.name.lower()

                                discovered[username] = tg_group

                    except (FloodWaitError) as e:
                        wait_time = int(e.seconds * RATE_LIMITS["flood_wait_buffer"])
                        logger.warning(f"FloodWaitError: waiting {wait_time}s")
                        await asyncio.sleep(wait_time)
                    except Exception:
                        # Many users restrict common chats
                        pass

                    await human_delay(
                        RATE_LIMITS["member_scan_delay_min"],
                        RATE_LIMITS["member_scan_delay_max"],
                    )

            except ChatAdminRequiredError:
                logger.warning(f"    Admin required to view members of {seed.name}")
            except ChannelPrivateError:
                logger.warning(f"    Cannot access private group {seed.name}")
            except FloodWaitError as e:
                wait_time = int(e.seconds * RATE_LIMITS["flood_wait_buffer"])
                logger.warning(f"FloodWaitError: waiting {wait_time}s")
                await asyncio.sleep(wait_time)
            except Exception as e:
                logger.error(f"    Error scanning {seed.name}: {e}")

            await human_delay(
                RATE_LIMITS["search_delay_min"],
                RATE_LIMITS["search_delay_max"],
            )

        result = list(discovered.values())
        logger.info(f"Member overlap channel: {len(result)} groups discovered")
        return result


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

class TelegramDiscoverer:
    """
    Orchestrates Telegram group discovery across all channels.

    Merges results from Google dorking, Telethon global search,
    contacts search, directory scraping, and member overlap.
    """

    def __init__(
        self,
        session_path: str,
        api_id: int,
        api_hash: str,
        config: dict = None,
        proxy: dict = None,
    ):
        self.session_path = session_path
        self.api_id = api_id
        self.api_hash = api_hash
        self.config = config or {}
        self.proxy = proxy
        self.client = None

    async def _init_client(self):
        """Initialize and connect the Telethon client."""
        from telethon import TelegramClient

        connect_params = {}
        if self.proxy:
            connect_params["proxy"] = self.proxy

        self.client = TelegramClient(
            self.session_path,
            self.api_id,
            self.api_hash,
            **connect_params,
        )
        await self.client.connect()

        if not await self.client.is_user_authorized():
            raise RuntimeError(
                "Telegram session not authorized. "
                "Run the client interactively first to create a session file:\n"
                "  python -c \"from telethon.sync import TelegramClient; "
                "c = TelegramClient('session', API_ID, 'API_HASH'); "
                "c.start(); c.disconnect()\""
            )

        me = await self.client.get_me()
        logger.info(f"Telegram client connected as: {me.first_name} (ID: {me.id})")

    async def discover(
        self,
        niche: str,
        location: str = "",
        skip_google: bool = False,
        skip_directories: bool = False,
        skip_member_overlap: bool = False,
    ) -> list[TelegramGroup]:
        """
        Run the full Telegram group discovery pipeline.

        Channels executed in order:
        1. Google dorking (no Telegram API needed)
        2. Telethon global search
        3. Telethon contacts search
        4. Directory scraping (tgstat.com, combot.org)
        5. Member overlap analysis (uses results from above as seeds)
        """
        all_groups: dict[str, TelegramGroup] = {}

        # Channel 1: Google dorking (doesn't need Telethon client)
        if not skip_google:
            logger.info("=" * 60)
            logger.info("CHANNEL 1: Google Dorking (site:t.me)")
            logger.info("=" * 60)
            try:
                dork_channel = GoogleDorkChannel(self.config)
                dork_groups = dork_channel.discover(niche, location)
                for g in dork_groups:
                    if g.username and g.username not in all_groups:
                        all_groups[g.username] = g
                logger.info(f"After Google dorking: {len(all_groups)} unique groups")
            except Exception as e:
                logger.error(f"Google dorking failed: {e}")

        # Initialize Telethon client for channels 2-5
        try:
            await self._init_client()
        except Exception as e:
            logger.error(f"Telethon client init failed: {e}")
            logger.info("Continuing with non-API channels only...")
            # Still try directory scraping without client
            if not skip_directories:
                try:
                    dir_channel = DirectoryScrapingChannel(self.config)
                    dir_groups = dir_channel.discover(niche, location)
                    for g in dir_groups:
                        if g.username and g.username not in all_groups:
                            all_groups[g.username] = g
                except Exception as e2:
                    logger.error(f"Directory scraping also failed: {e2}")

            result = list(all_groups.values())
            result.sort(key=lambda g: g.members, reverse=True)
            return result

        try:
            # Channel 2: Telethon global search
            logger.info("=" * 60)
            logger.info("CHANNEL 2: Telethon Global Search")
            logger.info("=" * 60)
            try:
                global_channel = TelethonGlobalSearchChannel(self.client)
                global_groups = await global_channel.discover(niche, location)
                for g in global_groups:
                    if g.username and g.username not in all_groups:
                        all_groups[g.username] = g
                    elif g.username in all_groups:
                        all_groups[g.username] = _merge_telegram_groups(
                            all_groups[g.username], g
                        )
                logger.info(f"After global search: {len(all_groups)} unique groups")
            except Exception as e:
                logger.error(f"Global search failed: {e}")

            # Channel 3: Contacts search
            logger.info("=" * 60)
            logger.info("CHANNEL 3: Telethon Contacts Search")
            logger.info("=" * 60)
            try:
                contacts_channel = TelethonContactsSearchChannel(self.client)
                contacts_groups = await contacts_channel.discover(niche, location)
                for g in contacts_groups:
                    if g.username and g.username not in all_groups:
                        all_groups[g.username] = g
                    elif g.username in all_groups:
                        all_groups[g.username] = _merge_telegram_groups(
                            all_groups[g.username], g
                        )
                logger.info(f"After contacts search: {len(all_groups)} unique groups")
            except Exception as e:
                logger.error(f"Contacts search failed: {e}")

            # Channel 4: Directory scraping
            if not skip_directories:
                logger.info("=" * 60)
                logger.info("CHANNEL 4: Directory Scraping")
                logger.info("=" * 60)
                try:
                    dir_channel = DirectoryScrapingChannel(self.config)
                    dir_groups = dir_channel.discover(niche, location)
                    for g in dir_groups:
                        if g.username and g.username not in all_groups:
                            all_groups[g.username] = g
                        elif g.username in all_groups:
                            all_groups[g.username] = _merge_telegram_groups(
                                all_groups[g.username], g
                            )
                    logger.info(f"After directory scraping: {len(all_groups)} unique groups")
                except Exception as e:
                    logger.error(f"Directory scraping failed: {e}")

            # Channel 5: Member overlap
            if not skip_member_overlap and len(all_groups) > 0:
                logger.info("=" * 60)
                logger.info("CHANNEL 5: Member Overlap Analysis")
                logger.info("=" * 60)
                try:
                    overlap_channel = MemberOverlapChannel(self.client)
                    seeds = sorted(
                        all_groups.values(),
                        key=lambda g: g.members,
                        reverse=True,
                    )
                    overlap_groups = await overlap_channel.discover(
                        seeds, niche, location
                    )
                    for g in overlap_groups:
                        if g.username and g.username not in all_groups:
                            all_groups[g.username] = g
                    logger.info(f"After member overlap: {len(all_groups)} unique groups")
                except Exception as e:
                    logger.error(f"Member overlap failed: {e}")

        finally:
            if self.client:
                await self.client.disconnect()

        # Filter out scam accounts
        all_groups = {
            k: v for k, v in all_groups.items()
            if not v.scam
        }

        result = list(all_groups.values())
        result.sort(key=lambda g: g.members, reverse=True)
        logger.info(f"Telegram discovery total: {len(result)} unique groups/channels")
        return result


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _score_relevance(text: str, niche: str) -> float:
    """Score text relevance to niche (0.0 to 1.0)."""
    text_l = text.lower()
    niche_l = niche.lower()
    if niche_l in text_l:
        return 0.8
    # Check expanded keywords
    keywords = expand_niche(niche)
    matches = sum(1 for kw in keywords if kw.lower() in text_l)
    return min(1.0, matches / max(len(keywords), 1) * 0.7)


def _parse_member_count(text: str) -> int:
    """Parse member count strings like '2.3K', '1.5M', '2,340'."""
    # Extract numeric part
    match = re.search(r"([\d,.]+)\s*([KkMm])?", text)
    if not match:
        return 0
    num_str = match.group(1).replace(",", "")
    suffix = (match.group(2) or "").upper()
    multiplier = 1
    if suffix == "K":
        multiplier = 1000
    elif suffix == "M":
        multiplier = 1000000
    try:
        return int(float(num_str) * multiplier)
    except ValueError:
        return 0


def _merge_telegram_groups(existing: TelegramGroup, new: TelegramGroup) -> TelegramGroup:
    """Merge two records for the same group, keeping the richest data."""
    if not existing.description and new.description:
        existing.description = new.description
    if not existing.title and new.title:
        existing.title = new.title
    if new.members > existing.members:
        existing.members = new.members
    if new.niche_relevance > existing.niche_relevance:
        existing.niche_relevance = new.niche_relevance
    if new.location_match and not existing.location_match:
        existing.location_match = True
    if new.telegram_id and not existing.telegram_id:
        existing.telegram_id = new.telegram_id
    # Track all discovery sources
    existing_sources = set(existing.discovered_via.split("+"))
    new_sources = set(new.discovered_via.split("+"))
    existing.discovered_via = "+".join(sorted(existing_sources | new_sources))
    return existing


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

@click.command()
@click.option("--niche", required=True, help="Business niche to search for (e.g. 'dentist', 'realtor')")
@click.option("--location", default="", help="City/region to target (e.g. 'Dubai', 'Chicago, IL')")
@click.option("--session", required=True, help="Path to Telethon session file (e.g. session.session)")
@click.option("--api-id", required=True, type=int, help="Telegram API ID from my.telegram.org")
@click.option("--api-hash", required=True, help="Telegram API hash from my.telegram.org")
@click.option("--config", "config_path", default="config.json", help="Path to config file")
@click.option("--output", default="telegram_results.json", help="Output file path")
@click.option("--skip-google", is_flag=True, help="Skip Google dorking channel")
@click.option("--skip-directories", is_flag=True, help="Skip directory scraping channel")
@click.option("--skip-member-overlap", is_flag=True, help="Skip member overlap analysis")
def main(
    niche: str,
    location: str,
    session: str,
    api_id: int,
    api_hash: str,
    config_path: str,
    output: str,
    skip_google: bool,
    skip_directories: bool,
    skip_member_overlap: bool,
):
    """
    Discover Telegram groups and channels for a given business niche.

    Requires a Telegram session file and API credentials.
    Get credentials at https://my.telegram.org/apps

    Examples:

        python telegram_discoverer.py --niche "dentist" --location "Dubai" \\
            --session my_session --api-id 12345 --api-hash abc123

        python telegram_discoverer.py --niche "realtor" --location "Chicago" \\
            --session my_session --api-id 12345 --api-hash abc123 \\
            --skip-member-overlap
    """
    config = {}
    if os.path.exists(config_path):
        with open(config_path) as f:
            config = json.load(f)

    click.echo(f"\n{'=' * 60}")
    click.echo(f"TELEGRAM DISCOVERER — Group Discovery Pipeline")
    click.echo(f"{'=' * 60}")
    click.echo(f"Niche:      {niche}")
    click.echo(f"Location:   {location or '(global)'}")
    click.echo(f"Session:    {session}")
    click.echo(f"{'=' * 60}\n")

    discoverer = TelegramDiscoverer(
        session_path=session,
        api_id=api_id,
        api_hash=api_hash,
        config=config,
    )

    groups = asyncio.run(discoverer.discover(
        niche=niche,
        location=location,
        skip_google=skip_google,
        skip_directories=skip_directories,
        skip_member_overlap=skip_member_overlap,
    ))

    # Export results
    with open(output, "w") as f:
        json.dump([asdict(g) for g in groups], f, indent=2, ensure_ascii=False)

    click.echo(f"\nFound {len(groups)} Telegram groups/channels. Saved to {output}")

    # Summary
    supergroups = [g for g in groups if g.group_type == "supergroup"]
    channels = [g for g in groups if g.group_type == "channel"]
    with_location = [g for g in groups if g.location_match]

    click.echo(f"\n{'=' * 60}")
    click.echo(f"DISCOVERY RESULTS SUMMARY")
    click.echo(f"{'=' * 60}")
    click.echo(f"Total groups/channels:  {len(groups)}")
    click.echo(f"  Supergroups:          {len(supergroups)}")
    click.echo(f"  Channels:             {len(channels)}")
    click.echo(f"  Location matched:     {len(with_location)}")

    # Discovery source breakdown
    sources: dict[str, int] = {}
    for g in groups:
        for src in g.discovered_via.split("+"):
            sources[src] = sources.get(src, 0) + 1
    click.echo(f"  Discovery sources:")
    for src, count in sorted(sources.items(), key=lambda x: -x[1]):
        click.echo(f"    {src}: {count}")

    click.echo(f"\nTop 10 by members:")
    for i, g in enumerate(groups[:10], 1):
        members_str = f"{g.members:,}" if g.members else "N/A"
        type_str = g.group_type
        click.echo(f"  {i}. {g.name} ({members_str} members) [{type_str}]")
        click.echo(f"     https://t.me/{g.username}")

    click.echo(f"{'=' * 60}")


if __name__ == "__main__":
    main()
